from __future__ import annotations

import multiprocessing
from threading import Lock

import pystray

from app_icon import load_icon
import parse_utilities
from workthread import request_stop, run_renderer


class TrayApplication:
    def __init__(self):
        self.context = multiprocessing.get_context("spawn")
        self.process = None
        self.commands = None
        self.lock = Lock()
        self.stopping = False
        self.icon = pystray.Icon(
            "pdfparser", load_icon(), "PDF Parser",
            menu=pystray.Menu(
                pystray.MenuItem("显示", self.show_window, default=True),
                pystray.MenuItem("关闭", self.stop),
            ),
        )

    def show_window(self, *_):
        with self.lock:
            if self.stopping:
                return
            if self.process is not None and self.process.is_alive():
                self.commands.put("show")
                return
            self._release_window()
            self.commands = self.context.Queue()
            self.process = self.context.Process(
                target=run_renderer,
                args=(self.commands, parse_utilities.queueIn, parse_utilities.queueOut,
                      parse_utilities.clean_status, parse_utilities.current_parse_tasks),
                name="PDFParserWindow",
            )
            self.process.start()

    def _release_window(self):
        if self.process is not None:
            self.process.join()
            self.process.close()
            self.process = None
        if self.commands is not None:
            self.commands.cancel_join_thread()
            self.commands.close()
            self.commands = None

    def stop(self, *_):
        with self.lock:
            if self.stopping:
                return
            self.stopping = True
            request_stop()
            if self.process is not None and self.process.is_alive():
                self.commands.put("close")
                self.process.join(timeout=5)
                if self.process.is_alive():
                    self.process.terminate()
                    self.process.join()
            self._release_window()
        self.icon.stop()

    def run(self):
        try:
            self.show_window()
            self.icon.run()
        finally:
            self.stop()
