from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from document_export import EXPORT_FILE_TYPES, EXPORT_FORMATS


class WebApi:
    def __init__(self):
        # pywebview recursively exposes public attributes of js_api.
        self._window = None

    def _set_window(self, window):
        self._window = window

    def _send_to_frontend(self, message: str, *, callback="window.taskListener.onTaskUpdate") -> None:
        if self._window is None:
            raise RuntimeError("Window is not initialized")
        # Encode the argument as a JS string literal, preserving the original message.
        self._window.evaluate_js(
            f"{callback}({json.dumps(message)});"
        )

    def _notify_frontend(self, out_type, content, *, callback="window.taskListener.onTaskUpdate") -> None:
        self._send_to_frontend(json.dumps({"OutType": out_type, "Content": content}), callback=callback)

    def _execute(self, sql, parameters=(), *, many=False):
        import sqlite3

        import parse_utilities

        connection = sqlite3.connect(parse_utilities.DATABASE_FILE, timeout=30)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                if many:
                    rows = []
                    for parameter in parameters:
                        cursor = connection.execute(sql, parameter)
                        if cursor.description is not None:
                            rows.extend(dict(row) for row in cursor.fetchall())
                    return rows
                else:
                    cursor = connection.execute(sql, parameters)
                if cursor.description is not None:
                    return [dict(row) for row in cursor.fetchall()]
        finally:
            connection.close()

    def _send(self, in_type, content=None):
        import parse_utilities

        if parse_utilities.queueIn is None:
            raise RuntimeError("queueIn is not initialized")
        message = {"InType": in_type}
        if content is not None:
            message["Content"] = content
        parse_utilities.queueIn.put(json.dumps(message))

    def get_current_clean_status(self) -> dict:
        import parse_utilities

        return parse_utilities.clean_status.snapshot()

    def do_clean(self, day: int) -> None:
        if type(day) is not int or day < 0:
            raise ValueError("day must be a non-negative integer")
        self._send("CleanTaskCommit", {"daysbefore": day})

    def shut_down(self) -> None:
        self._send("Close")

    def get_shutdown_after_tasks(self) -> str:
        from parse_utilities import ShutdownAfterTasks, shutdown_after_tasks

        return ShutdownAfterTasks(shutdown_after_tasks.value).name.lower()

    def set_shutdown_after_tasks(self, enabled: bool) -> str:
        from parse_utilities import PENDING_TASKS_SQL, ShutdownAfterTasks, shutdown_after_tasks

        if type(enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        if enabled and sys.platform != "win32":
            raise RuntimeError("此功能需要 Windows。")

        with shutdown_after_tasks.get_lock():
            if not enabled:
                shutdown_after_tasks.value = ShutdownAfterTasks.OFF
            elif shutdown_after_tasks.value in (ShutdownAfterTasks.OFF, ShutdownAfterTasks.FAILED):
                pending = self._execute(PENDING_TASKS_SQL)[0]["pending"]
                shutdown_after_tasks.value = ShutdownAfterTasks.ARMED if pending else ShutdownAfterTasks.WAITING
            return self.get_shutdown_after_tasks()

    def select_source_files(self) -> list[str]:
        if self._window is None:
            raise RuntimeError("Window is not initialized")
        selected = self._window.create_file_dialog(
            allow_multiple=True,
            file_types=("PDF files (*.pdf)",),
        )
        return [str(Path(path).resolve()) for path in selected or ()]

    def get_directory_browser_state(self) -> dict:
        return self._directory_browser_state()

    def select_directory(self, path: str = "") -> str | None:
        import webview

        if self._window is None:
            raise RuntimeError("Window is not initialized")
        selected = self._window.create_file_dialog(
            webview.FileDialog.FOLDER, directory=path,
        )
        return str(Path(selected[0]).resolve()) if selected else None

    def select_target_file(self, path: str) -> str | None:
        import webview

        if self._window is None:
            raise RuntimeError("Window is not initialized")
        target = Path(path)
        selected = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(target.parent),
            save_filename=target.name,
            file_types=EXPORT_FILE_TYPES,
        )
        if not selected:
            return None
        result = Path(selected[0])
        if result.suffix.lower() not in EXPORT_FORMATS:
            raise ValueError(f"请选择以下格式的目标文件（{'、'.join(EXPORT_FORMATS)}）。")
        return str(result.resolve())

    def open_target_directory(self, path: str) -> None:
        import subprocess

        target = Path(path)
        if not target.is_absolute() or not target.parent.is_dir():
            raise ValueError("目标目录不存在或无法访问。")
        directory = str(target.parent.resolve())
        if sys.platform == "win32":
            os.startfile(directory)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", directory])
        else:
            subprocess.Popen(["xdg-open", directory])

    def open_target_file(self, path: str) -> None:
        import subprocess

        target = Path(path)
        if not target.is_absolute() or not target.is_file():
            raise ValueError("目标文件不存在或无法访问。")
        filename = str(target.resolve())
        if sys.platform == "win32":
            os.startfile(filename)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", filename])
        else:
            subprocess.Popen(["xdg-open", filename])

    def _directory_browser_state(self) -> dict:
        if sys.platform == "win32":
            import ctypes
            mask = ctypes.windll.kernel32.GetLogicalDrives()
            roots = [Path(f"{chr(65 + index)}:/") for index in range(26) if mask & (1 << index)]
        else:
            roots = [Path("/")]
        drives = []
        for root in roots:
            try:
                usage = shutil.disk_usage(root)
                drives.append({"path": str(root), "free": usage.free, "total": usage.total})
            except OSError:
                drives.append({"path": str(root), "free": 0, "total": 0})
        return {"home": str(Path.home()), "drives": drives}

    def list_directory(self, value: str) -> dict:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("请选择目录。")
        root = Path(os.path.expandvars(value.strip())).expanduser()
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("目录不存在或无法访问。")
        root = root.resolve()
        folders = []
        for child in root.iterdir():
            try:
                if child.is_dir():
                    folders.append({"name": child.name, "path": str(child)})
            except OSError:
                continue
        return {"path": str(root), "parent": str(root.parent),
                "folders": sorted(folders, key=lambda item: item["name"].casefold())}

    def parse_task_new(self, tasks: list[dict]) -> None:
        from parse_utilities import ShutdownAfterTasks, shutdown_after_tasks

        parameters = [
            (task["sourcefile"], task["targetfile"], task["option"])
            for task in tasks
        ]
        with shutdown_after_tasks.get_lock():
            rows = self._execute(
                "INSERT INTO generatetasks (sourcefile, targfile, option, status) "
                "VALUES (?, ?, ?, 'waiting') RETURNING id, sourcefile, targfile, option",
                parameters,
                many=True,
            )
            if rows and shutdown_after_tasks.value == ShutdownAfterTasks.WAITING:
                shutdown_after_tasks.value = ShutdownAfterTasks.ARMED
        self._notify_frontend("ParseTaskCreated", [{
            "ParseTaskId": row["id"],
            "ParseTaskSourceFile": row["sourcefile"],
            "ParseTaskTargFile": row["targfile"],
            "ParseTaskOption": row["option"],
        } for row in rows])
        self._send("NewParseTask")


    def config_system(self, config: dict) -> None:
        from datetime import datetime

        self._execute(
            "INSERT INTO settings (storage_dir, option, mineru_dir, auto_clean_day, confirmed_time) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                config["storage_dir"],
                config["option"],
                config["mineru_dir"],
                config["auto_clean_day"],
                datetime.now().isoformat(sep=" ", timespec="seconds"),
            ),
        )
        self._send("ApplyConfig")
        self._notify_frontend("ConfigUpdate", {
            "storage_dir": config["storage_dir"],
            "option": config["option"],
            "mineru_dir": config["mineru_dir"],
            "auto_clean_day": config["auto_clean_day"],
        }, callback="window.configListener.onConfigUpdate")

    def parse_task_modify(self, task: dict) -> None:
        rows = self._execute(
            "UPDATE generatetasks SET sourcefile = ?, targfile = ?, option = ? "
            "WHERE id = ? AND status = 'waiting' "
            "RETURNING id, sourcefile, targfile, option",
            (task["sourcefile"], task["targfile"], task["option"], task["id"]),
        )
        if rows:
            row = rows[0]
            self._notify_frontend("TaskUpdate", [{
                "ParseTaskId": row["id"],
                "ParseTaskChangeType": "modify",
                "ParseTaskSourceFile": row["sourcefile"],
                "ParseTaskTargFile": row["targfile"],
                "ParseTaskOption": row["option"],
            }])

    def parse_task_delete(self, task_id: int) -> None:
        rows = self._execute(
            "DELETE FROM generatetasks WHERE id = ? AND status = 'waiting' RETURNING id",
            (task_id,),
        )
        if rows:
            self._notify_frontend("TaskUpdate", [{
                "ParseTaskId": rows[0]["id"],
                "ParseTaskChangeType": "delete",
            }])

    def parse_task_stop(self, task_id: int) -> None:
        import parse_utilities

        if type(task_id) is not int or task_id < 1:
            raise ValueError("task_id must be a positive integer")
        if not any(task["id"] == task_id for task in parse_utilities.current_parse_tasks.snapshot()):
            raise ValueError("Task is not currently parsing")
        self._send("ParseTaskStop", {"ParseTaskId": task_id})

    def parse_task_list(self) -> list[dict]:
        return self._execute(
            "SELECT id, sourcefile, targfile, option FROM generatetasks "
            "WHERE status = 'waiting' ORDER BY id ASC LIMIT 50"
        )

    def parse_task_more(self, task_id: int) -> list[dict]:
        return self._execute(
            "SELECT id, sourcefile, targfile, option FROM generatetasks "
            "WHERE status = 'waiting' AND id > ? ORDER BY id ASC LIMIT 20",
            (task_id,),
        )

    def parse_task_next(self, task_id: int) -> dict:
        return self._execute(
            "SELECT id, sourcefile, targfile, option FROM generatetasks "
            "WHERE status = 'waiting' AND id > ? ORDER BY id ASC LIMIT 1",
            (task_id,),
        )

    def parse_finish_list(self) -> list[dict]:
        return self._execute(
            "SELECT id, sourcefile, targfile, option, finishtime FROM generatetasks "
            "WHERE status = 'finish' ORDER BY id DESC LIMIT 50"
        )

    def parse_finish_more(self, task_id: int) -> list[dict]:
        return self._execute(
            "SELECT id, sourcefile, targfile, option, finishtime FROM generatetasks "
            "WHERE status = 'finish' AND id < ? ORDER BY id DESC LIMIT 20",
            (task_id,),
        )

    def current_parse_task(self) -> list[dict]:
        import parse_utilities

        active = parse_utilities.current_parse_tasks.snapshot()
        if not active:
            return []
        rows = self._execute(
            "SELECT id, sourcefile, targfile, option FROM generatetasks "
            f"WHERE id IN ({','.join('?' for _ in active)}) ORDER BY id ASC",
            tuple(task["id"] for task in active),
        )
        progress = {task["id"]: task for task in active}
        for row in rows:
            row.update(progress[row["id"]])
        return rows

    def get_config(self) -> dict | None:
        rows = self._execute(
            "SELECT storage_dir, option, mineru_dir, auto_clean_day FROM settings "
            "ORDER BY id DESC LIMIT 1"
        )
        return rows[0] if rows else None
