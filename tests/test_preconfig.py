import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from webview.event import Event as WebviewEvent

import parse_utilities
import preconfig


class PreconfigTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.database = self.directory / "settings.db"
        with closing(sqlite3.connect(self.database)) as connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
            with connection:
                connection.execute(
                    "INSERT INTO settings (confirmed_time, option, auto_clean_day) VALUES (?, ?, ?)",
                    ("2026-01-01T00:00:00", "advanced", 7),
                )
        self.storage = self.directory / "storage"
        self.storage.mkdir()
        self.mineru = self.directory / "mineru"
        self.mineru.mkdir()
        self.enterContext(patch.multiple(parse_utilities, DATABASE_FILE=self.database, STORAGE_DIR=self.storage,
                                       OPTION="standard"))
        self.api = preconfig.PreconfigApi(self.database)

    def latest(self):
        with closing(sqlite3.connect(self.database)) as connection:
            connection.row_factory = sqlite3.Row
            return dict(connection.execute("SELECT * FROM settings ORDER BY id DESC LIMIT 1").fetchone())

    def test_initial_state_uses_saved_paths_or_default_storage(self):
        with patch.object(preconfig, "_inspect_installation", side_effect=ValueError("not installed")), \
                patch.object(self.api, "get_drives", return_value=[]):
            self.assertEqual(self.api.get_initial_state()["storage_dir"], str(self.storage))
        preconfig._save_settings(self.database, self.mineru, self.directory)
        with patch.object(preconfig, "_inspect_installation", return_value=(self.mineru, {})) as inspect, \
                patch.object(self.api, "get_drives", return_value=[]):
            initial = self.api.get_initial_state()
            self.assertEqual(initial["storage_dir"], str(self.directory))
            self.assertEqual(initial["existing"], str(self.mineru))
            inspect.assert_called_once_with(str(self.mineru))

    def test_existing_and_install_modes_save_both_paths(self):
        for mode in ("existing", "install"):
            with self.subTest(mode=mode):
                api = preconfig.PreconfigApi(self.database)
                with patch.object(preconfig, "_inspect_installation", return_value=(self.mineru, {})), \
                        patch.object(preconfig, "_activate"), patch.object(preconfig, "_check_space"), \
                        patch.object(api, "_download") as download:
                    api.start(mode, str(self.mineru), str(self.storage))
                    api._worker.join(timeout=3)
                    self.assertFalse(api._worker.is_alive())
                    self.assertEqual(api.get_status()["phase"], "ready")
                    self.assertEqual(download.call_count, int(mode == "install"))
                latest = self.latest()
                self.assertEqual(latest["mineru_dir"], str(self.mineru))
                self.assertEqual(latest["storage_dir"], str(self.storage))
                self.assertEqual(latest["option"], "advanced")
                self.assertEqual(latest["auto_clean_day"], 7)

    def test_invalid_storage_does_not_start_or_save(self):
        for storage in ("", "relative", str(self.directory / "missing"), str(self.database)):
            with self.subTest(storage=storage), self.assertRaisesRegex(ValueError, "存储目录"):
                self.api.start("existing", str(self.mineru), storage)
        with patch.object(preconfig, "TemporaryDirectory", side_effect=PermissionError("read only")), \
                self.assertRaisesRegex(ValueError, "存储目录"):
            self.api.start("existing", str(self.mineru), str(self.storage))
        self.assertIsNone(self.api._worker)
        self.assertIsNone(self.latest()["storage_dir"])

    def test_failed_mineru_check_does_not_save_either_path(self):
        with patch.object(preconfig, "_inspect_installation", side_effect=ValueError("invalid models")):
            self.api.start("existing", str(self.mineru), str(self.storage))
            self.api._worker.join(timeout=3)
        self.assertEqual(self.api.get_status()["phase"], "error")
        self.assertIsNone(self.latest()["mineru_dir"])
        self.assertIsNone(self.latest()["storage_dir"])

    def test_complete_configuration_skips_window_and_applies_storage(self):
        preconfig._save_settings(self.database, self.mineru, self.storage)
        with patch.object(preconfig, "_activate") as activate, patch.object(preconfig.webview, "create_window") as window:
            preconfig.ensure_configured()
            activate.assert_called_once_with(self.mineru)
            window.assert_not_called()
        self.assertEqual(parse_utilities.STORAGE_DIR, self.storage)
        self.assertEqual(parse_utilities.OPTION, "advanced")

    def test_missing_storage_opens_setup_even_when_mineru_is_configured(self):
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("UPDATE settings SET mineru_dir=?", (str(self.mineru),))
        window = Mock()
        window.events.closing = WebviewEvent(None)
        with patch.object(preconfig.webview, "create_window", return_value=window) as create, \
                patch.object(preconfig.webview, "start"), patch.object(preconfig, "load_icon"), \
                self.assertRaises(SystemExit):
            preconfig.ensure_configured()
        create.assert_called_once()
