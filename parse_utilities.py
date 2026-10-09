from __future__ import annotations

from multiprocessing import Process, Queue
import os
import sqlite3
import sys
from pathlib import Path

FILES_DIR = Path(__file__).resolve().parent / "files"
DB_DIR = (
    Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "PdfParser"
    if getattr(sys, "frozen", False)
    else FILES_DIR
)
DATABASE_FILE = DB_DIR / "data.db"
DATABASE_SCHEMA_FILE = FILES_DIR / "config.sql"

OPTION = "standard"
STORAGE_DIR = (
    Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "PdfParser"
    if getattr(sys, "frozen", False)
    else FILES_DIR
)

queueIn, queueOut = None, None
TaskLeft = False

def initialize_queues():
    global queueIn, queueOut
    queueIn = Queue()
    queueOut = Queue()

def apply_config() -> None:
    global OPTION, STORAGE_DIR

    if not DATABASE_FILE.exists():
        return

    connection = sqlite3.connect(DATABASE_FILE)
    try:
        row = connection.execute(
            "SELECT storage_dir, option FROM settings ORDER BY id DESC LIMIT 1"
        ).fetchone()
    finally:
        connection.close()

    if row is None:
        return

    storage_dir, option = row
    if storage_dir:
        STORAGE_DIR = Path(storage_dir)
    if option:
        OPTION = option

def initialize_database() -> None:
    if DATABASE_FILE.exists():
        apply_config()
        return

    schema = DATABASE_SCHEMA_FILE.read_text(encoding="utf-8")
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    DB_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_FILE)
    try:
        connection.executescript(schema)
    finally:
        connection.close()
    apply_config()
