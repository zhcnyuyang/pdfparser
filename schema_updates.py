from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from sqlite_utils import Database
from sqlite_utils.db import quote_identifier


def _schema(db: Database) -> dict:
    return {
        (row["type"], row["name"]): row
        for row in db.query(
            "SELECT type, name, tbl_name, sql FROM sqlite_schema "
            "WHERE name NOT GLOB 'sqlite_*' AND sql IS NOT NULL"
        )
    }


def synchronize_schema(database_file: Path, schema_file: Path) -> None:
    """Apply a schema snapshot, preserving shared columns and rolling back on failure."""
    target = Database(memory=True)
    try:
        # Export scripts may contain DROP and transaction statements: isolate them.
        target.executescript(schema_file.read_text(encoding="utf-8-sig"))
        desired = _schema(target)
        database_file.parent.mkdir(parents=True, exist_ok=True)
        db = Database(str(database_file))
        try:
            existing = _schema(db)
            if existing == desired:
                return
            if existing:
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                backup_path = database_file.with_name(f"{database_file.name}.{stamp}.bak")
                with closing(sqlite3.connect(backup_path)) as backup:
                    db.conn.backup(backup)
            db.execute("PRAGMA foreign_keys = OFF")
            db.execute("BEGIN IMMEDIATE")
            try:
                legacy_links = any(
                    row["from"] == "relatedparsetaskid" and row["table"] == "parsetasks"
                    for row in db.query("PRAGMA foreign_key_list(translatetasks)")
                )
                changed_tables = {
                    name for kind, name in existing.keys() | desired.keys()
                    if kind == "table" and existing.get((kind, name)) != desired.get((kind, name))
                }
                # Remove dependent objects before rebuilding, and restore them afterwards.
                recreate = set()
                for key, obj in existing.items():
                    if obj["type"] != "table" and (
                        obj != desired.get(key) or obj["tbl_name"] in changed_tables
                        or (changed_tables and obj["type"] == "view")
                    ):
                        db.execute(f"DROP {obj['type']} {quote_identifier(obj['name'])}")
                        recreate.add(key)
                for name in changed_tables:
                    key = ("table", name)
                    quoted = quote_identifier(name)
                    old, new = existing.get(key), desired.get(key)
                    if old and new:
                        columns = {c.name for c in db[name].columns}
                        shared = [
                            row["name"] for row in target.query(f"PRAGMA table_xinfo({quoted})")
                            if row["hidden"] == 0 and row["name"] in columns
                        ]
                        if not shared and db[name].count:
                            raise ValueError(f"Cannot preserve rows in {name}: no shared columns")
                        sequence = None
                        if "sqlite_sequence" in db.table_names():
                            sequence = db.execute(
                                "SELECT seq FROM sqlite_sequence WHERE name = ?", [name]
                            ).fetchone()
                        temp = quote_identifier("migration_" + uuid4().hex)
                        db.execute(f"CREATE TEMP TABLE {temp} AS SELECT * FROM {quoted}")
                        db.execute(f"DROP TABLE {quoted}")
                        # Exact DDL preserves CHECK, UNIQUE, defaults and foreign keys;
                        # sqlite-utils transform() cannot represent all these constraints.
                        db.execute(new["sql"])
                        if shared:
                            names = ", ".join(map(quote_identifier, shared))
                            db.execute(f"INSERT OR ABORT INTO {quoted} ({names}) SELECT {names} FROM {temp}")
                        db.execute(f"DROP TABLE {temp}")
                        if sequence and "AUTOINCREMENT" in new["sql"].upper():
                            db.execute("DELETE FROM sqlite_sequence WHERE name = ?", [name])
                            db.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)",
                                       [name, sequence[0]])
                    elif new:
                        db.execute(new["sql"])
                    else:
                        db.execute(f"DROP TABLE {quoted}")
                if legacy_links and ("table", "translatetasks") in desired:
                    # Older links pointed at the PDF cache, whose ids are unrelated to exports.
                    db.execute("""
                        UPDATE translatetasks AS t SET relatedparsetaskid = (
                            SELECT g.id FROM generatetasks g JOIN parsetasks p ON g.sourcefile = p.sourcefile
                            WHERE p.id = t.relatedparsetaskid
                              AND (g.targfile = t.sourcefile OR
                                   (p.sourcefile = t.sourcefile AND (
                                       (t.targfile LIKE '%.md' AND g.targfile LIKE '%.md') OR
                                       (t.targfile LIKE '%.docx' AND g.targfile LIKE '%.docx') OR
                                       (t.targfile LIKE '%.epub' AND g.targfile LIKE '%.epub')
                                   )))
                            ORDER BY g.id DESC LIMIT 1
                        ) WHERE relatedparsetaskid IS NOT NULL
                    """)
                for key, obj in desired.items():
                    if obj["type"] != "table" and (key in recreate or existing.get(key) != obj):
                        db.execute(obj["sql"])
                violations = list(db.query("PRAGMA foreign_key_check"))
                if violations:
                    raise ValueError(f"Schema update violates foreign keys: {violations}")
                db.conn.commit()
            except BaseException:
                db.conn.rollback()
                raise
            finally:
                db.execute("PRAGMA foreign_keys = ON")
        finally:
            db.conn.close()
    finally:
        target.conn.close()
