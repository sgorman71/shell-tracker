import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
DATA_DIR = Path(os.environ.get("SHELL_TRACKER_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "shell_tracker.sqlite3"
SEED_PATH = ROOT / "migration-backup.json"
PORT = int(os.environ.get("PORT", "8080"))
CURRENT_SCHEMA_VERSION = 2
BACKUP_DIR = Path(os.environ.get("SHELL_TRACKER_BACKUP_DIR", ROOT / "backups"))
BACKUP_STATUS_PATH = BACKUP_DIR / "shell_tracker-backup-status.json"
BACKUP_STALE_AFTER_SECONDS = 24 * 60 * 60


def normalize_purchase(purchase):
    normalized = dict(purchase)
    if not normalized.get("retailer") and normalized.get("source"):
        normalized["retailer"] = normalized["source"]
    return normalized


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    # Use SQLite's rollback journal because the backup companion opens the
    # same bind-mounted database read-only. WAL requires shared -wal/-shm
    # sidecars and can produce disk I/O errors across those mounts.
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def migration_001_create_base_tables(connection):
    connection.execute(
        "CREATE TABLE IF NOT EXISTS purchases (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    connection.execute(
        "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )


def migration_002_normalize_retailers(connection):
    rows = connection.execute("SELECT id, payload FROM purchases").fetchall()
    for row in rows:
        purchase = json.loads(row["payload"])
        normalized = normalize_purchase(purchase)
        if normalized != purchase:
            connection.execute(
                "UPDATE purchases SET payload = ? WHERE id = ?",
                (json.dumps(normalized), row["id"]),
            )


def migration_003_create_inventory_checkpoints(connection):
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory_checkpoints (
            id TEXT PRIMARY KEY,
            checkpoint_date TEXT NOT NULL,
            cases INTEGER NOT NULL CHECK (cases >= 0),
            source TEXT NOT NULL DEFAULT 'confirmed',
            note TEXT NOT NULL DEFAULT ''
        )
        """
    )


MIGRATIONS = (
    (1, migration_001_create_base_tables),
    (2, migration_002_normalize_retailers),
    (3, migration_003_create_inventory_checkpoints),
)


def run_migrations(connection):
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_metadata (
            migration_id INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    applied = {
        row["migration_id"]
        for row in connection.execute("SELECT migration_id FROM schema_metadata")
    }
    for migration_id, migration in MIGRATIONS:
        if migration_id in applied:
            continue
        migration(connection)
        connection.execute(
            "INSERT INTO schema_metadata (migration_id, applied_at) VALUES (?, ?)",
            (migration_id, datetime.now(timezone.utc).isoformat()),
        )


def initialize():
    with connect() as connection:
        run_migrations(connection)
        has_data = connection.execute("SELECT 1 FROM purchases LIMIT 1").fetchone()
        if not has_data and SEED_PATH.exists():
            seed = json.loads(SEED_PATH.read_text())
            for purchase in seed.get("purchases", []):
                purchase = normalize_purchase(purchase)
                connection.execute(
                    "INSERT OR REPLACE INTO purchases (id, payload) VALUES (?, ?)",
                    (purchase["id"], json.dumps(purchase)),
                )
            connection.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('inventoryCases', ?)",
                (str(int(seed.get("inventoryCases", 0))),),
            )
        has_checkpoint = connection.execute(
            "SELECT 1 FROM inventory_checkpoints LIMIT 1"
        ).fetchone()
        if not has_checkpoint:
            setting = connection.execute(
                "SELECT value FROM settings WHERE key = 'inventoryCases'"
            ).fetchone()
            if setting:
                connection.execute(
                    """
                    INSERT INTO inventory_checkpoints
                        (id, checkpoint_date, cases, source, note)
                    VALUES (?, ?, ?, 'confirmed', ?)
                    """,
                    (
                        f"checkpoint-{datetime.now(timezone.utc).date().isoformat()}",
                        datetime.now(timezone.utc).date().isoformat(),
                        max(0, int(setting["value"])),
                        "Initial checkpoint carried forward from inventory setting",
                    ),
                )


def read_state():
    with connect() as connection:
        purchases = [
            normalize_purchase(json.loads(row["payload"]))
            for row in connection.execute(
                "SELECT payload FROM purchases ORDER BY json_extract(payload, '$.date') DESC"
            )
        ]
        setting = connection.execute(
            "SELECT value FROM settings WHERE key = 'inventoryCases'"
        ).fetchone()
        inventory_cases = int(setting["value"]) if setting else 0
        checkpoints = [
            dict(row)
            for row in connection.execute(
                "SELECT id, checkpoint_date AS date, cases, source, note "
                "FROM inventory_checkpoints ORDER BY checkpoint_date ASC, id ASC"
            )
        ]
        return {
            "purchases": purchases,
            "inventoryCases": inventory_cases,
            "inventoryCheckpoints": checkpoints,
        }


def read_backup_status():
    try:
        status = json.loads(BACKUP_STATUS_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {
            "status": "unavailable",
            "last_successful_backup_at": None,
            "last_backup_date": None,
            "retained_backup_count": 0,
            "retention_days": 5,
            "stale_after_seconds": BACKUP_STALE_AFTER_SECONDS,
            "last_error": None,
        }

    timestamps = [
        value for value in (
            status.get("last_successful_sqlite_backup_at"),
            status.get("last_successful_json_backup_at"),
        ) if value
    ]
    last_successful = min(timestamps) if timestamps else None
    stale = True
    if last_successful:
        try:
            recorded_at = datetime.fromisoformat(last_successful.replace("Z", "+00:00"))
            stale = (datetime.now(timezone.utc) - recorded_at).total_seconds() > BACKUP_STALE_AFTER_SECONDS
        except ValueError:
            stale = True
    return {
        **status,
        "status": "stale" if stale else "current",
        "last_successful_backup_at": last_successful,
        "stale_after_seconds": status.get("stale_after_seconds", BACKUP_STALE_AFTER_SECONDS),
    }


def write_state(payload):
    purchases = payload.get("purchases", [])
    if not isinstance(purchases, list):
        raise ValueError("purchases must be an array")
    inventory_cases = max(0, int(payload.get("inventoryCases", 0)))
    checkpoints = payload.get("inventoryCheckpoints")
    if checkpoints is not None and not isinstance(checkpoints, list):
        raise ValueError("inventoryCheckpoints must be an array")
    with connect() as connection:
        if checkpoints is None:
            checkpoints = [
                dict(row)
                for row in connection.execute(
                    "SELECT id, checkpoint_date AS date, cases, source, note "
                    "FROM inventory_checkpoints ORDER BY checkpoint_date ASC, id ASC"
                )
            ]
        connection.execute("DELETE FROM purchases")
        for purchase in purchases:
            purchase = normalize_purchase(purchase)
            if not purchase.get("id"):
                raise ValueError("every purchase must have an id")
            connection.execute(
                "INSERT INTO purchases (id, payload) VALUES (?, ?)",
                (purchase["id"], json.dumps(purchase)),
            )
        connection.execute("DELETE FROM inventory_checkpoints")
        for checkpoint in checkpoints:
            checkpoint_id = checkpoint.get("id") or str(uuid.uuid4())
            checkpoint_date = str(checkpoint.get("date") or checkpoint.get("checkpoint_date") or "")
            if not checkpoint_date:
                raise ValueError("every inventory checkpoint must have a date")
            cases = max(0, int(checkpoint.get("cases", 0)))
            source = str(checkpoint.get("source") or "confirmed")
            note = str(checkpoint.get("note") or "")
            connection.execute(
                """
                INSERT INTO inventory_checkpoints
                    (id, checkpoint_date, cases, source, note)
                VALUES (?, ?, ?, ?, ?)
                """,
                (checkpoint_id, checkpoint_date, cases, source, note),
            )
        connection.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('inventoryCases', ?)",
            (str(inventory_cases),),
        )


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/state":
            self.send_json(200, read_state())
        elif path == "/api/backup-status":
            self.send_json(200, read_backup_status())
        elif path == "/healthz":
            self.send_json(200, {"status": "ok", "schema_version": CURRENT_SCHEMA_VERSION, "backup": read_backup_status()})
        else:
            super().do_GET()

    def do_PUT(self):
        if urlparse(self.path).path != "/api/state":
            self.send_json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length))
            write_state(payload)
            self.send_json(200, read_state())
        except (ValueError, json.JSONDecodeError, KeyError) as error:
            self.send_json(400, {"error": str(error)})
        except Exception as error:
            self.send_json(500, {"error": str(error)})

    def log_message(self, format, *args):
        print(f"{self.address_string()} - {format % args}")


if __name__ == "__main__":
    initialize()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Shell Tracker listening on http://0.0.0.0:{PORT}")
    server.serve_forever()
