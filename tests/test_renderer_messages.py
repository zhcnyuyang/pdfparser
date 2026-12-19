import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from queue import Empty, Queue
from tempfile import TemporaryDirectory
from threading import Event, current_thread, enumerate as enumerate_threads
from types import SimpleNamespace
from unittest.mock import Mock, patch

from webview import FileDialog
from webview.event import Event as WebviewEvent

import parse_utilities
import cleanthread
from configwebapi import ConfigWebApi
import webviewpage
import workthread
from webapi import WebApi


def js_argument(script, callback="window.taskListener.onTaskUpdate"):
    prefix = f"{callback}("
    if not script.startswith(prefix) or not script.endswith(");"):
        raise AssertionError(f"Unexpected JavaScript: {script}")
    return json.loads(script[len(prefix):-2])


class LoadEvent(Event):
    def __iadd__(self, callback):
        return self


class FileActionsTests(unittest.TestCase):
    def test_windows_opens_target_with_default_application(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        target = directory / "output file.epub"
        target.write_bytes(b"epub")
        with patch("webapi.sys.platform", "win32"), patch("webapi.os.startfile", create=True) as startfile:
            WebApi().open_target_file(str(target))
        startfile.assert_called_once_with(str(target.resolve()))

    def test_missing_target_does_not_launch_application(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        with patch("webapi.os.startfile", create=True) as startfile:
            with self.assertRaises(ValueError):
                WebApi().open_target_file(str(directory / "missing.md"))
        startfile.assert_not_called()

    def test_native_directory_selection_and_cancel(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        window = Mock()
        api = WebApi()
        api._set_window(window)
        window.create_file_dialog.return_value = (str(directory),)
        self.assertEqual(api.select_directory(str(directory)), str(directory.resolve()))
        window.create_file_dialog.assert_called_once_with(FileDialog.FOLDER, directory=str(directory))
        window.create_file_dialog.return_value = None
        self.assertIsNone(api.select_directory(str(directory)))

    def test_save_dialog_offers_and_accepts_tex(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        target = directory / "report.TEX"
        for api_class in (WebApi, ConfigWebApi):
            with self.subTest(api_class=api_class):
                api = api_class()
                window = Mock()
                api._set_window(window)
                window.create_file_dialog.return_value = (str(target),)
                self.assertEqual(api.select_target_file(str(target)), str(target.resolve()))
                args, kwargs = window.create_file_dialog.call_args
                self.assertEqual(args, (FileDialog.SAVE,))
                self.assertIn("LaTeX (*.tex)", kwargs["file_types"])


class DatabaseMessagesTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        database = Path(directory) / "data.db"
        with closing(sqlite3.connect(database)) as connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
        self.queue_in = Queue()
        self.queue_out = Queue()
        self.enterContext(patch.multiple(
            parse_utilities, DATABASE_FILE=database, queueIn=self.queue_in, queueOut=self.queue_out,
            current_parse_tasks=parse_utilities.CurrentParseTasks(),
        ))
        cleanthread.reset()
        self.api = WebApi()
        self.window = Mock()
        self.api._set_window(self.window)
        self.api.parse_task_new([{
            "sourcefile": "C:/source.pdf", "targetfile": "D:/output.epub", "option": "standard",
        }])
        self.task_id = self.api.parse_task_list()[0]["id"]
        self.queue_in.get_nowait()
        self.window.evaluate_js.reset_mock()

    def notification(self, callback="window.taskListener.onTaskUpdate"):
        self.window.evaluate_js.assert_called_once()
        return json.loads(js_argument(self.window.evaluate_js.call_args.args[0], callback))

    def test_create_and_modify_tasks_with_the_same_target(self):
        shared_target = "D:/output.epub"
        self.api.parse_task_new([
            {"sourcefile": "C:/second.pdf", "targetfile": shared_target, "option": "standard"},
            {"sourcefile": "C:/third.pdf", "targetfile": shared_target, "option": "advanced"},
            {"sourcefile": "C:/fourth.pdf", "targetfile": "D:/other.epub", "option": "standard"},
        ])
        tasks = self.api.parse_task_list()
        self.assertEqual([task["targfile"] for task in tasks], [shared_target] * 3 + ["D:/other.epub"])

        self.api.parse_task_modify({**tasks[-1], "targfile": shared_target})
        self.assertEqual([task["targfile"] for task in self.api.parse_task_list()], [shared_target] * 4)

    def test_modify_notifies_with_committed_task(self):
        task = {"id": self.task_id, "sourcefile": "C:/new.pdf",
                "targfile": "D:/new.md", "option": "advanced"}
        self.window.evaluate_js.side_effect = lambda script: self.assertEqual(
            self.api.parse_task_list(), [task],
        )
        self.api.parse_task_modify(task)
        self.assertEqual(self.notification(), {
            "OutType": "TaskUpdate",
            "Content": [{"ParseTaskId": self.task_id, "ParseTaskChangeType": "modify",
                         "ParseTaskSourceFile": task["sourcefile"],
                         "ParseTaskTargFile": task["targfile"], "ParseTaskOption": "advanced"}],
        })

    def test_delete_notifies_after_commit(self):
        self.window.evaluate_js.side_effect = lambda script: self.assertEqual(self.api.parse_task_list(), [])
        self.api.parse_task_delete(self.task_id)
        self.assertEqual(self.notification(), {
            "OutType": "TaskUpdate",
            "Content": [{"ParseTaskId": self.task_id, "ParseTaskChangeType": "delete"}],
        })

    def test_no_notification_for_missing_or_non_waiting_tasks(self):
        for status in ("working", "finish"):
            with self.subTest(status=status):
                self.api._execute("UPDATE generatetasks SET status=? WHERE id=?", (status, self.task_id))
                for task_id in (self.task_id, self.task_id + 1):
                    self.api.parse_task_modify({"id": task_id, "sourcefile": "C:/new.pdf",
                                                "targfile": "D:/new.md", "option": "advanced"})
                    self.api.parse_task_delete(task_id)
                self.window.evaluate_js.assert_not_called()
                rows = self.api._execute("SELECT sourcefile, status FROM generatetasks WHERE id=?", (self.task_id,))
                self.assertEqual(rows, [{"sourcefile": "C:/source.pdf", "status": status}])

    def test_failed_write_does_not_notify(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.api.parse_task_modify({"id": self.task_id, "sourcefile": "C:/new.pdf",
                                        "targfile": "D:/new.md", "option": "invalid"})
        self.window.evaluate_js.assert_not_called()
        self.assertEqual(self.api.parse_task_list()[0]["option"], "standard")

    def test_config_notifies_frontend_and_main_process(self):
        config = {"storage_dir": "F:/temp", "option": "advanced",
                  "mineru_dir": "F:/mineru", "auto_clean_day": 15}
        self.window.evaluate_js.side_effect = lambda script: self.assertEqual(self.api.get_config(), config)
        self.api.config_system(config)
        self.assertEqual(json.loads(self.queue_in.get_nowait()), {"InType": "ApplyConfig"})
        self.assertEqual(self.notification("window.configListener.onConfigUpdate"), {
            "OutType": "ConfigUpdate", "Content": config,
        })

    def test_task_loop_emits_start_details_before_progress_and_finish(self):
        self.enterContext(patch.object(workthread, "_stopping", Event()))
        self.enterContext(patch.object(workthread, "taskleft", False))

        def finish_task(*args):
            workthread._progress(1.0)
            workthread.request_stop()

        self.enterContext(patch.object(workthread, "_run_task_process", side_effect=finish_task))
        workthread._task_loop()
        messages = [json.loads(self.queue_out.get_nowait()) for _ in range(4)]
        self.assertEqual(messages[0], {
            "OutType": "ParseTaskStart",
            "Content": {"ParseTaskId": self.task_id, "ParseTaskSourceFile": "C:/source.pdf",
                        "ParseTaskTargFile": "D:/output.epub", "ParseTaskOption": "standard"},
        })
        self.assertEqual(messages[1:], [
            {"OutType": "ParseTaskProgress", "Content": {"ParseTaskId": self.task_id, "Progress": 0.05}},
            {"OutType": "ParseTaskProgress", "Content": {"ParseTaskId": self.task_id, "Progress": 1.0}},
            {"OutType": "ParseTaskFinish", "Content": {"ParseTaskId": self.task_id}},
        ])
        self.assertTrue(self.queue_out.empty())
        self.assertEqual(self.api.parse_finish_list()[0]["id"], self.task_id)

    def test_failed_task_returns_to_waiting_and_notifies_frontend(self):
        self.enterContext(patch.object(workthread, "_stopping", Event()))
        self.enterContext(patch.object(workthread, "taskleft", False))

        def fail_task(*args):
            workthread.request_stop()
            raise RuntimeError("Worker could not start")

        self.enterContext(patch.object(workthread, "_run_task_process", side_effect=fail_task))
        with self.assertLogs(workthread.logger, level="ERROR"):
            workthread._task_loop()
        messages = [json.loads(self.queue_out.get_nowait()) for _ in range(3)]
        self.assertEqual([message["OutType"] for message in messages],
                         ["ParseTaskStart", "ParseTaskProgress", "ParseTaskFailed"])
        self.assertEqual(messages[-1]["Content"],
                         {"ParseTaskId": self.task_id, "Error": "Worker could not start"})
        self.assertEqual(self.api.parse_task_list()[0]["id"], self.task_id)
        self.assertEqual(self.api.current_parse_task(), [])

    def test_current_tasks_returns_all_active_progress(self):
        second_id = self.api._execute(
            "INSERT INTO generatetasks(sourcefile, targfile, status) "
            "VALUES (?, ?, 'working') RETURNING id",
            ("C:/other.pdf", "D:/other.md"),
        )[0]["id"]
        self.api._execute("UPDATE generatetasks SET status='working' WHERE id=?", (self.task_id,))
        tasks = parse_utilities.current_parse_tasks
        tasks.add(self.task_id, current_thread())
        tasks.add(second_id, current_thread())
        tasks.update_progress(self.task_id, 0.25)
        tasks.update_progress(second_id, 0.75)
        self.assertEqual(
            [(task["id"], task["curprogress"]) for task in self.api.current_parse_task()],
            [(self.task_id, 0.25), (second_id, 0.75)],
        )
        tasks.remove(self.task_id)
        self.assertEqual([task["id"] for task in self.api.current_parse_task()], [second_id])


class QueueForwardingTests(unittest.TestCase):
    def test_waits_for_load_and_preserves_strings_in_order(self):
        api = WebApi()
        received = Queue()
        api._set_window(Mock(evaluate_js=lambda script: received.put(js_argument(script))))
        loaded, closed = Event(), Event()
        queue_out = Queue()
        messages = [
            ' { "OutType": "ParseTaskStart", "Content": {} }\n',
            json.dumps({"OutType": "ParseTaskProgress", "Content": {"Progress": 0.7}}),
            json.dumps({"OutType": "ParseTaskFinish", "Content": {"ParseTaskId": 3}}),
            "unparsed 'quotes' \"double quotes\" \\ paths\n\r\t\u4e2d\u6587\u2028\u2029\");alert(1);//",
        ]
        for message in messages:
            queue_out.put(message)
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(webviewpage._queue_out_loop, api, queue_out, loaded, closed)
            try:
                with self.assertRaises(Empty):
                    received.get(timeout=0.05)
                self.assertEqual(queue_out.qsize(), len(messages))
                loaded.set()
                self.assertEqual([received.get(timeout=2) for _ in messages], messages)
            finally:
                closed.set()
                future.result(timeout=2)

    def test_closes_while_waiting_for_page_or_message(self):
        for page_loaded in (False, True):
            with self.subTest(page_loaded=page_loaded):
                api, queue_out = Mock(), Queue()
                loaded, closed = Event(), Event()
                if page_loaded:
                    loaded.set()
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(webviewpage._queue_out_loop, api, queue_out, loaded, closed)
                    closed.set()
                    future.result(timeout=2)
                api._send_to_frontend.assert_not_called()

    def test_exits_when_queue_is_closed(self):
        loaded = Event()
        loaded.set()
        for error in (EOFError, OSError, ValueError):
            with self.subTest(error=error):
                api = Mock()
                webviewpage._queue_out_loop(api, Mock(get=Mock(side_effect=error)), loaded, Event())
                api._send_to_frontend.assert_not_called()

    def test_frontend_error_does_not_stop_following_messages(self):
        loaded = Event()
        loaded.set()
        api = Mock()
        api._send_to_frontend.side_effect = [RuntimeError("JavaScript failed"), None]
        queue_out = Mock(get=Mock(side_effect=["first", "second", EOFError]))
        with self.assertLogs(webviewpage.logger, level="ERROR"):
            webviewpage._queue_out_loop(api, queue_out, loaded, Event())
        self.assertEqual([call.args[0] for call in api._send_to_frontend.call_args_list], ["first", "second"])

    def test_generate_window_starts_listener_and_joins_on_exit(self):
        received = Queue()
        window = SimpleNamespace(
            events=SimpleNamespace(loaded=LoadEvent(), closed=WebviewEvent(None)),
            evaluate_js=lambda script: received.put(js_argument(script)),
        )
        queue_out = Queue()
        queue_out.put("queued before page load")

        def start(callback, **kwargs):
            self.assertIsNone(callback)
            window.events.loaded.set()
            self.assertEqual(received.get(timeout=2), "queued before page load")
            window.events.closed.set()

        with patch.object(webviewpage, "create_window", return_value=window), \
                patch.object(webviewpage, "start", side_effect=start), \
                patch.object(webviewpage, "load_icon"), \
                patch.object(parse_utilities, "queueOut", queue_out):
            webviewpage.generate_window()
        self.assertFalse(any(thread.name.startswith("queue-out") for thread in enumerate_threads()))

    def test_start_failure_still_stops_listener(self):
        window = SimpleNamespace(events=SimpleNamespace(loaded=LoadEvent(), closed=WebviewEvent(None)))
        with patch.object(webviewpage, "create_window", return_value=window), \
                patch.object(webviewpage, "start", side_effect=RuntimeError("startup failed")), \
                patch.object(webviewpage, "load_icon"), \
                patch.object(parse_utilities, "queueOut", Queue()):
            with self.assertRaisesRegex(RuntimeError, "startup failed"):
                webviewpage.generate_window()
        self.assertFalse(any(thread.name.startswith("queue-out") for thread in enumerate_threads()))


if __name__ == "__main__":
    unittest.main()
