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

ROOT = Path(__file__).resolve().parents[1]
_MISSING = object()


class FakeResponse:
    text = "[]"
    def raise_for_status(self):
        pass


class SimulatedRequests(types.ModuleType):
    def __init__(self, success_calls=0):
        super().__init__("requests")
        self.calls = 0
        self.success_calls = success_calls

    def get(self, *args, **kwargs):
        self.calls += 1
        if self.calls > self.success_calls:
            raise ConnectionError("SIMULATED_OFFLINE_PROVIDER_FAILURE")
        return FakeResponse()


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
            original = ("EventID;Tarih\\nTEST-1;01.01.2020\\n").encode("utf-8")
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
        stub = SimulatedRequests(success_calls=4)
        self.run_script("collector_canli.py", stub)
        self.assertEqual(stub.calls, 4)
        self.assertTrue(Path("collector_canli_master.csv").exists())
        self.assertTrue(Path("collector_canli_prematch.csv").exists())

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
        Path("collector_canli_master.csv").write_text("Tarih;Saat;EventID\\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as caught:
            self.run_script("daily_opening.py")
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(output.read_bytes(), b"ORIGINAL_OBSERVATION")

    def test_opening_valid_event_still_writes_semicolon_csv(self):
        today = datetime.now()
        target = today.date() if today.hour < 3 else today.date() + timedelta(days=1)
        date_text = target.strftime("%d.%m.%Y")
        date_part = target.strftime("%d_%m_%Y")
        Path("collector_canli_master.csv").write_text(
            "Tarih;Saat;EventID;Ev;Deplasman;Ilk_MS1\\n"
            + f"{date_text};19:00;TEST-2;A;B;1.80\\n",
            encoding="utf-8",
        )
        self.run_script("daily_opening.py")
        content = Path(f"oranai_{date_part}_ACILIS.csv").read_text(encoding="utf-8-sig")
        self.assertIn("TEST-2", content)
        self.assertIn("1.80", content)
        self.assertIn(";", content)


if __name__ == "__main__":
    unittest.main()
