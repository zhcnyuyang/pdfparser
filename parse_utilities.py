from __future__ import annotations

from multiprocessing import Array, Queue, Value
from contextlib import closing, contextmanager
from ctypes import Structure, c_char, c_double, c_longlong
from dataclasses import dataclass, field
import os
import logging
import sqlite3
import sys
from datetime import datetime
from enum import IntEnum
from pathlib import Path
from threading import Event, Thread

from schema_updates import synchronize_schema

if getattr(sys, "frozen", False):
    FILES_DIR = Path(sys.executable).resolve().parent / "files"
    DB_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "PdfParser"
else:
    PROJECT_DIR = Path(__file__).resolve().parent
    FILES_DIR = PROJECT_DIR / "files"
    DB_DIR = PROJECT_DIR / "devdatas"

DATABASE_FILE = DB_DIR / "data.db"
DATABASE_SCHEMA_FILE = FILES_DIR / "config.sql"
LOG_ENABLED = True


class _DailyFileHandler(logging.FileHandler):
    def __init__(self):
        self._log_date = None
        self._log_directory = None
        super().__init__(self._filename(), encoding="utf-8", delay=True)

    def _filename(self):
        self._log_date = datetime.now().strftime("%Y%m%d")
        self._log_directory = DATABASE_FILE.parent / "logs"
        return str(self._log_directory / f"{self._log_date}_log.txt")

    def emit(self, record):
        with self.lock:
            if (datetime.now().strftime("%Y%m%d") != self._log_date
                    or DATABASE_FILE.parent / "logs" != self._log_directory):
                if self.stream is not None:
                    self.stream.close()
                    self.stream = None
                self.baseFilename = os.path.abspath(self._filename())
            self._log_directory.mkdir(parents=True, exist_ok=True)
            super().emit(record)


def close_logging() -> None:
    logger = logging.getLogger("workthread")
    for handler in logger.handlers[:]:
        if isinstance(handler, _DailyFileHandler):
            logger.removeHandler(handler)
            handler.close()


def configure_logging():
    close_logging()
    logger = logging.getLogger("workthread")
    logger.disabled = not LOG_ENABLED
    if LOG_ENABLED:
        logger.setLevel(logging.INFO)
        handler = _DailyFileHandler()
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s [%(processName)s:%(threadName)s] %(message)s"
        ))
        logger.addHandler(handler)
    logger.propagate = False

OPTION = "standard"
STORAGE_DIR = DB_DIR

queueIn, queueOut = None, None
TaskLeft = False
Cleaning = False


class ShutdownAfterTasks(IntEnum):
    OFF = 0
    WAITING = 1
    ARMED = 2
    FAILED = 3


shutdown_after_tasks = Value("b", ShutdownAfterTasks.OFF)

# Generate tasks stay unfinished through both PDF parsing and file export.
PENDING_TASKS_SQL = """
SELECT EXISTS(SELECT 1 FROM generatetasks WHERE status IS NOT 'finish')
    OR EXISTS(SELECT 1 FROM translatetasks WHERE status IS NOT 'done') AS pending
"""


class _SharedParseTask(Structure):
    _fields_ = [("id", c_longlong), ("progress", c_double), ("stage", c_char * 20)]


@dataclass
class ActiveParseTask:
    id: int
    progress: float
    thread: Thread
    stop: Event = field(default_factory=Event)


class CurrentParseTasks:
    def __init__(self):
        self.tasks: list[ActiveParseTask] = []
        self._shared = Array(_SharedParseTask, 64)

    def __getstate__(self):
        return self._shared

    def __setstate__(self, shared):
        self.tasks = []
        self._shared = shared

    def add(self, task_id: int, thread: Thread) -> ActiveParseTask:
        with self._shared.get_lock():
            slot = next((item for item in self._shared if item.id == 0), None)
            if slot is None:
                raise RuntimeError("Too many active parse tasks")
            task = ActiveParseTask(task_id, 0.0, thread)
            self.tasks.append(task)
            slot.id = task_id
            slot.progress = 0.0
            slot.stage = b""
            return task

    def update_progress(self, task_id: int, progress: float, stage: str | None = None) -> None:
        with self._shared.get_lock():
            for task in self.tasks:
                if task.id == task_id:
                    task.progress = progress
                    break
            for slot in self._shared:
                if slot.id == task_id:
                    slot.progress = progress
                    if stage is not None:
                        slot.stage = stage.encode("ascii")
                    break

    def get(self, task_id: int) -> ActiveParseTask | None:
        with self._shared.get_lock():
            return next((task for task in self.tasks if task.id == task_id), None)

    def remove(self, task_id: int) -> None:
        with self._shared.get_lock():
            self.tasks = [task for task in self.tasks if task.id != task_id]
            for slot in self._shared:
                if slot.id == task_id:
                    slot.id = 0
                    slot.progress = 0.0
                    break

    def snapshot(self) -> list[dict]:
        with self._shared.get_lock():
            return [
                {"id": slot.id, "curprogress": slot.progress,
                 **({"stage": slot.stage.decode("ascii")} if slot.stage else {})}
                for slot in self._shared if slot.id != 0
            ]


current_parse_tasks = CurrentParseTasks()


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

@contextmanager
def database():
    with closing(sqlite3.connect(DATABASE_FILE, timeout=30)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection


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
