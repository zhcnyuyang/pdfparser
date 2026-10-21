import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import parse_utilities
import OtherRenderFrame
import tray_app


class SettingsRendererTests(unittest.TestCase):
    def test_settings_root_serves_settings_page(self):
        start_response = Mock()
        with patch.object(OtherRenderFrame, "serve_frontpage", return_value=[b"settings"]) as serve:
            self.assertEqual(OtherRenderFrame.serve_settings({"PATH_INFO": "/"}, start_response), [b"settings"])
        serve.assert_called_once_with({"PATH_INFO": "/settings.html"}, start_response)

    def test_renderer_receives_shared_backend_state(self):
        commands = Mock()
        queue_in = Mock()
        clean_status = Mock()
        database_file = Path("test-settings.db")
        with patch.object(parse_utilities, "queueIn", None), \
                patch.object(parse_utilities, "clean_status", None), \
                patch.object(parse_utilities, "DATABASE_FILE", None), \
                patch.object(OtherRenderFrame, "generate_window") as generate_window:
            OtherRenderFrame.run_renderer(commands, queue_in, clean_status, database_file)
            self.assertIs(parse_utilities.queueIn, queue_in)
            self.assertIs(parse_utilities.clean_status, clean_status)
            self.assertEqual(parse_utilities.DATABASE_FILE, database_file)
        generate_window.assert_called_once_with(commands)


class TraySettingsTests(unittest.TestCase):
    def setUp(self):
        self.icon_patch = patch.object(tray_app.pystray, "Icon")
        self.load_icon_patch = patch.object(tray_app, "load_icon")
        self.icon = self.icon_patch.start()
        self.load_icon_patch.start()
        self.addCleanup(self.icon_patch.stop)
        self.addCleanup(self.load_icon_patch.stop)

    def test_settings_menu_is_between_show_and_close(self):
        tray_app.TrayApplication()
        menu = self.icon.call_args.kwargs["menu"]
        self.assertEqual([item.text for item in menu.items], ["显示", "设置", "关闭"])

    def test_settings_starts_a_separate_renderer_process(self):
        application = tray_app.TrayApplication()
        application.context = Mock()
        process = application.context.Process.return_value
        commands = application.context.Queue.return_value

        application.show_settings()

        application.context.Process.assert_called_once_with(
            target=tray_app.run_settings_renderer,
            args=(commands, parse_utilities.queueIn, parse_utilities.clean_status,
                  parse_utilities.DATABASE_FILE),
            name="PDFParserSettingsWindow",
        )
        process.start.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
