from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import translate
from document_export import EXPORT_FILE_TYPES, EXPORT_FORMATS
from model_settings import ModelInterfaces, normalize_provider_url
from parse_utilities import database


class ModelApi:
    """Model settings shared by the main window and the tray settings window."""

    def list_providers(self) -> list[dict]:
        with database() as connection:
            providers = {
                row["id"]: dict(row, models=[])
                for row in connection.execute("SELECT id, name, url FROM AIProviders ORDER BY id")
            }
            for row in connection.execute("SELECT id, name, interface, providerid FROM models ORDER BY id"):
                providers[row["providerid"]]["models"].append(dict(row))
        return list(providers.values())

    def normalize_provider_url(self, url: str) -> str:
        return normalize_provider_url(url)

    def save_provider(self, provider: dict) -> int:
        name = provider["name"].strip()
        if not name:
            raise ValueError("请输入服务商名称。")
        url = normalize_provider_url(provider["url"])
        key = provider.get("secretkey", "").strip()
        with database() as connection:
            if not provider.get("id"):
                return connection.execute(
                    "INSERT INTO AIProviders(name, url, secretkey) VALUES (?, ?, ?)", (name, url, key),
                ).lastrowid
            updated = connection.execute(
                "UPDATE AIProviders SET name=?, url=?, secretkey=coalesce(nullif(?, ''), secretkey) WHERE id=?",
                (name, url, key, provider["id"]),
            )
            if not updated.rowcount:
                raise ValueError("服务商不存在。")
            return provider["id"]

    def _saved_models(self, connection, provider_id: int):
        return connection.execute(
            "SELECT name, interface FROM models WHERE providerid=? ORDER BY id DESC", (provider_id,),
        ).fetchall()

    def _new_models(self, connection, provider_id: int, names: list[str]) -> list[dict]:
        saved = self._saved_models(connection, provider_id)
        seen = {row["name"].strip().casefold() for row in saved}
        interfaces = ModelInterfaces(saved)
        candidates = []
        for name in names:
            name = name.strip()
            if not name or name.casefold() in seen:
                continue
            seen.add(name.casefold())
            candidates.append({"name": name, "interface": interfaces.choose(name)})
        return candidates

    def discover_models(self, provider_id: int) -> list[dict] | None:
        from langchain import fetch_model_names

        with database() as connection:
            provider = connection.execute(
                "SELECT url, secretkey FROM AIProviders WHERE id=?", (provider_id,),
            ).fetchone()
        if provider is None:
            raise ValueError("服务商不存在。")
        names = fetch_model_names(provider["url"], provider["secretkey"])
        if names is None:
            return None
        with database() as connection:
            return self._new_models(connection, provider_id, names)

    def add_models(self, provider_id: int, names: list[str]) -> int:
        # The other settings window may have added some names since the preview.
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute("SELECT 1 FROM AIProviders WHERE id=?", (provider_id,)).fetchone():
                raise ValueError("服务商不存在。")
            models = self._new_models(connection, provider_id, names)
            connection.executemany(
                "INSERT INTO models(name, providerid, interface) VALUES (?, ?, ?)",
                [(model["name"], provider_id, model["interface"]) for model in models],
            )
            return len(models)

    def save_model(self, model: dict) -> int:
        name = model["name"].strip()
        interface = model.get("interface", "auto")
        if interface == "OpenAPI":
            interface = "OpenAI"
        if not name or interface not in ("auto", "OpenAI", "Anthropic", "Gemini"):
            raise ValueError("请输入模型名称并选择接口类型。")
        with database() as connection:
            if interface == "auto":
                interface = ModelInterfaces(self._saved_models(connection, model["providerid"])).choose(name)
            fields = (name, model["providerid"], interface)
            if not model.get("id"):
                return connection.execute(
                    "INSERT INTO models(name, providerid, interface) VALUES (?, ?, ?)", fields,
                ).lastrowid
            updated = connection.execute(
                "UPDATE models SET name=?, providerid=?, interface=? WHERE id=?", (*fields, model["id"]),
            )
            if not updated.rowcount:
                raise ValueError("模型不存在。")
            return model["id"]

    def _delete_models(self, connection, ids: set[int]) -> None:
        for row in connection.execute("SELECT config FROM translatetasks WHERE status != 'done'"):
            try:
                used = translate.model_ids(json.loads(row["config"]))
            except ValueError:
                continue
            if ids & used:
                raise ValueError("有未完成的翻译任务正在使用该模型。")
        connection.executemany("DELETE FROM models WHERE id=?", [(model_id,) for model_id in ids])

    def delete_provider(self, provider_id: int) -> None:
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute("SELECT id FROM models WHERE providerid=?", (provider_id,))
            self._delete_models(connection, {row["id"] for row in rows})
            connection.execute("DELETE FROM AIProviders WHERE id=?", (provider_id,))

    def delete_model(self, model_id: int) -> None:
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._delete_models(connection, {model_id})

    def test_model(self, model_id: int, effort: str = "") -> None:
        from langchain import test_model

        with database() as connection:
            model = translate.load_models(connection, {model_id})[model_id]
        test_model(model, effort)


class WebApi(ModelApi):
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
        with database() as connection:
            if many:
                return [dict(row) for args in parameters for row in connection.execute(sql, args)]
            cursor = connection.execute(sql, parameters)
            if cursor.description is not None:
                return [dict(row) for row in cursor]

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
            file_types=("支持的文档 (*.pdf;*.md;*.docx;*.epub)",),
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
        self.create_tasks(tasks, [])

    def create_tasks(self, parses: list[dict], translations: list[dict]) -> None:
        from parse_utilities import ShutdownAfterTasks, shutdown_after_tasks

        with shutdown_after_tasks.get_lock():
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                rows = []
                for task in parses:
                    translate.check_output(connection, Path(task["targetfile"]))
                    row = connection.execute(
                        "INSERT INTO generatetasks (sourcefile, targfile, option, status) "
                        "VALUES (?, ?, ?, 'waiting') RETURNING id, sourcefile, targfile, option",
                        (task["sourcefile"], task["targetfile"], task["option"]),
                    ).fetchone()
                    rows.append(dict(row))
                for task in translations:
                    translate.enqueue(connection, task, rows)
            if (rows or translations) and shutdown_after_tasks.value == ShutdownAfterTasks.WAITING:
                shutdown_after_tasks.value = ShutdownAfterTasks.ARMED
        if rows:
            self._notify_frontend("ParseTaskCreated", [{
                "ParseTaskId": row["id"],
                "ParseTaskSourceFile": row["sourcefile"],
                "ParseTaskTargFile": row["targfile"],
                "ParseTaskOption": row["option"],
            } for row in rows])
            self._send("NewParseTask")
        if translations:
            self._send("NewTranslateTask")
            self._notify_frontend("TranslateTaskUpdate", {})

    def translate_task_list(self, before: int = 0, through: int = 0) -> list[dict]:
        if before:
            rows = self._execute(
                "SELECT * FROM translatetasks WHERE status='done' AND id < ? ORDER BY id DESC LIMIT 20",
                (before,),
            )
        else:
            rows = self._execute(
                "SELECT * FROM translatetasks WHERE status != 'done' OR id >= ? OR id IN "
                "(SELECT id FROM translatetasks WHERE status='done' ORDER BY id DESC LIMIT 50) ORDER BY id DESC",
                (through or None,),
            )
        for row in rows:
            try:
                row["config"] = json.loads(row["config"])
            except ValueError:
                row["config"] = {}
        return rows

    def translate_task_delete(self, task_id: int) -> None:
        rows = self._execute(
            "DELETE FROM translatetasks WHERE id=? AND status IN ('unparsed','waiting') RETURNING id", (task_id,),
        )
        if not rows:
            raise ValueError("只能删除尚未开始的翻译任务。")
        translate.clear_checkpoint(rows[0]["id"])
        self._notify_frontend("TranslateTaskUpdate", {})

    def translate_task_retry(self, task_id: int) -> None:
        rows = self._execute(
            "UPDATE translatetasks SET error='' WHERE id=? AND status='waiting' AND error != '' RETURNING id",
            (task_id,),
        )
        if rows:
            self._send("NewTranslateTask")
            self._notify_frontend("TranslateTaskUpdate", {})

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
        with database() as connection:
            row = connection.execute(
                "UPDATE generatetasks SET sourcefile = ?, targfile = ?, option = ? "
                "WHERE id = ? AND status = 'waiting' RETURNING id, sourcefile, targfile, option",
                (task["sourcefile"], task["targfile"], task["option"], task["id"]),
            ).fetchone()
            if not row:
                return
            translate.check_output(connection, Path(row["targfile"]), parse_id=row["id"])
            linked = connection.execute(
                "UPDATE translatetasks SET sourcefile=? WHERE relatedparsetaskid=? AND status='unparsed' "
                "RETURNING targfile", (row["targfile"], row["id"]),
            ).fetchall()
            for translation in linked:
                translate.check_paths(Path(row["targfile"]), Path(translation["targfile"]))
        if linked:
            self._notify_frontend("TranslateTaskUpdate", {})
        self._notify_frontend("TaskUpdate", [{
            "ParseTaskId": row["id"],
            "ParseTaskChangeType": "modify",
            "ParseTaskSourceFile": row["sourcefile"],
            "ParseTaskTargFile": row["targfile"],
            "ParseTaskOption": row["option"],
        }])

    def parse_task_delete(self, task_id: int) -> None:
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute(
                "SELECT 1 FROM generatetasks WHERE id=? AND status='waiting'", (task_id,),
            ).fetchone():
                return
            removed = connection.execute(
                "DELETE FROM translatetasks WHERE relatedparsetaskid=? AND status='unparsed'", (task_id,),
            ).rowcount
            connection.execute("DELETE FROM generatetasks WHERE id=?", (task_id,))
        if removed:
            self._notify_frontend("TranslateTaskUpdate", {})
        self._notify_frontend("TaskUpdate", [{
            "ParseTaskId": task_id,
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
