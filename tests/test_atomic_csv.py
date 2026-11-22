import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from atomic_csv import write_csv_atomic


class AtomicCsvTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.target = Path(self.directory.name) / "existing.csv"
        self.target.write_bytes(b"ORIGINAL\n")

    def tearDown(self):
        self.directory.cleanup()

    def assert_no_temp(self):
        self.assertEqual(list(Path(self.directory.name).glob(".*.tmp")), [])

    def test_valid_utf8_sig_semicolon_csv(self):
        write_csv_atomic(self.target, ["A", "B"], [{"A": "1", "B": "2"}, {"A": "3", "B": "4"}])
        data = self.target.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(data.count(b"\xef\xbb\xbf"), 1)
        self.assertEqual(data.decode("utf-8-sig"), "A;B\r\n1;2\r\n3;4\r\n")
        self.assert_no_temp()

    def test_os_replace_failure_preserves_existing_bytes(self):
        with patch("atomic_csv.os.replace", side_effect=OSError("SIMULATED_REPLACE_FAILURE")):
            with self.assertRaises(OSError):
                write_csv_atomic(self.target, ["A"], [{"A": "1"}])
        self.assertEqual(self.target.read_bytes(), b"ORIGINAL\n")
        self.assert_no_temp()

    def test_invalid_row_preserves_existing_bytes(self):
        with self.assertRaises(ValueError):
            write_csv_atomic(self.target, ["A"], [{"Unexpected": "1"}])
        self.assertEqual(self.target.read_bytes(), b"ORIGINAL\n")
        self.assert_no_temp()

    def test_row_generator_failure_preserves_existing_bytes(self):
        def rows():
            yield {"A": "1"}
            raise IOError("SIMULATED_ROW_FAILURE")
        with self.assertRaises(IOError):
            write_csv_atomic(self.target, ["A"], rows())
        self.assertEqual(self.target.read_bytes(), b"ORIGINAL\n")
        self.assert_no_temp()


if __name__ == "__main__":
    unittest.main()
