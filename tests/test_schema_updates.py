import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from schema_updates import synchronize_schema


SCHEMA_FILE = Path(__file__).resolve().parents[1] / "files" / "config.sql"


class SchemaUpdateTests(unittest.TestCase):
    def test_legacy_task_targets_can_repeat_after_migration(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        database = directory / "data.db"
        legacy_tables = (
            "CREATE TABLE IF NOT EXISTS generatetasks ",
            "CREATE TABLE IF NOT EXISTS parsetasks ",
        )
        legacy_schema = "\n".join(
            line.replace("targfile TEXT NOT NULL,", "targfile TEXT NOT NULL UNIQUE,")
            if line.startswith(legacy_tables) else line.replace(
                "relatedparsetaskid INTEGER REFERENCES generatetasks",
                "relatedparsetaskid INTEGER REFERENCES parsetasks",
            )
            for line in SCHEMA_FILE.read_text(encoding="utf-8").splitlines()
            if not line.strip().startswith("config TEXT")
        )
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.executescript(legacy_schema)
            connection.executescript("""
                INSERT INTO parsetasks (id, sourcefile, targfile, finish)
                VALUES (7, 'original.pdf', 'cache.json', 1);
                INSERT INTO generatetasks (id, sourcefile, targfile, status)
                VALUES (9, 'original.pdf', 'output.epub', 'finish'),
                       (20, 'removed.pdf', 'removed.epub', 'waiting');
                DELETE FROM generatetasks WHERE id = 20;
                INSERT INTO images (id, path, time, task) VALUES (5, 'image.png', '2026-01-01', 7);
                INSERT INTO translatetasks (id, sourcefile, targfile, starttime, finishtime, relatedparsetaskid)
                VALUES (3, 'original.pdf', 'translated.epub', '', '', 7);
            """)

        synchronize_schema(database, SCHEMA_FILE)

        backups = list(directory.glob("data.db.*.bak"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as backup:
            with self.assertRaises(sqlite3.IntegrityError):
                backup.execute("INSERT INTO parsetasks (sourcefile, targfile) VALUES ('new.pdf', 'cache.json')")
            with self.assertRaises(sqlite3.IntegrityError):
                backup.execute("INSERT INTO generatetasks (sourcefile, targfile) VALUES ('new.pdf', 'output.epub')")

        with closing(sqlite3.connect(database)) as connection, connection:
            self.assertEqual(connection.execute("SELECT id, finish FROM parsetasks").fetchall(), [(7, 1)])
            self.assertEqual(connection.execute("SELECT id, status FROM generatetasks").fetchall(), [(9, "finish")])
            self.assertEqual(connection.execute("SELECT task FROM images WHERE id = 5").fetchone(), (7,))
            self.assertEqual(
                connection.execute("SELECT relatedparsetaskid, config FROM translatetasks WHERE id = 3").fetchone(),
                (9, "{}"),
            )
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            connection.execute("INSERT INTO parsetasks (sourcefile, targfile) VALUES ('new.pdf', 'cache.json')")
            cursor = connection.execute(
                "INSERT INTO generatetasks (sourcefile, targfile) VALUES ('new.pdf', 'output.epub')"
            )
            self.assertEqual(cursor.lastrowid, 21)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("INSERT INTO parsetasks (sourcefile, targfile) VALUES ('new.pdf', 'other.json')")

        synchronize_schema(database, SCHEMA_FILE)
        self.assertEqual(list(directory.glob("data.db.*.bak")), backups)
