import json
import multiprocessing
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

import cleanthread
import parse_utilities
import webviewpage
import workthread
from webapi import WebApi


def read_shared_status(status, output):
    output.put(status.snapshot())


class CleanTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        database = self.directory / "data.db"
        with closing(sqlite3.connect(database)) as connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
        self.output = Queue()
        self.input = Queue()
        self.enterContext(patch.multiple(
            parse_utilities, DATABASE_FILE=database, queueIn=self.input, queueOut=self.output,
            clean_status=parse_utilities.CleanStatus(),
            clean_current_task=parse_utilities.CleanCurrentTask(),
        ))
        self.enterContext(patch.object(cleanthread, "_stopping", Event()))
        cleanthread.reset()
        self.api = WebApi()

    def add_task(self, task_id=1, finish=1, age=10, status=None):
        target = self.directory / f"{task_id}.json"
        image = self.directory / f"{task_id}.png"
        target.write_text("{}")
        image.write_bytes(b"image")
        source = f"{task_id}.pdf"
        self.api._execute(
            "INSERT INTO parsetasks(id, sourcefile, targfile, finish, last_use_time) VALUES (?, ?, ?, ?, ?)",
            (task_id, source, str(target), finish, (datetime.now() - timedelta(days=age)).isoformat()),
        )
        self.api._execute("INSERT INTO images(path, time, task) VALUES (?, ?, ?)", (str(image), "now", task_id))
        if status:
            self.api._execute("INSERT INTO generatetasks(sourcefile, targfile, status) VALUES (?, ?, ?)",
                              (source, f"{task_id}.md", status))
        return target, image

    def messages(self):
        result = []
        while not self.output.empty():
            result.append(json.loads(self.output.get_nowait()))
        return result

    def test_deletes_files_and_rows_and_tolerates_missing_files(self):
        target, image = self.add_task()
        image.unlink()
        self.assertTrue(cleanthread.clean_a_task(1))
        self.assertFalse(target.exists())
        self.assertEqual(self.api._execute("SELECT * FROM images"), [])
        self.assertEqual(self.api._execute("SELECT * FROM parsetasks"), [])
        self.assertTrue(cleanthread.clean_a_task(1))

    def test_unfinished_and_referenced_tasks_are_preserved(self):
        for task_id, finish, status in [(1, 0, None), (2, 1, "waiting"), (3, 1, "working")]:
            target, image = self.add_task(task_id, finish=finish, status=status)
            self.assertFalse(cleanthread.clean_a_task(task_id))
            self.assertTrue(target.exists())
            self.assertTrue(image.exists())

    def test_cutoff_and_progress_include_skipped_tasks(self):
        self.add_task(1)
        self.add_task(2, finish=0)
        self.add_task(3, age=1)
        cleanthread.clean_tasks_before(5)
        self.assertEqual(self.api._execute("SELECT id FROM parsetasks ORDER BY id"), [{"id": 2}, {"id": 3}])
        self.assertEqual([message["Content"]["Progress"] for message in self.messages()], [0.0, 0.5, 1.0])
        cleanthread.clean_tasks_before(0)
        self.assertEqual(self.api._execute("SELECT id FROM parsetasks"), [{"id": 2}])

    def test_empty_cleanup_completes(self):
        cleanthread.clean_tasks_before(0)
        self.assertEqual(self.messages()[-1]["Content"]["Progress"], 1.0)

    def test_regular_cleanup_uses_nonnegative_setting(self):
        self.api._execute("INSERT INTO settings (confirmed_time) VALUES (?)", ("2026-01-01T00:00:00",))
        with patch.object(cleanthread, "commit_clean_task") as commit:
            for clean_day, expected in [(7, {"daysbefore": 7}), (0, {"daysbefore": 0}), (-1, None), (None, None)]:
                with self.subTest(clean_day=clean_day):
                    self.api._execute("UPDATE settings SET auto_clean_day = ?", (clean_day,))
                    commit.reset_mock()
                    cleanthread.regular_clean()
                    if expected is None:
                        commit.assert_not_called()
                    else:
                        commit.assert_called_once_with(expected)

    def test_failed_file_deletion_preserves_records(self):
        self.add_task()
        with patch.object(Path, "unlink", side_effect=PermissionError("locked")), self.assertLogs(cleanthread.logger):
            self.assertFalse(cleanthread.clean_a_task(1))
        self.assertEqual(len(self.api._execute("SELECT * FROM parsetasks")), 1)
        self.assertEqual(len(self.api._execute("SELECT * FROM images")), 1)

    def test_api_commit_pushback_and_worker_lifecycle(self):
        self.add_task()
        self.api.do_clean(0)
        workthread.handle_message(self.input.get_nowait(), Mock())
        cleanthread.commit_clean_task({"daysbefore": 5})
        self.assertEqual(self.messages(), [{"OutType": "CleanTaskPushback"}])
        self.assertEqual(self.api.get_current_clean_status(), {"cleaning": True, "progress": 0.0})
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(cleanthread.clean_loop)
            try:
                messages = [json.loads(self.output.get(timeout=3)) for _ in range(4)]
                self.assertEqual([item["OutType"] for item in messages],
                                 ["CleanTaskStart", "CleanTaskProgress", "CleanTaskProgress", "CleanTaskFinish"])
                self.assertEqual(self.api.get_current_clean_status(), {"cleaning": False, "progress": 1.0})
            finally:
                cleanthread.request_stop()
                future.result(timeout=3)

    def test_waiting_parser_is_released_on_shutdown(self):
        cleanthread.commit_clean_task({"daysbefore": 0})
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(cleanthread.wait_until_idle)
            try:
                self.assertFalse(future.done())
            finally:
                cleanthread.request_stop()
            self.assertFalse(future.result(timeout=3))

    def test_sentinel_skips_cleanup_and_releases_waiters(self):
        cleanthread.commit_clean_task({"daysbefore": -1})
        with patch.object(cleanthread, "clean_tasks_before") as cleanup:
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(cleanthread.clean_loop)
                try:
                    with cleanthread._condition:
                        self.assertTrue(cleanthread._condition.wait_for(
                            lambda: not parse_utilities.clean_status.cleaning, timeout=3,
                        ))
                    cleanup.assert_not_called()
                    self.assertEqual(self.messages(), [])
                finally:
                    cleanthread.request_stop()
                    future.result(timeout=3)

    def test_cleanup_exception_restores_idle_state(self):
        cleanthread.commit_clean_task({"daysbefore": 0})
        with patch.object(cleanthread, "clean_tasks_before", side_effect=RuntimeError("failure")), \
                self.assertLogs(cleanthread.logger):
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(cleanthread.clean_loop)
                try:
                    self.assertEqual(json.loads(self.output.get(timeout=3))["OutType"], "CleanTaskStart")
                    self.assertEqual(json.loads(self.output.get(timeout=3))["OutType"], "CleanTaskFinish")
                    self.assertFalse(self.api.get_current_clean_status()["cleaning"])
                    self.assertEqual(parse_utilities.clean_current_task.days_before, -1)
                finally:
                    cleanthread.request_stop()
                    future.result(timeout=3)

    def test_clean_messages_use_config_listener(self):
        messages = [json.dumps({"OutType": kind}) for kind in
                    ("CleanTaskStart", "CleanTaskProgress", "CleanTaskFinish", "CleanTaskPushback")]
        queue_out = Mock(get=Mock(side_effect=messages + [EOFError]))
        loaded = Event()
        loaded.set()
        api = Mock()
        webviewpage._queue_out_loop(api, queue_out, loaded, Event())
        self.assertEqual([call.args[0] for call in api._send_to_frontend.call_args_list], messages)
        for call in api._send_to_frontend.call_args_list:
            self.assertEqual(call.kwargs, {"callback": "window.configListener.onConfigUpdate"})

    def test_status_is_shared_with_spawned_renderer(self):
        context = multiprocessing.get_context("spawn")
        output = context.Queue()
        parse_utilities.clean_status.cleaning = True
        parse_utilities.clean_status.progress = 0.75
        process = context.Process(target=read_shared_status, args=(parse_utilities.clean_status, output))
        try:
            process.start()
            self.assertEqual(output.get(timeout=10), {"cleaning": True, "progress": 0.75})
            process.join(timeout=10)
            self.assertEqual(process.exitcode, 0)
        finally:
            if process.is_alive():
                process.terminate()
                process.join()
            process.close()
            output.close()
            output.join_thread()
