import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from multiprocessing import Value
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

import parse_utilities
import workthread
from webapi import WebApi


class ShutdownAfterTasksTests(unittest.TestCase):
    def setUp(self):
        database = Path(self.enterContext(TemporaryDirectory())) / "data.db"
        with closing(sqlite3.connect(database)) as connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
        self.queue_out = Queue()
        self.enterContext(patch.multiple(
            parse_utilities, DATABASE_FILE=database, queueIn=Queue(), queueOut=self.queue_out,
            shutdown_after_tasks=Value("b", parse_utilities.ShutdownAfterTasks.OFF),
            current_parse_tasks=parse_utilities.CurrentParseTasks(), clean_status=parse_utilities.CleanStatus(),
        ))
        self.enterContext(patch.object(workthread, "_stopping", Event()))
        self.enterContext(patch("webapi.sys.platform", "win32"))
        self.shutdown = self.enterContext(patch.object(workthread, "_shutdown_computer"))
        self.api = WebApi()
        self.api._set_window(Mock())

    def add_translation(self, status):
        self.api._execute(
            "INSERT INTO translatetasks(sourcefile, targfile, status, starttime, finishtime) "
            "VALUES ('input.md', 'translated.md', ?, '', '')",
            (status,),
        )

    def test_idle_option_awaits_next_batch_and_waits_for_export(self):
        self.assertEqual(self.api.get_shutdown_after_tasks(), "off")
        self.api.set_shutdown_after_tasks(True)
        workthread._check_shutdown_after_tasks()
        self.assertEqual(self.api.get_shutdown_after_tasks(), "waiting")
        self.shutdown.assert_not_called()

        self.api.parse_task_new([{"sourcefile": "input.pdf", "targetfile": "output.md", "option": "standard"}])
        self.assertEqual(self.api.get_shutdown_after_tasks(), "armed")
        for status in ("waiting", "working"):
            with self.subTest(status=status):
                self.api._execute("UPDATE generatetasks SET status = ?", (status,))
                workthread._check_shutdown_after_tasks()
                self.shutdown.assert_not_called()

        self.api._execute("UPDATE generatetasks SET status = 'finish'")
        workthread._check_shutdown_after_tasks()
        workthread._check_shutdown_after_tasks()
        self.shutdown.assert_called_once_with()
        self.assertEqual(self.api.get_shutdown_after_tasks(), "off")

    def test_background_check_waits_for_translation_status_done(self):
        self.add_translation("unparsed")
        self.api.set_shutdown_after_tasks(True)
        for status in ("unparsed", "waiting", "doing"):
            with self.subTest(status=status):
                self.api._execute("UPDATE translatetasks SET status = ?", (status,))
                workthread._check_shutdown_after_tasks()
                self.shutdown.assert_not_called()

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(workthread._message_loop, Mock())
            try:
                self.api._execute("UPDATE translatetasks SET status = 'done'")
                message = json.loads(self.queue_out.get(timeout=5))
                self.assertEqual(message["OutType"], "ShutdownAfterTasksResult")
                self.shutdown.assert_called_once_with()
            finally:
                workthread._stopping.set()
                future.result(timeout=5)

    def test_unchecking_disarms_before_completion(self):
        self.add_translation("waiting")
        self.api.set_shutdown_after_tasks(True)
        self.api.set_shutdown_after_tasks(False)
        self.api._execute("UPDATE translatetasks SET status = 'done'")
        workthread._check_shutdown_after_tasks()
        self.shutdown.assert_not_called()

    def test_system_error_disarms_and_reports_failure(self):
        self.add_translation("doing")
        self.api.set_shutdown_after_tasks(True)
        self.api._execute("UPDATE translatetasks SET status = 'done'")
        self.shutdown.side_effect = OSError("shutdown command failed")
        with self.assertLogs(workthread.logger, level="ERROR"):
            workthread._check_shutdown_after_tasks()
        workthread._check_shutdown_after_tasks()
        self.shutdown.assert_called_once_with()
        self.assertEqual(self.api.get_shutdown_after_tasks(), "failed")
        self.assertEqual(json.loads(self.queue_out.get_nowait())["OutType"], "ShutdownAfterTasksResult")
