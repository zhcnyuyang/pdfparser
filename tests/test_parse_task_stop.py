import json
import multiprocessing
import os
import sqlite3
import time
import unittest
from contextlib import closing
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event, current_thread
from unittest.mock import patch

import parse_utilities
import workthread
from webapi import WebApi


def read_shared_tasks(tasks, output):
    output.put(tasks.snapshot())


def blocking_parse_task(sourcefile, targetfile, option):
    target = Path(targetfile)
    target.with_suffix(".pid").write_text(str(os.getpid()))
    if sourcefile == "first.pdf":
        cache_path, _ = workthread._prepare_parse_task(sourcefile, option)
        cache = Path(cache_path)
        cache.write_text("partial")
        cache.with_name(cache.name + ".tmp").write_text("partial")
        with workthread._database() as connection:
            cache_id = connection.execute("SELECT id FROM parsetasks WHERE sourcefile=?",
                                          (sourcefile,)).fetchone()["id"]
            resources = cache.parent / f"{cache.stem}_resources" / str(cache_id)
            resources.mkdir(parents=True)
            image = resources / "partial.png"
            image.write_bytes(b"partial")
            (resources / "unrecorded.png.tmp").write_bytes(b"partial")
            connection.execute("INSERT INTO images(path, time, task) VALUES (?, ?, ?)",
                               (str(image), "now", cache_id))
        workthread._progress(0.25)
        time.sleep(60)
    target.write_text("done")
    workthread._progress(1.0)


def failing_parse_task(sourcefile, targetfile, option):
    if sourcefile == "crash.pdf":
        os._exit(7)
    raise ValueError("test parse failure")


class ParseTaskStopTests(unittest.TestCase):
    def test_parse_process_reports_errors_and_unexpected_exit(self):
        with patch.object(workthread, "_stopping", Event()):
            for sourcefile, expected in [("error.pdf", "test parse failure"),
                                         ("crash.pdf", "Parse process exited")]:
                with self.subTest(sourcefile=sourcefile):
                    process = workthread._TaskProcess(task_function=failing_parse_task)
                    try:
                        with self.assertRaisesRegex(RuntimeError, expected):
                            process.run(1, sourcefile, "output.md", "standard")
                    finally:
                        process.close()

    def test_progress_snapshot_is_shared_with_renderer(self):
        tasks = parse_utilities.CurrentParseTasks()
        tasks.add(12, current_thread())
        tasks.update_progress(12, 0.5)
        context = multiprocessing.get_context("spawn")
        output = context.Queue()
        process = context.Process(target=read_shared_tasks, args=(tasks, output))
        try:
            process.start()
            self.assertEqual(output.get(timeout=10), [{"id": 12, "curprogress": 0.5}])
            process.join(timeout=10)
            self.assertEqual(process.exitcode, 0)
        finally:
            if process.is_alive():
                process.terminate()
                process.join()
            process.close()
            output.close()
            output.join_thread()

    def test_stop_cleans_partial_parse_and_restarts_worker(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "data.db"
            with closing(sqlite3.connect(database)) as connection:
                connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
            queue_in, queue_out = Queue(), Queue()
            cache = root / "first_pdf.json"
            resources = root / "first_pdf_resources" / "1"
            api = WebApi()
            process_class = workthread._TaskProcess
            processes = []
            process_threads = []

            def create_process():
                process = process_class(task_function=blocking_parse_task)
                processes.append(process)
                process_threads.append(current_thread())
                return process

            with patch.multiple(parse_utilities, DATABASE_FILE=database, queueIn=queue_in,
                                queueOut=queue_out, STORAGE_DIR=root,
                                current_parse_tasks=parse_utilities.CurrentParseTasks()), \
                    patch.object(workthread, "_TaskProcess", side_effect=create_process):
                api._execute(
                    "INSERT INTO generatetasks(sourcefile, targfile, option, status) "
                    "VALUES ('first.pdf', ?, 'standard', 'waiting'), "
                    "('second.pdf', ?, 'standard', 'waiting'), "
                    "('third.pdf', ?, 'standard', 'waiting')",
                    tuple(str(root / f"{name}.md") for name in ("first", "second", "third")),
                )
                workers = workthread.WorkThreads(lambda: None)
                workers.start()
                try:
                    while True:
                        message = json.loads(queue_out.get(timeout=10))
                        if message["OutType"] == "ParseTaskProgress" and message["Content"]["Progress"] == 0.25:
                            break
                    self.assertEqual(api.current_parse_task()[0]["curprogress"], 0.25)
                    first_thread = parse_utilities.current_parse_tasks.get(1).thread
                    stop_started = time.monotonic()
                    api.parse_task_stop(1)
                    messages = []
                    deadline = time.monotonic() + 10
                    while True:
                        message = json.loads(queue_out.get(timeout=max(0.01, deadline - time.monotonic())))
                        messages.append(message)
                        if message["OutType"] == "ParseTaskStopped":
                            self.assertLess(time.monotonic() - stop_started, 5)
                        if message["OutType"] == "ParseTaskFinish" and message["Content"]["ParseTaskId"] == 3:
                            break
                    self.assertIn("ParseTaskStopped", [message["OutType"] for message in messages])
                    self.assertIs(first_thread, process_threads[0])
                    self.assertIsNot(first_thread, process_threads[1])
                    self.assertEqual(len(processes), 2)
                    self.assertNotEqual((root / "first.pid").read_text(), (root / "second.pid").read_text())
                    self.assertEqual((root / "second.pid").read_text(), (root / "third.pid").read_text())
                    self.assertFalse((root / "first.md").exists())
                    self.assertFalse(cache.exists())
                    self.assertFalse(cache.with_name(cache.name + ".tmp").exists())
                    self.assertFalse(resources.exists())
                    self.assertEqual(api._execute("SELECT id FROM parsetasks"), [])
                    self.assertEqual(api._execute("SELECT * FROM images"), [])
                    self.assertEqual(api._execute("SELECT id FROM generatetasks ORDER BY id"), [{"id": 2}, {"id": 3}])
                finally:
                    workers.stop()


if __name__ == "__main__":
    unittest.main()
