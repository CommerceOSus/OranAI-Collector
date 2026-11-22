"""Opt-in, bounded, deterministic snapshot artifact; no network, no Git writes."""

import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys

MAX_INPUT_BYTES = 2 * 1024 * 1024
MAX_ROWS = 10_000
FIELDS = [
    "Kayit_Zamani", "Tarih", "Saat", "EventID", "Ev", "Deplasman",
    "MS1", "MSX", "MS2", "KG_Var", "KG_Yok", "ALT_15", "UST_15",
    "ALT_25", "UST_25", "ALT_35", "UST_35", "Mac_Durum",
]


class SnapshotValidationError(ValueError):
    pass


def pack_snapshot(source: Path, destination: Path, max_bytes=MAX_INPUT_BYTES,
                  max_rows=MAX_ROWS):
    source, destination = Path(source), Path(destination)
    if not source.is_file() or source.is_symlink():
        raise SnapshotValidationError("SNAPSHOT_MISSING_OR_UNSAFE")
    if source.stat().st_size > max_bytes:
        raise SnapshotValidationError("SNAPSHOT_INPUT_TOO_LARGE")
    if destination.exists() or destination.is_symlink():
        raise SnapshotValidationError("SNAPSHOT_DESTINATION_EXISTS")
    raw = source.read_bytes()
    if not raw:
        raise SnapshotValidationError("SNAPSHOT_EMPTY")
    if len(raw) > max_bytes:
        raise SnapshotValidationError("SNAPSHOT_INPUT_TOO_LARGE")
    try:
        stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
        reader = csv.reader(stream, delimiter=";", strict=True)
        header = next(reader)
        if header != FIELDS:
            raise SnapshotValidationError("SNAPSHOT_SCHEMA_MISMATCH")
        ids = set()
        count = 0
        for values in reader:
            if len(values) != len(FIELDS):
                raise SnapshotValidationError("SNAPSHOT_COLUMN_MISMATCH")
            if not values[3] or not values[0]:
                raise SnapshotValidationError("SNAPSHOT_MISSING_ID_OR_TIME")
            key = (values[0], values[3])
            if key in ids:
                raise SnapshotValidationError("SNAPSHOT_DUPLICATE_EVENT_TIME")
            ids.add(key)
            count += 1
            if count > max_rows:
                raise SnapshotValidationError("SNAPSHOT_ROW_LIMIT")
        if count == 0:
            raise SnapshotValidationError("SNAPSHOT_NO_ROWS")
    except (UnicodeError, csv.Error, StopIteration) as exc:
        raise SnapshotValidationError("SNAPSHOT_INVALID_CSV") from exc
    packed = gzip.compress(raw, compresslevel=9, mtime=0)
    # Output must be in the GitHub runner temporary directory, never repository history.
    with destination.open("xb") as output:
        output.write(packed)
    return {
        "rows": count, "input_bytes": len(raw), "artifact_bytes": len(packed),
        "sha256_input": hashlib.sha256(raw).hexdigest(),
        "sha256_artifact": hashlib.sha256(packed).hexdigest(),
        "storage": "1-day opt-in private artifact; not long-term history",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        report = pack_snapshot(Path(args.source), Path(args.output))
    except (OSError, SnapshotValidationError) as exc:
        print("SNAPSHOT_ARTIFACT_HOLD=" + str(exc), file=sys.stderr)
        return 2
    print("SNAPSHOT_ARTIFACT_READY=" + json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
