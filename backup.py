import json
import os
import re
import sqlite3
import time
from datetime import date, timedelta
from pathlib import Path


DATA_DIR = Path(os.environ.get("SHELL_TRACKER_DATA_DIR", "/app/data"))
DB_PATH = DATA_DIR / "shell_tracker.sqlite3"
BACKUP_DIR = Path(os.environ.get("SHELL_TRACKER_BACKUP_DIR", "/app/backups"))
INTERVAL_SECONDS = max(60, int(os.environ.get("SHELL_TRACKER_BACKUP_INTERVAL_SECONDS", "86400")))
RETENTION_DAYS = max(1, int(os.environ.get("SHELL_TRACKER_BACKUP_RETENTION_DAYS", "5")))
BACKUP_NAME = "shell_tracker"
DATE_PATTERN = re.compile(r"^shell_tracker-(\d{4}-\d{2}-\d{2})\.(sqlite3|json)$")


def read_state(connection):
    purchases = [
        json.loads(row[0])
        for row in connection.execute(
            "SELECT payload FROM purchases ORDER BY json_extract(payload, '$.date') DESC"
        )
    ]
    setting = connection.execute(
        "SELECT value FROM settings WHERE key = 'inventoryCases'"
    ).fetchone()
    return {
        "purchases": purchases,
        "inventoryCases": int(setting[0]) if setting else 0,
    }


def backup_once():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if not DB_PATH.exists():
        print(f"Waiting for database at {DB_PATH}", flush=True)
        return False

    stamp = date.today().isoformat()
    destination = BACKUP_DIR / f"{BACKUP_NAME}-{stamp}.sqlite3"
    temporary = BACKUP_DIR / f".{BACKUP_NAME}-{stamp}.sqlite3.tmp"
    source_uri = f"file:{DB_PATH}?mode=ro"

    with sqlite3.connect(source_uri, uri=True) as source:
        with sqlite3.connect(temporary) as target:
            source.backup(target)
        state = read_state(source)

    temporary.replace(destination)
    json_destination = BACKUP_DIR / f"{BACKUP_NAME}-{stamp}.json"
    json_temporary = BACKUP_DIR / f".{BACKUP_NAME}-{stamp}.json.tmp"
    json_temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    json_temporary.replace(json_destination)
    prune_backups()
    print(f"Backup complete: {destination.name} and {json_destination.name}", flush=True)
    return True


def prune_backups():
    cutoff = date.today() - timedelta(days=RETENTION_DAYS - 1)
    for path in BACKUP_DIR.iterdir():
        match = DATE_PATTERN.match(path.name)
        if match and date.fromisoformat(match.group(1)) < cutoff:
            path.unlink()
            print(f"Removed expired backup: {path.name}", flush=True)


if __name__ == "__main__":
    print(
        f"Shell Tracker backups writing to {BACKUP_DIR}; "
        f"interval={INTERVAL_SECONDS}s retention={RETENTION_DAYS} days",
        flush=True,
    )
    while True:
        try:
            backup_once()
        except Exception as error:
            print(f"Backup failed: {error}", flush=True)
        time.sleep(INTERVAL_SECONDS)
