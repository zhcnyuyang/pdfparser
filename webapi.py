from __future__ import annotations

import json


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

    def parse_task_new(self, tasks: list[dict]) -> None:
        parameters = [
            (task["sourcefile"], task["targfile"], task["option"])
            for task in tasks
        ]
        rows = self._execute(
            "INSERT INTO generatetasks (sourcefile, targfile, option, status) "
            "VALUES (?, ?, ?, 'waiting') RETURNING id, sourcefile, targfile, option",
            parameters,
            many=True,
        )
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
            "SELECT id, targfile, option, finishtime FROM generatetasks "
            "WHERE status = 'finish' ORDER BY id DESC LIMIT 50"
        )

    def parse_finish_more(self, task_id: int) -> list[dict]:
        return self._execute(
            "SELECT id, targfile, option, finishtime FROM generatetasks "
            "WHERE status = 'finish' AND id < ? ORDER BY id DESC LIMIT 20",
            (task_id,),
        )

    def current_parse_task(self) -> dict | None:
        import parse_utilities

        rows = self._execute(
            "SELECT id, sourcefile, targfile, option FROM generatetasks "
            "WHERE status = 'working' ORDER BY id ASC LIMIT 1"
        )
        if not rows:
            return None
        task = rows[0]
        task["curprogress"] = parse_utilities.CurrentProgress
        return task

    def get_config(self) -> dict | None:
        rows = self._execute(
            "SELECT storage_dir, option, mineru_dir, auto_clean_day FROM settings "
            "ORDER BY id DESC LIMIT 1"
        )
        return rows[0] if rows else None
