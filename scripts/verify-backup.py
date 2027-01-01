"""Check a standalone Shell Tracker snapshot in a disposable workspace."""

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backup
import server


class VerificationError(Exception):
    pass


def rows(path):
    with closing(sqlite3.connect(path)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise VerificationError("SQLite integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise VerificationError("broken foreign key")
        tables = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        result = {}
        for (table,) in tables:
            quoted = table.replace('"', '""')
            result[table] = db.execute(f'SELECT * FROM "{quoted}" ORDER BY 1').fetchall()
        if [r[0] for r in result.get("schema_metadata", [])] != [n for n, _ in server.MIGRATIONS]:
            raise VerificationError("expected a current Shell Tracker schema")
        return result


def verify(source, paired, root):
    snapshot_path = source.resolve()
    if not snapshot_path.is_file() or any(
        Path(str(path) + suffix).exists()
        for path in {source, snapshot_path}
        for suffix in ("-wal", "-journal", "-shm")
    ):
        raise VerificationError("supply a standalone SQLite snapshot without sidecars")
    for module in (server, backup):
        module.DATA_DIR = root
        module.DB_PATH = root / "copy.sqlite3"
        module.BACKUP_DIR = root / "backups"
    server.SEED_PATH = root / "absent.json"
    shutil.copyfile(snapshot_path, server.DB_PATH)
    before = rows(server.DB_PATH)
    server.initialize()
    if rows(server.DB_PATH) != before:
        raise VerificationError("startup changed the SQLite rows")
    state = server.read_state()
    if not backup.backup_once():
        raise VerificationError("backup worker failed")
    snapshot = next(backup.BACKUP_DIR.glob("shell_tracker-[0-9]*.sqlite3"))
    server.DB_PATH = snapshot
    server.initialize()
    if rows(snapshot) != before or server.read_state() != state:
        raise VerificationError("SQLite restore differed from the source")

    # Fresh databases have their own migration timestamps.
    del before["schema_metadata"]
    for label, path in (("generated", snapshot.with_suffix(".json")), ("paired", paired)):
        if path is None:
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not state.keys() <= payload.keys():
            raise VerificationError(f"incomplete {label} JSON snapshot")
        server.DB_PATH = root / f"{label}.sqlite3"
        server.initialize()
        server.write_state(payload)
        restored = rows(server.DB_PATH)
        del restored["schema_metadata"]
        if restored != before or server.read_state() != state:
            raise VerificationError(f"{label} JSON restore differed from the source")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite", type=Path, help="current-schema SQLite snapshot")
    parser.add_argument("--json", type=Path, help="also verify the paired JSON snapshot")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as directory:
            verify(args.sqlite, args.json, Path(directory))
    except VerificationError as error:
        parser.exit(1, f"Verification failed: {error}\n")
    except (OSError, sqlite3.Error, ValueError, TypeError, AttributeError, KeyError, OverflowError):
        parser.exit(1, "Verification failed: cannot read or restore snapshot.\n")
    print("SQLite and JSON restores verified.")


if __name__ == "__main__":
    main()
