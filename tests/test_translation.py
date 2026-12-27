import json
import sqlite3
import unittest
from contextlib import closing
from multiprocessing import Value
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Barrier, Event, current_thread
from time import monotonic
from unittest.mock import Mock, patch

from mineru.render import RenderFormat, render

import langchain
import parse_utilities
import workthread
from configwebapi import ConfigWebApi
from parsers import parser_for
from tests.test_document_export import sample_result
from webapi import WebApi


class TranslationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.out = Queue()
        self.api = WebApi()
        self.api._set_window(Mock())
        database = self.root / "data.db"
        with closing(sqlite3.connect(database)) as connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
        self.enterContext(patch.multiple(
            parse_utilities, DATABASE_FILE=database, queueIn=Queue(), queueOut=self.out,
            current_parse_tasks=parse_utilities.CurrentParseTasks(), clean_status=parse_utilities.CleanStatus(),
            shutdown_after_tasks=Value("b", parse_utilities.ShutdownAfterTasks.OFF),
        ))
        settings = ConfigWebApi()
        self.provider = settings.save_provider({"name": "test", "url": "https://example.test", "secretkey": "key"})
        self.model = settings.save_model({"providerid": self.provider, "name": "test", "interface": "OpenAI"})
        self.config = {"mode": "standard", "model": {"modelid": self.model, "effort": "low"}}

    def task(self, name, **kwargs):
        return dict(sourcefile=str(self.root / (name + ".md")), targetfile=str(self.root / (name + "-out.md")),
                    option="BOTH", config=self.config, targlanguage="简体中文", **kwargs)

    def workers(self):
        workers = workthread.WorkThreads(lambda: None)
        workers.start()
        self.addCleanup(workers.stop)

    def wait_for(self, event):
        deadline = monotonic() + 15
        while True:
            message = json.loads(self.out.get(timeout=max(0.01, deadline - monotonic())))
            if message["OutType"] == event:
                return message["Content"]

    def test_atomic_batch_and_link_changes(self):
        parse = {"sourcefile": "input.pdf", "targetfile": str(self.root / "book.md"), "option": "standard"}
        with self.assertRaises(ValueError):
            self.api.create_tasks([parse], [self.task("book", parseIndex=1)])
        self.assertEqual(self.api.parse_task_list(), [])
        self.assertTrue(parse_utilities.queueIn.empty())
        self.api.create_tasks([parse], [self.task("book", parseIndex=0)])
        row = self.api.parse_task_list()[0]
        self.api.parse_task_modify({**row, "targfile": str(self.root / "changed.md")})
        linked = self.api.translate_task_list()[0]
        self.assertEqual(linked["sourcefile"], str(self.root / "changed.md"))
        self.assertEqual(linked["relatedparsetaskid"], row["id"])
        self.assertEqual(linked["status"], "unparsed")
        with self.assertRaises(ValueError):
            self.api.delete_provider(self.provider)
        self.api.parse_task_delete(row["id"])
        self.assertEqual(self.api.translate_task_list(), [])
        self.api.delete_provider(self.provider)
        self.assertEqual(self.api.list_providers(), [])

    def test_late_completion_appears_in_loaded_history(self):
        with parse_utilities.database() as connection:
            connection.executemany(
                "INSERT INTO translatetasks (sourcefile, targfile, status) VALUES ('book.md', 'out.md', ?)",
                [("done",), ("doing",)] + [("done",)] * 52,
            )
        first = self.api.translate_task_list()
        self.assertEqual(len(first), 51)
        self.assertEqual(first[-1]["status"], "doing")
        older = self.api.translate_task_list(5)
        self.assertEqual([row["id"] for row in older], [4, 3, 1])
        with parse_utilities.database() as connection:
            connection.execute("UPDATE translatetasks SET status='done' WHERE id=2")
        refreshed = self.api.translate_task_list(0, older[-1]["id"])
        self.assertEqual([row["id"] for row in refreshed], list(range(54, 0, -1)))

    def test_translation_waits_for_export_and_uses_exact_result(self):
        export = Event()

        def render(sourcefile, targetfile, option):
            if not export.wait(8):
                raise RuntimeError("Export timed out")
            Path(targetfile).write_text("Document", encoding="utf-8")

        self.enterContext(patch.object(workthread, "_run_task_process", side_effect=render))
        self.enterContext(patch.object(langchain._ChatModel, "ask", return_value="<TRANSLATION>文档</TRANSLATION>"))
        self.workers()
        self.addCleanup(export.set)
        parse = {"sourcefile": "input.pdf", "targetfile": str(self.root / "book.md"), "option": "standard"}
        (self.root / "other.md").write_text("Document", encoding="utf-8")
        self.api.create_tasks([parse], [self.task("book", parseIndex=0), self.task("other")])
        direct = self.wait_for("TranslateTaskFinish")
        rows = self.api.translate_task_list()
        self.assertEqual([(row["id"], row["status"]) for row in rows], [(2, "done"), (1, "unparsed")])
        self.assertEqual(direct["id"], 2)
        export.set()
        self.assertEqual(self.wait_for("TranslateTaskFinish")["id"], 1)
        result = (self.root / "book-out.md").read_text(encoding="utf-8")
        self.assertLess(result.index("Document"), result.index("文档"))
        self.assertFalse(list((self.root / "translations").glob("*.sqlite3")))

    def test_four_documents_run_concurrently_and_errors_can_be_retried(self):
        rendezvous = Barrier(4, timeout=8)
        workers = set()

        def answer(system, passage):
            workers.add(current_thread().ident)
            rendezvous.wait()
            if "fail" in passage:
                raise RuntimeError("model unavailable")
            return "<TRANSLATION>文档</TRANSLATION>"

        ask = self.enterContext(patch.object(langchain._ChatModel, "ask", side_effect=answer))
        self.workers()
        batch = []
        for i in range(4):
            task = self.task(str(i))
            Path(task["sourcefile"]).write_text("fail" if not i else "Document", encoding="utf-8")
            batch.append(task)
        self.api.create_tasks([], batch)
        for _ in range(3):
            self.wait_for("TranslateTaskFinish")
        deadline = monotonic() + 8
        while not self.api.translate_task_list()[-1]["error"]:
            self.out.get(timeout=max(0.01, deadline - monotonic()))
        self.assertEqual(len(workers), 4)
        self.assertEqual(self.api.translate_task_list()[-1]["status"], "waiting")
        self.assertFalse((self.root / "0-out.md").exists())
        ask.side_effect = None
        ask.return_value = "<TRANSLATION>已恢复</TRANSLATION>"
        self.api.translate_task_retry(1)
        self.assertEqual(self.wait_for("TranslateTaskFinish")["id"], 1)
        self.assertTrue(all(row["status"] == "done" for row in self.api.translate_task_list()))


class TranslationWorkflowTests(unittest.TestCase):
    def test_reinsert_in_all_three_export_formats(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        formats = {".md": RenderFormat.MARKDOWN, ".docx": RenderFormat.DOCX, ".epub": RenderFormat.EPUB}
        for suffix, fmt in formats.items():
            with self.subTest(suffix=suffix):
                source = root / ("book" + suffix)
                payload = render(sample_result().middle_json, fmt)
                source.write_bytes(payload.encode() if isinstance(payload, str) else payload)
                parser = parser_for(source)
                units = parser.extract()
                self.assertEqual(units, ["导出示例", "可编辑的正文", "Item", "Count", "Example"])
                translations = [f"Translated{i}" for i in range(len(units))]
                target = root / ("out" + suffix)
                parser.write(target, translations, False)
                self.assertEqual(parser_for(target).extract(), translations)
                parser.write(target, translations, True)
                pairs = [text for pair in zip(units, translations) for text in pair]
                self.assertEqual(parser_for(target).extract(), pairs)
                self.assertEqual(parser_for(source).extract(), units)

    def test_standard_retries_preserve_ids_and_omit_empty_key(self):
        model = {"url": "http://localhost", "secretkey": "", "name": "local", "interface": "OpenAPI"}
        config = {"mode": "standard", "model": {"modelid": 1, "effort": "low"}}

        def reply(text):
            response = Mock(status_code=200)
            response.json.return_value = {"choices": [{"message": {"content": f"<TRANSLATION>{text}</TRANSLATION>"}}]}
            return response

        responses = [Mock(status_code=503), Mock(status_code=429, headers={"Retry-After": "3"}),
                     reply("[id1]世界"), reply("[id0]你好\n[id1]世界")]
        with patch.object(langchain.requests, "post", side_effect=responses) as post, patch.object(langchain.time, "sleep") as sleep:
            result = langchain.translate_segments(["Hello", "World"], "简体中文", config, {1: model}, Mock())
        self.assertEqual(result, ["你好", "世界"])
        self.assertEqual(post.call_count, 4)
        self.assertEqual(sleep.call_args.args[0], 3)
        self.assertNotIn("Authorization", post.call_args.kwargs["headers"])
        self.assertEqual(post.call_args.kwargs["json"]["reasoning_effort"], "low")

    def test_advanced_uses_per_stage_models_and_resumes_failed_review(self):
        checkpoint = Path(self.enterContext(TemporaryDirectory())) / "checkpoint.db"
        stages = ("preread", "translate", "proof", "final")
        efforts = ("", "low", "medium", "high")
        choices = {stage: {"modelid": i, "effort": efforts[i]} for i, stage in enumerate(stages)}
        models = {i: {"interface": "OpenAI", "name": stage, "url": "https://example.test", "secretkey": ""}
                  for i, stage in enumerate(stages)}
        config = {"mode": "advanced", "model": choices}
        calls = []
        replies = iter(["Overview\nGuide", "初稿", RuntimeError("interrupted"), "Review note", "定稿"])

        def answer(model, system, prompt):
            calls.append((model.model_name, model.effort))
            if model.model_name == "translate":
                self.assertIn("Guide", prompt)
            if model.model_name == "final":
                self.assertIn("Review note", prompt)
                self.assertIn("初稿", prompt)
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply

        def run():
            return langchain.translate_segments(["Document"], "简体中文", config, models, Mock(), checkpoint=checkpoint)

        with (
            patch.object(langchain._ChatModel, "ask", answer),
            patch.object(langchain._embeddings, "embed_documents", side_effect=lambda texts: [[1., 0.] for _ in texts]),
        ):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                run()
            self.assertEqual(run(), ["定稿"])
        self.assertEqual(calls, [("preread", ""), ("translate", "low"), ("proof", "medium"),
                                 ("proof", "medium"), ("final", "high")])
