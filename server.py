import json
import os
import re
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
CURRENT_SCHEMA_VERSION = 14
ALLOWED_GAUGES = (0.41, 12, 20, 28)
ALLOWED_BASES = ("Brass", "Steel", "Brass Washed", "Hybrid Poly", "Aluminum")
BACKUP_DIR = Path(os.environ.get("SHELL_TRACKER_BACKUP_DIR", ROOT / "backups"))
BACKUP_STATUS_PATH = BACKUP_DIR / "shell_tracker-backup-status.json"
BACKUP_STALE_AFTER_SECONDS = 24 * 60 * 60


UNICODE_FRACTIONS = {
    "¼": 0.25,
    "½": 0.5,
    "¾": 0.75,
    "⅐": 1 / 7,
    "⅛": 0.125,
    "⅜": 0.375,
    "⅝": 0.625,
    "⅞": 0.875,
}


def parse_mixed_number(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(value) if float(value).is_integer() else float(value)
    text = str(value).strip().lower()
    for unit in ("oz", "in", "fps"):
        if text.endswith(unit):
            text = text[:-len(unit)].rstrip()
            break
    for character, fraction in UNICODE_FRACTIONS.items():
        if character in text:
            whole = text.replace(character, "").strip()
            match = re.fullmatch(r"[-+]?\d+(?:\.\d+)?", whole)
            whole_value = float(match.group(0)) if match else 0
            total = whole_value + fraction
            return int(total) if total.is_integer() else total
    left, slash, right = text.partition("/")
    parts = left.rstrip().split(maxsplit=1)
    denominator = right.strip()
    if slash and len(parts) == 2 and all(part.isdecimal() for part in (*parts, denominator)):
        total = int(parts[0]) + int(parts[1]) / int(denominator)
        return int(total) if total.is_integer() else total
    cleaned = re.sub(r"[^0-9.\-]", "", text)
    if not cleaned or cleaned in {".", "-"}:
        return None
    number = float(cleaned)
    return int(number) if number.is_integer() else number


def normalize_load_fields(load):
    normalized = dict(load)
    gauge = parse_mixed_number(normalized.get("gauge"))
    shot = parse_mixed_number(normalized.get("shot", normalized.get("shotSize")))
    payload = parse_mixed_number(normalized.get("payload", normalized.get("loadWeight")))
    length = parse_mixed_number(normalized.get("length"))
    velocity = parse_mixed_number(normalized.get("velocity"))
    if gauge is not None:
        normalized["gauge"] = gauge
    if shot is not None:
        normalized["shot"] = shot
        normalized["shotSize"] = shot
    if payload is not None:
        normalized["payload"] = payload
        normalized["loadWeight"] = payload
    if length is not None:
        normalized["length"] = length
    if velocity is not None:
        normalized["velocity"] = int(velocity)
    return normalized


def normalize_purchase(purchase):
    normalized = normalize_load_fields(purchase)
    normalized.pop("dramEquivalent", None)
    if normalized.get("total") not in (None, ""):
        normalized["total"] = round(float(normalized["total"]), 2)
    if not normalized.get("retailer") and normalized.get("source"):
        normalized["retailer"] = normalized["source"]
    return normalized


def validate_shot(value):
    shot = parse_mixed_number(value)
    if shot is None or shot <= 0 or not float(shot * 2).is_integer():
        raise ValueError("shot must be a positive number in 0.5 increments")
    return shot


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


def migration_004_create_preferences(connection):
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS preferences (
            id TEXT PRIMARY KEY,
            position INTEGER NOT NULL,
            payload TEXT NOT NULL
        )
        """
    )
    if connection.execute("SELECT 1 FROM preferences LIMIT 1").fetchone():
        return
    defaults = [
        ("preference-1", 0, {"brand": "Winchester AA Heavy Target", "modelPartNumber": "AAM128", "gauge": "12", "shot": "#8", "payload": "1⅛ oz", "base": "", "length": "2¾ in", "velocity": "1,200 fps"}),
        ("preference-2", 1, {"brand": "Federal High Over All", "modelPartNumber": "HOA12H 8", "gauge": "12", "shot": "#8", "payload": "1⅛ oz", "base": "", "length": "2¾ in", "velocity": "1,200 fps"}),
        ("preference-3", 2, {"brand": "Remington Premier STS Light Handicap", "modelPartNumber": "STS12LH8", "gauge": "12", "shot": "#8", "payload": "1⅛ oz", "base": "", "length": "2¾ in", "velocity": "1,200 fps"}),
        ("preference-4", 3, {"brand": "Remington Premier Nitro 27", "modelPartNumber": "STS12NH8", "gauge": "12", "shot": "#8", "payload": "1⅛ oz", "base": "", "length": "2¾ in", "velocity": "1,235 fps"}),
    ]
    connection.executemany(
        "INSERT INTO preferences (id, position, payload) VALUES (?, ?, ?)",
        [(item_id, position, json.dumps(payload)) for item_id, position, payload in defaults],
    )


def migration_005_link_purchases_to_preferences(connection):
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(purchases)")
    }
    if "preference_id" not in columns:
        connection.execute(
            "ALTER TABLE purchases ADD COLUMN preference_id TEXT REFERENCES preferences(id)"
        )


def migration_006_remove_dram_equivalent(connection):
    for table in ("purchases", "preferences"):
        rows = connection.execute(f"SELECT id, payload FROM {table}").fetchall()
        for row in rows:
            payload = json.loads(row["payload"])
            if "dramEquivalent" not in payload:
                continue
            payload.pop("dramEquivalent", None)
            connection.execute(
                f"UPDATE {table} SET payload = ? WHERE id = ?",
                (json.dumps(payload), row["id"]),
            )


def migration_007_normalize_load_measurements(connection):
    for table in ("purchases", "preferences"):
        rows = connection.execute(f"SELECT id, payload FROM {table}").fetchall()
        for row in rows:
            payload = json.loads(row["payload"])
            normalized = normalize_load_fields(payload)
            if normalized != payload:
                connection.execute(
                    f"UPDATE {table} SET payload = ? WHERE id = ?",
                    (json.dumps(normalized), row["id"]),
                )


def migration_008_normalize_purchase_costs(connection):
    rows = connection.execute("SELECT id, payload FROM purchases").fetchall()
    for row in rows:
        payload = json.loads(row["payload"])
        if payload.get("total") in (None, ""):
            continue
        normalized = dict(payload)
        normalized["total"] = round(float(normalized["total"]), 2)
        if normalized != payload:
            connection.execute(
                "UPDATE purchases SET payload = ? WHERE id = ?",
                (json.dumps(normalized), row["id"]),
            )


def migration_009_canonicalize_linked_purchase_loads(connection):
    profiles = {
        row["id"]: json.loads(row["payload"])
        for row in connection.execute("SELECT id, payload FROM preferences")
    }
    rows = connection.execute(
        "SELECT id, payload, preference_id FROM purchases"
    ).fetchall()
    for row in rows:
        profile = profiles.get(row["preference_id"])
        if not profile:
            continue
        purchase = normalize_purchase(json.loads(row["payload"]))
        purchase["brand"] = profile.get("brand", purchase.get("brand", ""))
        purchase["product"] = ""
        for purchase_key, profile_key in (
            ("shotSize", "shot"),
            ("loadWeight", "payload"),
            ("length", "length"),
            ("velocity", "velocity"),
        ):
            if profile.get(profile_key) is not None:
                purchase[purchase_key] = profile[profile_key]
        if purchase != json.loads(row["payload"]):
            connection.execute(
                "UPDATE purchases SET payload = ? WHERE id = ?",
                (json.dumps(purchase), row["id"]),
            )


def migration_010_require_purchase_profile(connection):
    missing = connection.execute(
        "SELECT COUNT(*) FROM purchases WHERE preference_id IS NULL"
    ).fetchone()[0]
    if missing:
        raise ValueError("cannot require purchase profiles while unlinked purchases exist")
    connection.execute(
        """
        CREATE TABLE purchases_with_required_profile (
            id TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            preference_id TEXT NOT NULL REFERENCES preferences(id)
        )
        """
    )
    connection.execute(
        """
        INSERT INTO purchases_with_required_profile (id, payload, preference_id)
        SELECT id, payload, preference_id FROM purchases
        """
    )
    connection.execute("DROP TABLE purchases")
    connection.execute(
        "ALTER TABLE purchases_with_required_profile RENAME TO purchases"
    )


def migration_011_validate_gauge_values(connection):
    rows = connection.execute("SELECT id, payload FROM preferences").fetchall()
    for row in rows:
        gauge = json.loads(row["payload"]).get("gauge")
        if gauge is None or float(gauge) not in ALLOWED_GAUGES:
            raise ValueError(f"unsupported gauge in profile {row['id']}: {gauge}")


def migration_012_add_profile_bases(connection):
    profiles = connection.execute("SELECT id, payload FROM preferences").fetchall()
    for row in profiles:
        payload = json.loads(row["payload"])
        base = payload.get("base", "")
        if base and base not in ALLOWED_BASES:
            raise ValueError(f"unsupported base in profile {row['id']}: {base}")
        if "base" not in payload:
            payload["base"] = ""
            connection.execute(
                "UPDATE preferences SET payload = ? WHERE id = ?",
                (json.dumps(payload), row["id"]),
            )
    purchases = connection.execute(
        "SELECT id, payload, preference_id FROM purchases"
    ).fetchall()
    profile_bases = {
        row["id"]: json.loads(row["payload"]).get("base", "")
        for row in connection.execute("SELECT id, payload FROM preferences")
    }
    for row in purchases:
        payload = json.loads(row["payload"])
        payload["base"] = profile_bases.get(row["preference_id"], "")
        connection.execute(
            "UPDATE purchases SET payload = ? WHERE id = ?",
            (json.dumps(payload), row["id"]),
        )


def migration_013_normalize_products_and_purchases(connection):
    connection.execute(
        """
        CREATE TABLE products_v13 (
            id INTEGER PRIMARY KEY,
            brand TEXT NOT NULL,
            model_part_number TEXT NOT NULL,
            gauge REAL NOT NULL,
            shot INTEGER NOT NULL,
            payload_oz REAL NOT NULL,
            base TEXT NOT NULL,
            length_in REAL NOT NULL,
            velocity_fps INTEGER NOT NULL,
            UNIQUE (brand, model_part_number)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE preferences_v13 (
            product_id INTEGER PRIMARY KEY REFERENCES products_v13(id),
            position INTEGER NOT NULL UNIQUE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE purchases_v13 (
            id INTEGER PRIMARY KEY,
            product_id INTEGER NOT NULL REFERENCES products_v13(id),
            purchase_date TEXT NOT NULL,
            retailer TEXT NOT NULL,
            package_unit TEXT NOT NULL,
            package_quantity INTEGER NOT NULL,
            rounds_per_package INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            total_cents INTEGER NOT NULL,
            notes TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE inventory_checkpoints_v13 (
            id INTEGER PRIMARY KEY,
            checkpoint_date TEXT NOT NULL,
            cases INTEGER NOT NULL,
            source TEXT NOT NULL,
            note TEXT NOT NULL
        )
        """
    )

    product_ids = {}
    profile_rows = connection.execute(
        "SELECT id, position, payload FROM preferences ORDER BY position ASC, id ASC"
    ).fetchall()
    for position, row in enumerate(profile_rows):
        profile = normalize_load_fields(json.loads(row["payload"]))
        brand = str(profile.get("brand") or "")
        model = str(profile.get("modelPartNumber") or "")
        if (brand, model) in product_ids:
            raise ValueError(f"duplicate product during migration: {brand} / {model}")
        gauge = parse_mixed_number(profile.get("gauge"))
        shot = parse_mixed_number(profile.get("shot"))
        payload = parse_mixed_number(profile.get("payload"))
        length = parse_mixed_number(profile.get("length"))
        velocity = parse_mixed_number(profile.get("velocity"))
        if None in (gauge, shot, payload, length, velocity):
            raise ValueError(f"incomplete product during migration: {brand} / {model}")
        cursor = connection.execute(
            """
            INSERT INTO products_v13
                (brand, model_part_number, gauge, shot, payload_oz, base, length_in, velocity_fps)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                brand,
                model,
                gauge,
                shot,
                payload,
                str(profile.get("base") or ""),
                length,
                velocity,
            ),
        )
        product_id = cursor.lastrowid
        product_ids[row["id"]] = product_id
        connection.execute(
            "INSERT INTO preferences_v13 (product_id, position) VALUES (?, ?)",
            (product_id, position),
        )

    purchase_rows = connection.execute(
        "SELECT id, payload, preference_id FROM purchases ORDER BY id"
    ).fetchall()
    for row in purchase_rows:
        product_id = product_ids.get(row["preference_id"])
        if product_id is None:
            raise ValueError(f"purchase {row['id']} has no product mapping")
        purchase = normalize_purchase(json.loads(row["payload"]))
        package_quantity = int(purchase.get("packageQuantity") or 0)
        rounds_per_package = int(purchase.get("roundsPerPackage") or 0)
        total = purchase.get("total")
        if not purchase.get("date") or package_quantity <= 0 or rounds_per_package <= 0 or total in (None, ""):
            raise ValueError(f"incomplete purchase during migration: {row['id']}")
        connection.execute(
            """
            INSERT INTO purchases_v13
                (product_id, purchase_date, retailer, package_unit, package_quantity,
                 rounds_per_package, quantity, total_cents, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product_id,
                str(purchase["date"]),
                str(purchase.get("retailer") or purchase.get("source") or ""),
                str(purchase.get("packageUnit") or ""),
                package_quantity,
                rounds_per_package,
                package_quantity * rounds_per_package,
                round(float(total) * 100),
                str(purchase.get("notes") or ""),
            ),
        )

    checkpoint_rows = connection.execute(
        "SELECT checkpoint_date, cases, source, note FROM inventory_checkpoints ORDER BY checkpoint_date, id"
    ).fetchall()
    for row in checkpoint_rows:
        connection.execute(
            """
            INSERT INTO inventory_checkpoints_v13
                (checkpoint_date, cases, source, note)
            VALUES (?, ?, ?, ?)
            """,
            (
                row["checkpoint_date"],
                row["cases"],
                row["source"],
                row["note"],
            ),
        )

    connection.execute("DROP TABLE purchases")
    connection.execute("DROP TABLE preferences")
    connection.execute("DROP TABLE inventory_checkpoints")
    connection.execute("ALTER TABLE products_v13 RENAME TO products")
    connection.execute("ALTER TABLE preferences_v13 RENAME TO preferences")
    connection.execute("ALTER TABLE purchases_v13 RENAME TO purchases")
    connection.execute("ALTER TABLE inventory_checkpoints_v13 RENAME TO inventory_checkpoints")


def migration_014_allow_half_shot_sizes(connection):
    # Include the replacement tables in the same transaction as their data.
    if not connection.in_transaction:
        connection.execute("BEGIN IMMEDIATE")
    connection.execute(
        """
        CREATE TABLE products_v14 (
            id INTEGER PRIMARY KEY,
            brand TEXT NOT NULL,
            model_part_number TEXT NOT NULL,
            gauge REAL NOT NULL,
            shot REAL NOT NULL,
            payload_oz REAL NOT NULL,
            base TEXT NOT NULL,
            length_in REAL NOT NULL,
            velocity_fps INTEGER NOT NULL,
            UNIQUE (brand, model_part_number)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE preferences_v14 (
            product_id INTEGER PRIMARY KEY REFERENCES products_v14(id),
            position INTEGER NOT NULL UNIQUE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE purchases_v14 (
            id INTEGER PRIMARY KEY,
            product_id INTEGER NOT NULL REFERENCES products_v14(id),
            purchase_date TEXT NOT NULL,
            retailer TEXT NOT NULL,
            package_unit TEXT NOT NULL,
            package_quantity INTEGER NOT NULL,
            rounds_per_package INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            total_cents INTEGER NOT NULL,
            notes TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        INSERT INTO products_v14
            (id, brand, model_part_number, gauge, shot, payload_oz, base, length_in, velocity_fps)
        SELECT id, brand, model_part_number, gauge, CAST(shot AS REAL), payload_oz,
               base, length_in, velocity_fps
        FROM products
        """
    )
    connection.execute(
        "INSERT INTO preferences_v14 (product_id, position) SELECT product_id, position FROM preferences"
    )
    connection.execute(
        """
        INSERT INTO purchases_v14
            (id, product_id, purchase_date, retailer, package_unit, package_quantity,
             rounds_per_package, quantity, total_cents, notes)
        SELECT id, product_id, purchase_date, retailer, package_unit, package_quantity,
               rounds_per_package, quantity, total_cents, notes
        FROM purchases
        """
    )
    connection.execute("DROP TABLE purchases")
    connection.execute("DROP TABLE preferences")
    connection.execute("DROP TABLE products")
    connection.execute("ALTER TABLE products_v14 RENAME TO products")
    connection.execute("ALTER TABLE preferences_v14 RENAME TO preferences")
    connection.execute("ALTER TABLE purchases_v14 RENAME TO purchases")


MIGRATIONS = (
    (1, migration_001_create_base_tables),
    (2, migration_002_normalize_retailers),
    (3, migration_003_create_inventory_checkpoints),
    (4, migration_004_create_preferences),
    (5, migration_005_link_purchases_to_preferences),
    (6, migration_006_remove_dram_equivalent),
    (7, migration_007_normalize_load_measurements),
    (8, migration_008_normalize_purchase_costs),
    (9, migration_009_canonicalize_linked_purchase_loads),
    (10, migration_010_require_purchase_profile),
    (11, migration_011_validate_gauge_values),
    (12, migration_012_add_profile_bases),
    (13, migration_013_normalize_products_and_purchases),
    (14, migration_014_allow_half_shot_sizes),
)


def preference_for_purchase(purchase, preferences):
    product = str(purchase.get("product") or "").strip().lower()
    brand = str(purchase.get("brand") or "").strip().lower()
    model = str(purchase.get("modelPartNumber") or "").strip().lower()
    for preference_id, preference in preferences.items():
        preference_brand = str(preference.get("brand") or "").strip().lower()
        preference_model = str(preference.get("modelPartNumber") or "").strip().lower()
        if model and model == preference_model:
            return preference_id
        if "aa heavy target" in product or (brand == "winchester" and "heavy target" in product):
            if "winchester aa heavy target" == preference_brand:
                return preference_id
        if "nitro" in product and "nitro" in preference_brand:
            return preference_id
        if "gun club" in product and "gun club" in preference_brand:
            return preference_id
    return None


def ensure_purchase_preferences(connection):
    # Legacy startup reconciliation is completed by migration 13. The new
    # relational schema requires every purchase to reference a Product.
    return


def ensure_seed_product(connection, purchase):
    product_text = str(purchase.get("product") or "").strip()
    product_lower = product_text.lower()
    rows = connection.execute(
        "SELECT id, brand, model_part_number FROM products"
    ).fetchall()
    for row in rows:
        if "nitro" in product_lower and "nitro" in row["brand"].lower():
            return row["id"]
        if "gun club" in product_lower and "gun club" in row["brand"].lower():
            return row["id"]

    normalized = normalize_load_fields(purchase)
    brand = f"{purchase.get('brand') or ''} {product_text}".strip()
    model = "GC12L8 / 20230" if "gun club" in product_lower else str(
        normalized.get("modelPartNumber") or product_text
    )
    values = (
        brand,
        model,
        float(normalized.get("gauge") or 12),
        float(normalized["shot"]),
        float(normalized["payload"]),
        str(normalized.get("base") or ""),
        float(normalized["length"]),
        int(normalized["velocity"]),
    )
    cursor = connection.execute(
        """
        INSERT INTO products
            (brand, model_part_number, gauge, shot, payload_oz, base, length_in, velocity_fps)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        values,
    )
    product_id = cursor.lastrowid
    position = connection.execute(
        "SELECT COALESCE(MAX(position), -1) + 1 FROM preferences"
    ).fetchone()[0]
    connection.execute(
        "INSERT INTO preferences (product_id, position) VALUES (?, ?)",
        (product_id, position),
    )
    return product_id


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
        ensure_purchase_preferences(connection)
        has_data = connection.execute("SELECT 1 FROM purchases LIMIT 1").fetchone()
        if not has_data and SEED_PATH.exists():
            seed = json.loads(SEED_PATH.read_text())
            for purchase in seed.get("purchases", []):
                purchase = normalize_purchase(purchase)
                product_id = ensure_seed_product(connection, purchase)
                package_quantity = int(purchase.get("packageQuantity") or 0)
                rounds_per_package = int(purchase.get("roundsPerPackage") or 0)
                connection.execute(
                    """
                    INSERT INTO purchases
                        (product_id, purchase_date, retailer, package_unit, package_quantity,
                         rounds_per_package, quantity, total_cents, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        product_id,
                        str(purchase.get("date") or ""),
                        str(purchase.get("retailer") or purchase.get("source") or ""),
                        str(purchase.get("packageUnit") or ""),
                        package_quantity,
                        rounds_per_package,
                        package_quantity * rounds_per_package,
                        round(float(purchase.get("total") or 0) * 100),
                        str(purchase.get("notes") or ""),
                    ),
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
                        (checkpoint_date, cases, source, note)
                    VALUES (?, ?, 'confirmed', ?)
                    """,
                    (
                        datetime.now(timezone.utc).date().isoformat(),
                        max(0, int(setting["value"])),
                        "Initial checkpoint carried forward from inventory setting",
                    ),
                )


def read_state():
    with connect() as connection:
        purchases = [
            normalize_purchase({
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
                "shot": parse_mixed_number(row["shot"]),
                "shotSize": parse_mixed_number(row["shot"]),
                "payload": row["payload_oz"],
                "loadWeight": row["payload_oz"],
                "base": row["base"],
                "length": row["length_in"],
                "velocity": row["velocity_fps"],
            })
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
        inventory_cases = int(setting["value"]) if setting else 0
        checkpoints = [
            dict(row)
            for row in connection.execute(
                "SELECT id, checkpoint_date AS date, cases, source, note "
                "FROM inventory_checkpoints ORDER BY checkpoint_date ASC, id ASC"
            )
        ]
        preferences = [
            {
                "id": row["product_id"],
                "brand": row["brand"],
                "modelPartNumber": row["model_part_number"],
                "gauge": row["gauge"],
                "shot": parse_mixed_number(row["shot"]),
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
        ]
        return {
            "purchases": purchases,
            "inventoryCases": inventory_cases,
            "inventoryCheckpoints": checkpoints,
            "preferences": preferences,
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
    preferences = payload.get("preferences")
    if preferences is not None and not isinstance(preferences, list):
        raise ValueError("preferences must be an array")
    if preferences is None:
        preferences = read_state()["preferences"]
    if checkpoints is None:
        checkpoints = read_state()["inventoryCheckpoints"]
    with connect() as connection:
        normalized_preferences = []
        product_id_by_client_id = {}
        for preference in preferences:
            client_id = str(preference.get("id") or uuid.uuid4())
            preference_payload = normalize_load_fields(
                {key: value for key, value in preference.items() if key != "id"}
            )
            if float(preference_payload.get("gauge")) not in ALLOWED_GAUGES:
                raise ValueError("gauge must be .410, 12, 20, or 28")
            preference_payload["shot"] = validate_shot(preference_payload.get("shot"))
            if preference_payload.get("base", "") and preference_payload.get("base") not in ALLOWED_BASES:
                raise ValueError("base must be Brass, Steel, Brass Washed, Hybrid Poly, or Aluminum")
            preference_payload.pop("dramEquivalent", None)
            normalized_preferences.append(
                (client_id, preference_payload)
            )

        connection.execute("DELETE FROM purchases")
        connection.execute("DELETE FROM preferences")
        connection.execute("DELETE FROM products")
        for position, (client_id, preference_payload) in enumerate(normalized_preferences):
            numeric_id = int(client_id) if client_id.isdigit() and int(client_id) > 0 else None
            product_values = (
                preference_payload.get("brand", ""),
                preference_payload.get("modelPartNumber", ""),
                float(preference_payload["gauge"]),
                float(preference_payload["shot"]),
                float(preference_payload["payload"]),
                str(preference_payload.get("base", "")),
                float(preference_payload["length"]),
                int(preference_payload["velocity"]),
            )
            if numeric_id is None:
                cursor = connection.execute(
                    """
                    INSERT INTO products
                        (brand, model_part_number, gauge, shot, payload_oz, base, length_in, velocity_fps)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    product_values,
                )
                numeric_id = cursor.lastrowid
            else:
                connection.execute(
                    """
                    INSERT INTO products
                        (id, brand, model_part_number, gauge, shot, payload_oz, base, length_in, velocity_fps)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (numeric_id, *product_values),
                )
            product_id_by_client_id[client_id] = numeric_id
            connection.execute(
                "INSERT INTO preferences (product_id, position) VALUES (?, ?)",
                (numeric_id, position),
            )
        for purchase in purchases:
            purchase = normalize_purchase(purchase)
            client_product_id = str(purchase.get("preferenceId") or purchase.get("productId") or "")
            product_id = product_id_by_client_id.get(client_product_id)
            if product_id is None:
                raise ValueError("every purchase must reference a product")
            package_quantity = int(purchase.get("packageQuantity") or 0)
            rounds_per_package = int(purchase.get("roundsPerPackage") or 0)
            total = purchase.get("total")
            if not purchase.get("date") or package_quantity <= 0 or rounds_per_package <= 0 or total in (None, ""):
                raise ValueError(f"incomplete purchase: {purchase.get('id')}")
            numeric_purchase_id = str(purchase.get("id") or "").isdigit()
            purchase_values = (
                product_id,
                str(purchase.get("date")),
                str(purchase.get("retailer") or purchase.get("source") or ""),
                str(purchase.get("packageUnit") or ""),
                package_quantity,
                rounds_per_package,
                package_quantity * rounds_per_package,
                round(float(total) * 100),
                str(purchase.get("notes") or ""),
            )
            if numeric_purchase_id:
                connection.execute(
                    """
                    INSERT INTO purchases
                        (id, product_id, purchase_date, retailer, package_unit, package_quantity,
                         rounds_per_package, quantity, total_cents, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (int(purchase["id"]), *purchase_values),
                )
            else:
                connection.execute(
                    """
                    INSERT INTO purchases
                        (product_id, purchase_date, retailer, package_unit, package_quantity,
                         rounds_per_package, quantity, total_cents, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    purchase_values,
                )
        connection.execute("DELETE FROM inventory_checkpoints")
        for checkpoint in checkpoints:
            checkpoint_date = str(checkpoint.get("date") or checkpoint.get("checkpoint_date") or "")
            if not checkpoint_date:
                raise ValueError("every inventory checkpoint must have a date")
            cases = max(0, int(checkpoint.get("cases", 0)))
            source = str(checkpoint.get("source") or "confirmed")
            note = str(checkpoint.get("note") or "")
            checkpoint_id = str(checkpoint.get("id") or "")
            checkpoint_values = (checkpoint_date, cases, source, str(checkpoint.get("note") or ""))
            if checkpoint_id.isdigit() and int(checkpoint_id) > 0:
                connection.execute(
                    "INSERT INTO inventory_checkpoints (id, checkpoint_date, cases, source, note) VALUES (?, ?, ?, ?, ?)",
                    (int(checkpoint_id), *checkpoint_values),
                )
            else:
                connection.execute(
                    "INSERT INTO inventory_checkpoints (checkpoint_date, cases, source, note) VALUES (?, ?, ?, ?)",
                    checkpoint_values,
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
