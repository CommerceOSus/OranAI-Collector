"""Offline snapshot quota tests; no GitHub artifacts and no external network."""
import csv
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from snapshot_artifact import FIELDS, pack_snapshot, SnapshotValidationError


class SnapshotArtifactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "collector_canli_snapshots.csv"
        self.output = self.root / "snapshot.csv.gz"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, items):
        with self.source.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS, delimiter=";")
            writer.writeheader()
            writer.writerows(items)

    def row(self, eid="EVENT-1", time="2026-11-22 10:17:00"):
        return {**{key: "" for key in FIELDS},
                "EventID": eid, "Kayit_Zamani": time, "Tarih": "22.11.2026", "Saat": "19:00"}

    def test_valid_snapshot_roundtrip_and_byte_hash(self):
        self.write([self.row(), self.row(eid="EVENT-2")])
        report = pack_snapshot(self.source, self.output)
        self.assertEqual(report["rows"], 2)
        self.assertEqual(gzip.decompress(self.output.read_bytes()), self.source.read_bytes())
        self.assertLessEqual(report["artifact_bytes"], report["input_bytes"])

    def test_reject_empty_and_missing_without_artifact(self):
        with self.assertRaisesRegex(SnapshotValidationError, "MISSING"):
            pack_snapshot(self.source, self.output)
        self.write([])
        with self.assertRaisesRegex(SnapshotValidationError, "NO_ROWS"):
            pack_snapshot(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_reject_too_large_without_artifact(self):
        self.write([self.row()])
        with self.assertRaisesRegex(SnapshotValidationError, "TOO_LARGE"):
            pack_snapshot(self.source, self.output, max_bytes=8)
        self.assertFalse(self.output.exists())

    def test_reject_duplicate_event_timestamp_without_artifact(self):
        self.write([self.row(), self.row()])
        with self.assertRaisesRegex(SnapshotValidationError, "DUPLICATE"):
            pack_snapshot(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_reject_schema_drift_and_extra_column(self):
        self.source.write_text("EventID;bad\n1;data\n", encoding="utf-8")
        with self.assertRaisesRegex(SnapshotValidationError, "SCHEMA"):
            pack_snapshot(self.source, self.output)
        self.write([self.row()])
        with self.source.open("a", encoding="utf-8") as stream:
            stream.write("BAD;EXTRA;RECORD\n")
        with self.assertRaisesRegex(SnapshotValidationError, "COLUMN"):
            pack_snapshot(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_reject_row_budget(self):
        self.write([self.row(eid="1"), self.row(eid="2")])
        with self.assertRaisesRegex(SnapshotValidationError, "ROW_LIMIT"):
            pack_snapshot(self.source, self.output, max_rows=1)

    def test_existing_destination_not_overwritten(self):
        self.write([self.row()])
        self.output.write_bytes(b"KEEP")
        with self.assertRaisesRegex(SnapshotValidationError, "DESTINATION_EXISTS"):
            pack_snapshot(self.source, self.output)
        self.assertEqual(self.output.read_bytes(), b"KEEP")

    def test_deterministic_compressed_bytes(self):
        self.write([self.row()])
        a = self.root / "a.gz"
        b = self.root / "b.gz"
        pack_snapshot(self.source, a)
        pack_snapshot(self.source, b)
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_cli_exits_nonzero_on_invalid_csv(self):
        self.source.write_text("INVALID", encoding="utf-8")
        r = subprocess.run([sys.executable, str(ROOT / "scripts/snapshot_artifact.py"),
                            "--source", str(self.source), "--output", str(self.output)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("SNAPSHOT_ARTIFACT_HOLD", r.stderr)
        self.assertFalse(self.output.exists())

    def test_workflow_has_optin_budget_and_one_day_retention(self):
        content = (ROOT / ".github/workflows/collector.yml").read_text(encoding="utf-8")
        self.assertEqual(content.count("vars.ORANAI_SNAPSHOT_ARCHIVE == 'enabled'"), 3)
        self.assertIn("ORANAI_WRITE_SNAPSHOTS: ${{ vars.ORANAI_SNAPSHOT_ARCHIVE == 'enabled' && '1' || '0' }}", content)
        self.assertIn("retention-days: 1", content)
        self.assertIn("runs-on: ubuntu-slim", content)
        self.assertIn("actions/upload-artifact@", content)
        self.assertNotIn("git add -f collector_canli_snapshots.csv", content)
        self.assertIn("--source collector_canli_snapshots.csv", content)
        self.assertIn("--output", content)


if __name__ == "__main__":
    unittest.main()
