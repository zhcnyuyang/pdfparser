from __future__ import annotations

import sqlite3

FILES_DIR = Path(__file__).resolve().parent / "files"
DATABASE_FILE = FILES_DIR / "data.db"
DATABASE_SCHEMA_FILE = FILES_DIR / "config.sql"

def initialize_database() -> None:
    if DATABASE_FILE.exists():
        return

    schema = DATABASE_SCHEMA_FILE.read_text(encoding="utf-8")
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_FILE)
    try:
        connection.executescript(schema)
    finally:
        connection.close()