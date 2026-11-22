"""Offline regression tests: no network, no provider requests, no source data writes."""
import contextlib
from datetime import datetime, timedelta
import io
import os
from pathlib import Path
import runpy
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
_MISSING = object()


class FakeResponse:
    def __init__(self, text="[]"):
        self.text = text

    def raise_for_status(self):
        pass


class SimulatedRequests(types.ModuleType):
    def __init__(self, success_calls=0, with_events=False, empty_day=None):
        super().__init__("requests")
        self.calls = 0
        self.success_calls = success_calls
        self.with_events = with_events
        self.empty_day = empty_day

    def get(self, *args, **kwargs):
        self.calls += 1
        if self.calls > self.success_calls:
            raise ConnectionError("SIMULATED_OFFLINE_PROVIDER_FAILURE")
        day = kwargs.get("params", {}).get("day", "")
        if not self.with_events or day == self.empty_day:
            return FakeResponse()
        # Real parser shape, synthetic only: 51 indexed fields, no provider GET.
        fields = ["''"] * 51
        fields[0] = "1"
        fields[1] = "'Ev'"
        fields[3] = "'Deplasman'"
        fields[5] = "'4'"
        fields[6] = "'19:00'"
        fields[7] = repr(day)
        fields[8] = "1"
        fields[9] = "0"
        fields[49] = "'TEST'"
        fields[50] = repr("TEST_" + day.replace(".", ""))
        return FakeResponse("[" + ",".join(fields) + "]")


class FailureGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def run_script(self, filename, requests_module=None):
        previous = sys.modules.get("requests", _MISSING)
        if requests_module is not None:
            sys.modules["requests"] = requests_module
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                runpy.run_path(str(ROOT / filename), run_name="__main__")
        finally:
            if requests_module is not None:
                if previous is _MISSING:
                    sys.modules.pop("requests", None)
                else:
                    sys.modules["requests"] = previous

    def preserve_files(self):
        before = {}
        for name in ("collector_canli_master.csv", "collector_canli_prematch.csv"):
            original = ("EventID;Tarih\nTEST-1;01.01.2020\n").encode("utf-8")
            Path(name).write_bytes(original)
            before[name] = original
        return before

    def test_collector_fails_before_writes_on_initial_network_error(self):
        before = self.preserve_files()
        stub = SimulatedRequests()
        with self.assertRaises(SystemExit) as caught:
            self.run_script("collector_canli.py", stub)
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(stub.calls, 1)
        for name, data in before.items():
            self.assertEqual(Path(name).read_bytes(), data)
        self.assertFalse(Path("collector_canli_snapshots.csv").exists())

    def test_collector_aborts_both_day_transaction_on_later_error(self):
        before = self.preserve_files()
        stub = SimulatedRequests(success_calls=2)
        with self.assertRaises(SystemExit) as caught:
            self.run_script("collector_canli.py", stub)
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(stub.calls, 3)
        for name, data in before.items():
            self.assertEqual(Path(name).read_bytes(), data)
        self.assertFalse(Path("collector_canli_snapshots.csv").exists())

    def test_collector_success_path_keeps_four_source_lookups(self):
        stub = SimulatedRequests(success_calls=4, with_events=True)
        self.run_script("collector_canli.py", stub)
        self.assertEqual(stub.calls, 4)
        self.assertTrue(Path("collector_canli_master.csv").exists())
        self.assertTrue(Path("collector_canli_prematch.csv").exists())

    def test_collector_github_snapshot_off_avoids_ephemeral_writes(self):
        stub = SimulatedRequests(success_calls=4, with_events=True)
        with patch.dict(os.environ, {"ORANAI_WRITE_SNAPSHOTS": "0"}):
            self.run_script("collector_canli.py", stub)
        self.assertEqual(stub.calls, 4)
        self.assertFalse(Path("collector_canli_snapshots.csv").exists())
        self.assertTrue(Path("collector_canli_master.csv").exists())
        self.assertTrue(Path("collector_canli_prematch.csv").exists())

    def test_collector_optin_snapshot_writes_valid_source(self):
        stub = SimulatedRequests(success_calls=4, with_events=True)
        with patch.dict(os.environ, {"ORANAI_WRITE_SNAPSHOTS": "1"}):
            self.run_script("collector_canli.py", stub)
        self.assertEqual(stub.calls, 4)
        contents = Path("collector_canli_snapshots.csv").read_text(encoding="utf-8-sig")
        self.assertEqual(contents.count("Kayit_Zamani;"), 1)
        self.assertEqual(len(contents.splitlines()), 3)
        self.assertIn("TEST_", contents)

    def test_collector_unset_snapshot_flag_preserves_local_default(self):
        stub = SimulatedRequests(success_calls=4, with_events=True)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ORANAI_WRITE_SNAPSHOTS", None)
            self.run_script("collector_canli.py", stub)
        self.assertEqual(stub.calls, 4)
        self.assertTrue(Path("collector_canli_snapshots.csv").exists())

    def test_results_network_error_exits_nonzero_without_raw_files(self):
        stub = SimulatedRequests()
        with self.assertRaises(SystemExit) as caught:
            self.run_script("daily_results.py", stub)
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(stub.calls, 1)
        self.assertFalse(list(Path(".").glob("*_SONUC_raw.txt")))
        self.assertFalse(list(Path(".").glob("*_SONUC_GUVENLI.csv")))

    def test_opening_no_events_preserves_existing_output(self):
        today = datetime.now()
        target = today.date() if today.hour < 3 else today.date() + timedelta(days=1)
        date_part = target.strftime("%d_%m_%Y")
        output = Path(f"oranai_{date_part}_ACILIS.csv")
        output.write_bytes(b"ORIGINAL_OBSERVATION")
        Path("collector_canli_master.csv").write_text("Tarih;Saat;EventID\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as caught:
            self.run_script("daily_opening.py")
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(output.read_bytes(), b"ORIGINAL_OBSERVATION")

    def test_opening_replace_failure_does_not_truncate_prior_csv(self):
        today = datetime.now()
        target = today.date() if today.hour < 3 else today.date() + timedelta(days=1)
        output = Path(f"oranai_{target.strftime('%d_%m_%Y')}_ACILIS.csv")
        output.write_bytes(b"PRIOR_VALID_OPENING")
        Path("collector_canli_master.csv").write_text(
            f"Tarih;Saat;EventID\n{target.strftime('%d.%m.%Y')};19:00;MATCH-1\n",
            encoding="utf-8"
        )
        with patch("atomic_csv.os.replace", side_effect=OSError("SIMULATED_REPLACE_ERROR")):
            with self.assertRaises(OSError):
                self.run_script("daily_opening.py")
        self.assertEqual(output.read_bytes(), b"PRIOR_VALID_OPENING")
        self.assertFalse(list(Path(".").glob(".*.tmp")))

    def test_results_replace_failure_does_not_truncate_prior_csv(self):
        target = datetime.now().date() - timedelta(days=1)
        date_text, date_file = target.strftime("%d.%m.%Y"), target.strftime("%d_%m_%Y")
        event_id = "TEST_" + date_text.replace(".", "")
        final = Path(f"oranai_{date_file}_SONUC_GUVENLI.csv")
        final.write_bytes(b"PRIOR_VALID_RESULTS")
        Path("collector_canli_master.csv").write_text(
            f"EventID;Guncel_Tarih;Ev;Deplasman\n{event_id};{date_text};Ev;Deplasman\n",
            encoding="utf-8"
        )
        stub = SimulatedRequests(success_calls=2, with_events=True)
        with patch("atomic_csv.os.replace", side_effect=OSError("SIMULATED_REPLACE_ERROR")):
            with self.assertRaises(OSError):
                self.run_script("daily_results.py", stub)
        self.assertEqual(final.read_bytes(), b"PRIOR_VALID_RESULTS")
        self.assertFalse(list(Path(".").glob(".*.tmp")))

    def test_opening_valid_event_still_writes_semicolon_csv(self):
        today = datetime.now()
        target = today.date() if today.hour < 3 else today.date() + timedelta(days=1)
        date_text = target.strftime("%d.%m.%Y")
        date_part = target.strftime("%d_%m_%Y")
        Path("collector_canli_master.csv").write_text(
            "Tarih;Saat;EventID;Ev;Deplasman;Ilk_MS1\n"
            + f"{date_text};19:00;TEST-2;A;B;1.80\n",
            encoding="utf-8",
        )
        self.run_script("daily_opening.py")
        content = Path(f"oranai_{date_part}_ACILIS.csv").read_text(encoding="utf-8-sig")
        self.assertIn("TEST-2", content)
        self.assertIn("1.80", content)
        self.assertIn(";", content)


    def test_collector_all_empty_successful_http_preserves_history(self):
        before = self.preserve_files()
        stub = SimulatedRequests(success_calls=4)
        with self.assertRaises(SystemExit) as caught:
            self.run_script("collector_canli.py", stub)
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(stub.calls, 4)
        for name, content in before.items():
            self.assertEqual(Path(name).read_bytes(), content)
        self.assertFalse(Path("collector_canli_snapshots.csv").exists())

    def test_collector_one_date_empty_with_history_preserves_csv(self):
        before = self.preserve_files()
        today = datetime.now().date().strftime("%d.%m.%Y")
        Path("collector_canli_master.csv").write_text(
            f"EventID;Tarih\nOLD-1;{today}\n", encoding="utf-8"
        )
        before["collector_canli_master.csv"] = Path("collector_canli_master.csv").read_bytes()
        stub = SimulatedRequests(success_calls=4, with_events=True, empty_day=today)
        with self.assertRaises(SystemExit) as caught:
            self.run_script("collector_canli.py", stub)
        self.assertEqual(caught.exception.code, 2)
        for name, content in before.items():
            self.assertEqual(Path(name).read_bytes(), content)
        self.assertFalse(Path("collector_canli_snapshots.csv").exists())

    def test_results_all_empty_successful_http_preserves_csv(self):
        target = datetime.now().date() - timedelta(days=1)
        final = Path(f"oranai_{target.strftime('%d_%m_%Y')}_SONUC_GUVENLI.csv")
        final.write_bytes(b"PREVIOUS_VERIFIED_RESULT")
        stub = SimulatedRequests(success_calls=4)
        with self.assertRaises(SystemExit) as caught:
            self.run_script("daily_results.py", stub)
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(stub.calls, 2)
        self.assertEqual(final.read_bytes(), b"PREVIOUS_VERIFIED_RESULT")
        self.assertFalse(list(Path(".").glob("*_SONUC_raw.txt")))

    def test_results_partial_response_retains_older_accepted_rows(self):
        target = datetime.now().date() - timedelta(days=1)
        date_text = target.strftime("%d.%m.%Y")
        date_file = target.strftime("%d_%m_%Y")
        new_id = "TEST_" + date_text.replace(".", "")
        Path("collector_canli_master.csv").write_text(
            f"EventID;Guncel_Tarih;Ev;Deplasman\n{new_id};{date_text};Ev;Deplasman\n",
            encoding="utf-8"
        )
        final = Path(f"oranai_{date_file}_SONUC_GUVENLI.csv")
        final.write_text(
            f"EventID;Tarih;Saat;Ev;Deplasman\nOLD-VERIFIED;{date_text};17:00;A;B\n",
            encoding="utf-8"
        )
        stub = SimulatedRequests(success_calls=4, with_events=True)
        self.run_script("daily_results.py", stub)
        self.assertEqual(stub.calls, 2)
        saved = final.read_text(encoding="utf-8-sig")
        self.assertIn("OLD-VERIFIED", saved)
        self.assertIn(new_id, saved)
        self.assertIn(";", saved)


if __name__ == "__main__":
    unittest.main()
