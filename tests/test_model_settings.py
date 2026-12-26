import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import langchain
import parse_utilities
from configwebapi import ConfigWebApi
from webapi import WebApi


class ModelSettingsTests(unittest.TestCase):
    def setUp(self):
        database = Path(self.enterContext(TemporaryDirectory())) / "settings.db"
        with closing(sqlite3.connect(database)) as connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
        self.enterContext(patch.object(parse_utilities, "DATABASE_FILE", database))
        self.api = WebApi()
        self.settings = ConfigWebApi()
        self.get = self.enterContext(patch.object(langchain.requests, "get"))
        self.provider = self.api.save_provider({
            "name": "test", "url": r" https\://Example.TEST/api/paas/v4/chat/completions/?key=ignore#example ",
            "secretkey": "private",
        })

    def reply(self, *names):
        response = Mock(status_code=200)
        response.json.return_value = {"data": [{"id": name} for name in names] + [None, {}, {"id": 123}]}
        self.get.return_value = response

    def test_normalize_on_save_and_use_the_same_base_for_every_interface(self):
        base = "https://example.test/api/paas/v4"
        self.assertEqual(self.settings.list_providers(), [
            {"id": self.provider, "name": "test", "url": base, "models": []},
        ])
        for suffix in ("", "/", "/models", "/messages?api_key=remove", "/models/gemini-pro:generateContent",
                       "/models/gemini-2.5-flash:streamGenerateContent?alt=sse", "/responses/"):
            with self.subTest(suffix=suffix):
                self.assertEqual(self.api.normalize_provider_url(base + suffix), base)
        for url in ("ftp://example.test", "https://name:secret@example.test/v1", "https://bad host/", "https://a:x/v1"):
            with self.assertRaises(ValueError):
                self.api.normalize_provider_url(url)
        for interface, suffix in (("OpenAI", "/chat/completions"), ("Anthropic", "/messages"),
                                  ("Gemini", "/models/book:generateContent")):
            # Existing installations can still contain a complete URL in the database.
            model = {"interface": interface, "url": base + "/chat/completions", "name": "book", "secretkey": ""}
            self.assertEqual(langchain._model(model, "").endpoint, base + suffix)
        self.get.assert_not_called()

    def test_discover_preview_import_and_refresh(self):
        self.reply("glm-5.4", " GLM-5.4 ", "Claude-3", "Anthropic-test", "GEMINI-pro", "claude-gemini", "")
        candidates = self.settings.discover_models(self.provider)
        self.get.assert_called_once_with(
            "https://example.test/api/paas/v4/models", headers={"Authorization": "Bearer private"},
            timeout=(4, 8), allow_redirects=False,
        )
        self.assertEqual([(item["name"], item["interface"]) for item in candidates], [
            ("glm-5.4", "OpenAI"), ("Claude-3", "Anthropic"), ("Anthropic-test", "Anthropic"),
            ("GEMINI-pro", "Gemini"), ("claude-gemini", "Anthropic"),
        ])
        self.assertEqual(self.api.list_providers()[0]["models"], [])
        selected = ["glm-5.4", "Claude-3", "claude-3"]
        self.assertEqual(self.api.add_models(self.provider, selected), 2)
        self.assertEqual(self.settings.add_models(self.provider, selected), 0)
        self.reply("GLM-5.4", "Claude-3", "glm-5.5")
        self.assertEqual(self.settings.discover_models(self.provider), [{"name": "glm-5.5", "interface": "OpenAI"}])
        self.assertEqual(self.settings.add_models(self.provider, ["glm-5.5"]), 1)
        self.assertEqual(self.api.discover_models(self.provider), [])
        self.assertEqual([m["name"] for m in self.api.list_providers()[0]["models"]], ["glm-5.4", "Claude-3", "glm-5.5"])

    def test_series_has_priority_and_is_scoped_to_the_provider(self):
        for name, interface in (("claude-3-5-sonnet", "OpenAI"), ("claude-3-5-haiku", "Anthropic"),
                                ("gemini-2.5-flash", "Anthropic"), ("qwen2.5-7b", "Gemini")):
            self.api.save_model({"providerid": self.provider, "name": name, "interface": interface})
        self.reply("Claude-Sonnet-4", "gemini-3-flash", "team/Qwen3-8B", "team/Other-1")
        self.assertEqual([m["interface"] for m in self.api.discover_models(self.provider)],
                         ["OpenAI", "Anthropic", "Gemini", "OpenAI"])
        other = self.api.save_provider({"name": "second", "url": "http://localhost:9000/"})
        self.assertEqual([m["interface"] for m in self.api.discover_models(other)],
                         ["Anthropic", "Gemini", "OpenAI", "OpenAI"])
        self.assertEqual(self.get.call_args.args[0], "http://localhost:9000/v1/models")
        self.assertEqual(self.get.call_args.kwargs["headers"], {})
        self.api.save_model({"providerid": other, "name": "Gemini-pro", "interface": "auto"})
        self.assertEqual(self.settings.list_providers()[1]["models"][0]["interface"], "Gemini")

    def test_unavailable_list_leaves_provider_and_manual_models_intact(self):
        self.api.save_model({"providerid": self.provider, "name": "custom"})
        malformed = Mock(status_code=200)
        malformed.json.return_value = {"data": "invalid"}
        invalid = Mock(status_code=200)
        invalid.json.side_effect = ValueError
        self.get.side_effect = [langchain.requests.Timeout(), Mock(status_code=403), malformed, invalid]
        initial = self.settings.list_providers()
        for _ in range(4):
            self.assertIsNone(self.api.discover_models(self.provider))
        self.assertEqual(self.settings.list_providers(), initial)
