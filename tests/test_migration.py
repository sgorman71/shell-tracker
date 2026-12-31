import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backup
import server


class NumberParsingTests(unittest.TestCase):
    def test_units_fractions_and_legacy_fallback(self):
        for text, expected in [
            ("1 1/8 OZ", 1.125), ("2\t3 / 4 in", 2.75), ("1⅛oz", 1.125),
            ("1200 FPS", 1200), ("7½", 7.5), ("1/2", 12), ("1.25", 1.25),
            ("1\u2003٢/٤", 1.5), ("1 2/3/4", 1234), ("", None),
        ]:
            with self.subTest(text=text):
                actual = server.parse_mixed_number(text)
                self.assertEqual(actual, expected)
                self.assertIs(type(actual), type(expected))

    def test_long_whitespace_and_aliases(self):
        gap = " " * 20000
        self.assertEqual(server.parse_mixed_number("1" + gap + "1 / 8" + gap + "oz"), 1.125)
        self.assertEqual(server.parse_mixed_number("7" + gap + "x"), 7)
        row = server.normalize_load_fields({"loadWeight": "1 1/8 oz", "shotSize": "7½"})
        self.assertEqual(row["payload"], 1.125)
        self.assertEqual(row["shot"], 7.5)


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for module in (backup, server):
            paths = patch.multiple(module, DATA_DIR=self.root,
                                   DB_PATH=self.root / "test.sqlite3",
                                   BACKUP_DIR=self.root / "backups")
            paths.start()
            self.addCleanup(paths.stop)
        seed = patch.object(server, "SEED_PATH", self.root / "absent.json")
        seed.start()
        self.addCleanup(seed.stop)

    def legacy(self):
        with patch.object(server, "MIGRATIONS", server.MIGRATIONS[:-1]):
            server.initialize()
        with server.connect() as db:
            db.execute("DELETE FROM preferences")
            db.execute("DELETE FROM products")
            db.execute("INSERT INTO products VALUES (5,'Test','A',12,7,1,'',2.75,1000)")
            db.execute("INSERT INTO preferences VALUES (5,0)")
            db.execute("INSERT INTO purchases VALUES (9,5,'2026-01-01','Test','box',1,25,25,999,'')")

    def test_upgrade_twice(self):
        self.legacy()
        server.initialize()
        server.initialize()
        with server.connect() as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            row = db.execute("SELECT id, product_id, total_cents FROM purchases").fetchone()
            self.assertEqual(tuple(row), (9, 5, 999))
            self.assertEqual(tuple(db.execute("SELECT * FROM preferences").fetchone()), (5, 0))
            self.assertEqual(db.execute("SELECT typeof(shot) FROM products").fetchone()[0], "real")

    def test_rollback_and_retry(self):
        self.legacy()
        with self.assertRaises(sqlite3.IntegrityError), server.connect() as db:
            server.migration_014_allow_half_shot_sizes(db)
            db.execute("INSERT INTO preferences VALUES (999,9)")
        with server.connect() as db:
            self.assertEqual(db.execute("SELECT max(migration_id) FROM schema_metadata").fetchone()[0], 13)
            self.assertEqual(db.execute("SELECT typeof(shot) FROM products").fetchone()[0], "integer")
        server.initialize()

    def test_fraction_and_backup(self):
        server.initialize()
        server.write_state({"preferences": [dict(brand="Test", modelPartNumber="A",
                            gauge=12, shot=7.5, payload=1, length=2.75, velocity=1000)]})
        self.assertTrue(backup.backup_once())
        snapshot = next(backup.BACKUP_DIR.glob("shell_tracker-[0-9]*.json"))
        server.write_state(json.loads(snapshot.read_text()))
        self.assertEqual(server.read_state()["preferences"][0]["shot"], 7.5)
        with sqlite3.connect(next(backup.BACKUP_DIR.glob("*.sqlite3"))) as db:
            self.assertEqual(db.execute("SELECT shot FROM products").fetchone()[0], 7.5)
        for value in (0, -1, 7.25, None):
            with self.assertRaises(ValueError):
                server.validate_shot(value)
