from __future__ import annotations

from multiprocessing import Array, Queue
from dataclasses import dataclass
import os
import sqlite3
import sys
from pathlib import Path

from schema_updates import synchronize_schema

FILES_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
) / "files"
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
Cleaning = False
CurrentProgress=0.0


class CleanStatus:
    def __init__(self):
        self._values = Array("d", [0.0, 0.0])

    @property
    def cleaning(self):
        return bool(self._values[0])

    @cleaning.setter
    def cleaning(self, value):
        self._values[0] = bool(value)

    @property
    def progress(self):
        return self._values[1]

    @progress.setter
    def progress(self, value):
        self._values[1] = float(value)

    def snapshot(self):
        with self._values.get_lock():
            return {"cleaning": self.cleaning, "progress": self.progress}


@dataclass
class CleanCurrentTask:
    days_before: int = -1


clean_status = CleanStatus()
clean_current_task = CleanCurrentTask()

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
    synchronize_schema(DATABASE_FILE, DATABASE_SCHEMA_FILE)
    apply_config()
