from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from document_export import EXPORT_FILE_TYPES, EXPORT_FORMATS
from webapi import ModelApi


class ConfigWebApi(ModelApi):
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

    def select_directory(self, path: str = "") -> str | None:
        import webview

        if self._window is None:
            raise RuntimeError("Window is not initialized")
        selected = self._window.create_file_dialog(
            webview.FileDialog.FOLDER, directory=path,
        )
        return str(Path(selected[0]).resolve()) if selected else None

    def get_current_clean_status(self) -> dict:
        import parse_utilities

        return parse_utilities.clean_status.snapshot()

    def do_clean(self, day: int) -> None:
        if type(day) is not int or day < 0:
            raise ValueError("day must be a non-negative integer")
        self._send("CleanTaskCommit", {"daysbefore": day})

    def shut_down(self) -> None:
        self._send("Close")

    def get_directory_browser_state(self) -> dict:
        return self._directory_browser_state()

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

    def get_config(self) -> dict | None:
        rows = self._execute(
            "SELECT storage_dir, option, mineru_dir, auto_clean_day FROM settings "
            "ORDER BY id DESC LIMIT 1"
        )
        return rows[0] if rows else None
