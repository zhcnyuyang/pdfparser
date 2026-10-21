from __future__ import annotations

import json
import logging
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from threading import Condition, Event

import parse_utilities

_condition = Condition()
_stopping = Event()

logger = logging.getLogger(__name__)


@contextmanager
def _database():
    connection = sqlite3.connect(parse_utilities.DATABASE_FILE, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _send(out_type, **content):
    if parse_utilities.queueOut is not None:
        message = {"OutType": out_type}
        if content:
            message["Content"] = content
        parse_utilities.queueOut.put(json.dumps(message))


def clean_a_task(task_id: int, *, include_unfinished: bool = False) -> bool:
    try:
        with _database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            task = connection.execute("SELECT * FROM parsetasks WHERE id = ?", (task_id,)).fetchone()
            if task is None:
                return True
            if not task["finish"] and not include_unfinished:
                return False
            statuses = ("working",) if include_unfinished else ("waiting", "working")
            active = connection.execute(
                "SELECT 1 FROM generatetasks WHERE sourcefile = ? AND option = ? "
                f"AND status IN ({','.join('?' for _ in statuses)}) LIMIT 1",
                (task["sourcefile"], task["option"], *statuses),
            ).fetchone()
            if active is not None:
                return False
            images = connection.execute("SELECT path FROM images WHERE task = ?", (task_id,)).fetchall()
            for image in images:
                Path(image["path"]).unlink(missing_ok=True)
            target = Path(task["targfile"])
            target.unlink(missing_ok=True)
            if include_unfinished and not task["finish"]:
                target.with_name(target.name + ".tmp").unlink(missing_ok=True)
                resources = target.parent / f"{target.stem}_resources" / str(task_id)
                if not resources.resolve().is_relative_to(target.parent.resolve()):
                    raise OSError("Parse task resources are outside the cache directory")
                if resources.is_symlink():
                    resources.unlink()
                elif resources.exists():
                    shutil.rmtree(resources)
            connection.execute("DELETE FROM images WHERE task = ?", (task_id,))
            connection.execute("DELETE FROM parsetasks WHERE id = ?", (task_id,))
        return True
    except OSError:
        logger.exception("Failed to clean parse task %s", task_id)
        return False


def _progress(value):
    parse_utilities.clean_status.progress = value
    _send("CleanTaskProgress", Progress=value)


def clean_tasks_before(day: int):
    if type(day) is not int or day < 0:
        raise ValueError("day must be a non-negative integer")
    with _database() as connection:
        if day == 0:
            tasks = connection.execute("SELECT id FROM parsetasks ORDER BY id").fetchall()
        else:
            cutoff = (datetime.now() - timedelta(days=day)).isoformat(sep=" ", timespec="milliseconds")
            tasks = connection.execute(
                "SELECT id FROM parsetasks WHERE julianday(last_use_time) < julianday(?) ORDER BY id",
                (cutoff,),
            ).fetchall()
    _progress(0.0)
    for index, task in enumerate(tasks, start=1):
        if _stopping.is_set():
            return
        clean_a_task(task["id"])
        _progress(index / len(tasks))
    if not tasks:
        _progress(1.0)


def commit_clean_task(content):
    with _condition:
        if parse_utilities.clean_status.cleaning:
            _send("CleanTaskPushback")
            return
        days = content.get("daysbefore") if isinstance(content, dict) else None
        if type(days) is not int or days < -1:
            _send("CleanTaskPushback")
            return
        parse_utilities.clean_status.progress = 0.0
        parse_utilities.clean_current_task.days_before = days
        parse_utilities.clean_status.cleaning = True
        _condition.notify_all()

def regular_clean() -> None:
    if not parse_utilities.DATABASE_FILE.exists():
        return
    connection = sqlite3.connect(parse_utilities.DATABASE_FILE)
    try:
        row = connection.execute(
            "SELECT auto_clean_day FROM settings ORDER BY id DESC LIMIT 1"
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return
    clean_day = row[0]
    if type(clean_day) is int and clean_day >= 0:
        commit_clean_task({"daysbefore": clean_day})

def wait_until_idle():
    with _condition:
        _condition.wait_for(lambda: not parse_utilities.clean_status.cleaning or _stopping.is_set())
        return not _stopping.is_set()


def reset():
    with _condition:
        _stopping.clear()
        parse_utilities.clean_status.cleaning = False
        parse_utilities.clean_status.progress = 0.0
        parse_utilities.clean_current_task.days_before = -1


def request_stop():
    with _condition:
        _stopping.set()
        _condition.notify_all()


def clean_loop():
    while True:
        with _condition:
            _condition.wait_for(lambda: parse_utilities.clean_status.cleaning or _stopping.is_set())
            if _stopping.is_set():
                return
            days = parse_utilities.clean_current_task.days_before
        try:
            if days != -1:
                _send("CleanTaskStart")
                clean_tasks_before(days)
        except Exception:
            logger.exception("Cleanup failed")
        finally:
            with _condition:
                parse_utilities.clean_status.cleaning = False
                parse_utilities.clean_current_task.days_before = -1
                if days != -1:
                    _send("CleanTaskFinish")
                _condition.notify_all()
