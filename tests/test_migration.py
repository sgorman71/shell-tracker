import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backup
import server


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
