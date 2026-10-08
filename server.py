import json
import os
import sqlite3
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
DATA_DIR = Path(os.environ.get("SHELL_TRACKER_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "shell_tracker.sqlite3"
SEED_PATH = ROOT / "migration-backup.json"
PORT = int(os.environ.get("PORT", "8080"))


def normalize_purchase(purchase):
    normalized = dict(purchase)
    if not normalized.get("retailer") and normalized.get("source"):
        normalized["retailer"] = normalized["source"]
    return normalized


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def initialize():
    with connect() as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS purchases (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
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
        return {"purchases": purchases, "inventoryCases": inventory_cases}


def write_state(payload):
    purchases = payload.get("purchases", [])
    if not isinstance(purchases, list):
        raise ValueError("purchases must be an array")
    inventory_cases = max(0, int(payload.get("inventoryCases", 0)))
    with connect() as connection:
        connection.execute("DELETE FROM purchases")
        for purchase in purchases:
            purchase = normalize_purchase(purchase)
            if not purchase.get("id"):
                raise ValueError("every purchase must have an id")
            connection.execute(
                "INSERT INTO purchases (id, payload) VALUES (?, ?)",
                (purchase["id"], json.dumps(purchase)),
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
        elif path == "/healthz":
            self.send_json(200, {"status": "ok"})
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
