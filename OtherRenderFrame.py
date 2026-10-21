from __future__ import annotations

import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty
from tempfile import TemporaryDirectory
from threading import Event

import webview

import parse_utilities
from app_icon import load_icon
from configwebapi import ConfigWebApi
from webviewpage import FRONTPAGE_DIR, serve_frontpage

SETTINGS_FILE = FRONTPAGE_DIR / "settings.html"
CONFIG_CALLBACK = "window.configListener.onConfigUpdate"

create_window = webview.create_window
start = webview.start
logger = logging.getLogger(__name__)


def serve_settings(environ, start_response):
    if environ.get("PATH_INFO", "/") == "/":
        environ = {**environ, "PATH_INFO": "/settings.html"}
    return serve_frontpage(environ, start_response)


def _clean_status_loop(web_api, clean_status, loaded, closed):
    previous = None
    while not closed.is_set():
        if not loaded.wait(0.2):
            continue
        current = clean_status.snapshot()
        try:
            if previous is not None:
                if current["cleaning"] and not previous["cleaning"]:
                    web_api._notify_frontend("CleanTaskStart", {}, callback=CONFIG_CALLBACK)
                if current["cleaning"] and current["progress"] != previous["progress"]:
                    web_api._notify_frontend(
                        "CleanTaskProgress", {"Progress": current["progress"]}, callback=CONFIG_CALLBACK,
                    )
                if previous["cleaning"] and not current["cleaning"]:
                    web_api._notify_frontend("CleanTaskFinish", {}, callback=CONFIG_CALLBACK)
        except Exception:
            if closed.is_set():
                return
            logger.exception("Failed to update settings clean status")
        previous = current
        closed.wait(0.2)


def generate_window(commands=None):
    if not SETTINGS_FILE.is_file():
        raise FileNotFoundError(f"Frontend page not found: {SETTINGS_FILE}. Run npm run build in frontend/.")

    web_api = ConfigWebApi()
    window = create_window(
        "PDF Parser - 设置",
        serve_settings,
        js_api=web_api,
        width=900,
        height=720,
        min_size=(640, 560),
    )
    web_api._set_window(window)

    closed = Event()
    window.events.closed += closed.set

    def handle_commands():
        while not closed.is_set():
            try:
                command = commands.get(timeout=0.2)
            except Empty:
                continue
            except (EOFError, OSError, ValueError):
                return
            if command == "close":
                window.destroy()
                return
            if command == "show":
                window.show()
                window.restore()
                window.on_top = True
                window.on_top = False

    with TemporaryDirectory(prefix="pdfparser-settings-icon-") as directory:
        icon = Path(directory) / ("icon.ico" if sys.platform == "win32" else "icon.png")
        with load_icon() as bitmap:
            bitmap.save(icon)
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="settings-status") as updates:
            future = updates.submit(
                _clean_status_loop, web_api, parse_utilities.clean_status, window.events.loaded, closed,
            )
            try:
                start(handle_commands if commands is not None else None, icon=str(icon))
            finally:
                closed.set()
            future.result()


def run_renderer(commands, queue_in, clean_status, database_file):
    parse_utilities.queueIn = queue_in
    parse_utilities.clean_status = clean_status
    parse_utilities.DATABASE_FILE = database_file
    generate_window(commands)
