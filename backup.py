import json
import os
import re
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


DATA_DIR = Path(os.environ.get("SHELL_TRACKER_DATA_DIR", "/app/data"))
DB_PATH = DATA_DIR / "shell_tracker.sqlite3"
BACKUP_DIR = Path(os.environ.get("SHELL_TRACKER_BACKUP_DIR", "/app/backups"))
INTERVAL_SECONDS = max(60, int(os.environ.get("SHELL_TRACKER_BACKUP_INTERVAL_SECONDS", "86400")))
RETENTION_DAYS = max(1, int(os.environ.get("SHELL_TRACKER_BACKUP_RETENTION_DAYS", "5")))
BACKUP_NAME = "shell_tracker"
STATUS_NAME = f"{BACKUP_NAME}-backup-status.json"
STALE_AFTER_SECONDS = 24 * 60 * 60
DATE_PATTERN = re.compile(r"^shell_tracker-(\d{4}-\d{2}-\d{2})\.(sqlite3|json)$")


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def status_path():
    return BACKUP_DIR / STATUS_NAME


def read_status():
    try:
        return json.loads(status_path().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {
            "status_version": 1,
            "last_successful_sqlite_backup_at": None,
            "last_successful_json_backup_at": None,
            "last_backup_date": None,
            "retained_backup_count": 0,
            "retention_days": RETENTION_DAYS,
            "stale_after_seconds": STALE_AFTER_SECONDS,
            "last_error": None,
        }


def write_status(status):
    temporary = BACKUP_DIR / f".{STATUS_NAME}.tmp"
    temporary.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    temporary.replace(status_path())


def retained_backup_count():
    dates = set()
    for path in BACKUP_DIR.iterdir():
        match = DATE_PATTERN.match(path.name)
        if match:
            dates.add(match.group(1))
    return len(dates)


def record_error(error):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    status = read_status()
    status.update(
        {
            "status_version": 1,
            "retention_days": RETENTION_DAYS,
            "stale_after_seconds": STALE_AFTER_SECONDS,
            "retained_backup_count": retained_backup_count(),
            "last_error": {"at": utc_now(), "message": str(error)},
        }
    )
    write_status(status)


def record_success(backup_date):
    timestamp = utc_now()
    status = read_status()
    status.update(
        {
            "status_version": 1,
            "last_successful_sqlite_backup_at": timestamp,
            "last_successful_json_backup_at": timestamp,
            "last_backup_date": backup_date,
            "retained_backup_count": retained_backup_count(),
            "retention_days": RETENTION_DAYS,
            "stale_after_seconds": STALE_AFTER_SECONDS,
            "last_error": None,
        }
    )
    write_status(status)


def read_state(connection):
    purchases = [
        {
            "id": row["id"],
            "preferenceId": row["product_id"],
            "date": row["purchase_date"],
            "retailer": row["retailer"],
            "packageUnit": row["package_unit"],
            "packageQuantity": row["package_quantity"],
            "roundsPerPackage": row["rounds_per_package"],
            "quantity": row["quantity"],
            "total": row["total_cents"] / 100,
            "notes": row["notes"],
            "brand": row["brand"],
            "modelPartNumber": row["model_part_number"],
            "gauge": row["gauge"],
            "shot": row["shot"],
            "shotSize": row["shot"],
            "payload": row["payload_oz"],
            "loadWeight": row["payload_oz"],
            "base": row["base"],
            "length": row["length_in"],
            "velocity": row["velocity_fps"],
        }
        for row in connection.execute(
            """
            SELECT pu.id, pu.product_id, pu.purchase_date, pu.retailer,
                   pu.package_unit, pu.package_quantity, pu.rounds_per_package,
                   pu.quantity, pu.total_cents, pu.notes,
                   p.brand, p.model_part_number, p.gauge, p.shot,
                   p.payload_oz, p.base, p.length_in, p.velocity_fps
            FROM purchases pu
            JOIN products p ON p.id = pu.product_id
            ORDER BY pu.purchase_date DESC, pu.id DESC
            """
        )
    ]
    setting = connection.execute(
        "SELECT value FROM settings WHERE key = 'inventoryCases'"
    ).fetchone()
    checkpoints = [
        dict(row)
        for row in connection.execute(
            "SELECT id, checkpoint_date AS date, cases, source, note "
            "FROM inventory_checkpoints ORDER BY checkpoint_date ASC, id ASC"
        )
    ] if connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='inventory_checkpoints'"
    ).fetchone() else []
    preferences = [
        {
            "id": row["product_id"],
            "brand": row["brand"],
            "modelPartNumber": row["model_part_number"],
            "gauge": row["gauge"],
            "shot": row["shot"],
            "payload": row["payload_oz"],
            "base": row["base"],
            "length": row["length_in"],
            "velocity": row["velocity_fps"],
        }
        for row in connection.execute(
            """
            SELECT pref.product_id, pref.position, p.brand, p.model_part_number,
                   p.gauge, p.shot, p.payload_oz, p.base, p.length_in, p.velocity_fps
            FROM preferences pref
            JOIN products p ON p.id = pref.product_id
            ORDER BY pref.position ASC, pref.product_id ASC
            """
        )
    ] if connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='preferences'"
    ).fetchone() else []
    return {
        "purchases": purchases,
        "inventoryCases": int(setting[0]) if setting else 0,
        "inventoryCheckpoints": checkpoints,
        "preferences": preferences,
    }


def backup_once():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if not DB_PATH.exists():
        error = FileNotFoundError(f"Database not found at {DB_PATH}")
        record_error(error)
        print(f"Waiting for database at {DB_PATH}", flush=True)
        return False

    stamp = date.today().isoformat()
    destination = BACKUP_DIR / f"{BACKUP_NAME}-{stamp}.sqlite3"
    temporary = BACKUP_DIR / f".{BACKUP_NAME}-{stamp}.sqlite3.tmp"
    source_uri = f"file:{DB_PATH}?mode=ro"

    with sqlite3.connect(source_uri, uri=True) as source:
        source.row_factory = sqlite3.Row
        with sqlite3.connect(temporary) as target:
            source.backup(target)
        state = read_state(source)

    temporary.replace(destination)
    json_destination = BACKUP_DIR / f"{BACKUP_NAME}-{stamp}.json"
    json_temporary = BACKUP_DIR / f".{BACKUP_NAME}-{stamp}.json.tmp"
    json_temporary.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    json_temporary.replace(json_destination)
    prune_backups()
    record_success(stamp)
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
            try:
                record_error(error)
            except Exception as status_error:
                print(f"Could not write backup status: {status_error}", flush=True)
            print(f"Backup failed: {error}", flush=True)
        time.sleep(INTERVAL_SECONDS)
