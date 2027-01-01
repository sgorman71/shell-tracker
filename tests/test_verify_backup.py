import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import server


class VerifyBackupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "snapshot.sqlite3"
        with patch.multiple(server, DATA_DIR=self.root, DB_PATH=self.source,
                            SEED_PATH=self.root / "absent.json"):
            server.initialize()
            with closing(server.connect()) as db, db:
                db.execute("DELETE FROM preferences")
                db.execute("DELETE FROM products")
                db.execute("INSERT INTO products VALUES (5,'Test','A',12,7.5,1,'',2.75,1000)")
                db.execute("INSERT INTO preferences VALUES (5,0)")
                db.execute("INSERT INTO purchases VALUES (9,5,'2026-01-01','Test','box',1,25,25,999,'')")
                db.execute("INSERT INTO settings VALUES ('inventoryCases','2')")
                db.execute("INSERT INTO inventory_checkpoints VALUES (7,'2026-01-02',2,'confirmed','')")
            self.state = server.read_state()

    def check_cli(self, expected, *args, source=None):
        before = self.source.read_bytes()
        forbidden = self.root / "unused"
        result = subprocess.run(
            [sys.executable, str(Path(server.__file__).parent / "scripts/verify-backup.py"),
             str(source or self.source), *args],
            env=dict(os.environ, SHELL_TRACKER_DATA_DIR=str(forbidden),
                     SHELL_TRACKER_BACKUP_DIR=str(forbidden)),
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertFalse(forbidden.exists())
        return result.stderr

    def test_round_trip_and_mismatch(self):
        paired = self.root / "paired.json"
        paired.write_text(json.dumps(self.state))
        self.check_cli(0, "--json", paired)
        self.state["purchases"][0]["total"] = 99.99
        paired.write_text(json.dumps(self.state))
        self.assertIn("paired JSON restore differed", self.check_cli(1, "--json", paired))
        paired.write_text("{}")
        self.assertIn("incomplete", self.check_cli(1, "--json", paired))

    def test_link_checks_snapshot_and_alias_sidecars(self):
        alias = self.root / "alias.sqlite3"
        alias.symlink_to(self.source.name)
        self.check_cli(0, source=alias)
        for path in (self.source, alias):
            for suffix in ("-wal", "-journal", "-shm"):
                with self.subTest(path=path.name, suffix=suffix):
                    sidecar = Path(str(path) + suffix)
                    sidecar.touch()
                    try:
                        self.assertIn("without sidecars", self.check_cli(1, source=alias))
                    finally:
                        sidecar.unlink()

    def test_rejects_broken_relationship(self):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("UPDATE purchases SET product_id=999")
        self.assertIn("foreign key", self.check_cli(1))

    def test_rejects_corrupt_and_empty_input(self):
        for contents in (b"not a database", b""):
            self.source.write_bytes(contents)
            self.check_cli(1)
