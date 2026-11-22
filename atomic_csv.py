"""Fail-closed, single-file atomic semicolon CSV output (stdlib only)."""

import csv
import os
import tempfile
from pathlib import Path


def write_csv_atomic(path, fields, rows):
    """Replace one CSV only after fully writing and flushing a temporary file.

    Previous destination bytes survive serialization and os.replace errors.
    This is not an atomic transaction across multiple output files.
    """
    target = Path(path)
    fd, temp = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
