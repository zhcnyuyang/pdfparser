from __future__ import annotations

import logging
import json
import mimetypes
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty
from tempfile import TemporaryDirectory
from threading import Event
from wsgiref.util import FileWrapper

import webview

import parse_utilities
from app_icon import ICON_FILE, load_icon
from webapi import WebApi

logger = logging.getLogger(__name__)
FRONTPAGE_DIR = Path(__file__).resolve().parent / "frontpage"
INDEX_FILE = FRONTPAGE_DIR / "index.html"

create_window = webview.create_window
start = webview.start

def serve_frontpage(environ, start_response):
    request_path = environ.get("PATH_INFO", "/").lstrip("/")
    if request_path in ("favicon.ico", "favicon.svg"):
        data = ICON_FILE.read_bytes()
        start_response("200 OK", [("Content-Type", "image/svg+xml")])
        return [data]
    file_path = (FRONTPAGE_DIR / request_path).resolve()

    if not file_path.is_relative_to(FRONTPAGE_DIR):
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")])
        return [b"Not found"]

    if not file_path.is_file():
        if request_path.split("/", 1)[0] == "assets" or Path(request_path).suffix:
            start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8")])
            return [b"Not found"]
        file_path = INDEX_FILE

    content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    start_response("200 OK", [("Content-Type", content_type)])
    return FileWrapper(file_path.open("rb"))

def _queue_out_loop(web_api, queue_out, loaded, closed):
    while not closed.is_set():
        if not loaded.wait(0.2):
            continue
        if closed.is_set():
            return
        try:
            message = queue_out.get(timeout=0.2)
        except Empty:
            continue
        except (EOFError, OSError, ValueError):
            return
        if closed.is_set():
            return
        try:
            try:
                data = json.loads(message)
                kind = data.get("OutType") if isinstance(data, dict) else None
            except (ValueError, TypeError):
                kind = None
            if kind in {"CleanTaskStart", "CleanTaskFinish", "CleanTaskProgress", "CleanTaskPushback"}:
                web_api._send_to_frontend(message, callback="window.configListener.onConfigUpdate")
            else:
                web_api._send_to_frontend(message)
        except Exception:
            if closed.is_set():
                return
            logger.exception("Failed to forward queueOut message to frontend")


def _bind_file_drop(window):
    from webview.dom import DOMEventHandler

    def on_drop(event):
        files = event.get("dataTransfer", {}).get("files", [])
        paths = [file["pywebviewFullPath"] for file in files if file.get("pywebviewFullPath")]
        window.evaluate_js(
            "window.dispatchEvent(new CustomEvent('pdfparser-files-dropped', "
            f"{{detail: {json.dumps(paths)}}}));"
        )

    window.dom.document.events.drop += DOMEventHandler(on_drop, prevent_default=True)


def generate_window(commands=None):
    if not INDEX_FILE.is_file():
        raise FileNotFoundError(f"Frontend page not found: {INDEX_FILE}")

    web_api = WebApi()
    window = create_window(
        "PDF Parser",
        serve_frontpage,
        js_api=web_api,
        width=1200,
        height=800,
    )
    web_api._set_window(window)
    window.events.loaded += lambda: _bind_file_drop(window)

    closed = Event()
    window.events.closed += closed.set

    def handle_commands():
        while not closed.is_set():
            try:
                command = commands.get(timeout=0.2)
            except Empty:
                continue
            if command == "close":
                window.destroy()
                return
            if command == "show":
                window.show()
                window.restore()
                window.on_top = True
                window.on_top = False

    with TemporaryDirectory(prefix="pdfparser-icon-") as directory:
        icon = Path(directory) / ("icon.ico" if sys.platform == "win32" else "icon.png")
        load_icon().save(icon)
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="queue-out") as messages:
            future = None
            if parse_utilities.queueOut is not None:
                future = messages.submit(
                    _queue_out_loop, web_api, parse_utilities.queueOut, window.events.loaded, closed,
                )
            try:
                start(handle_commands if commands is not None else None, icon=str(icon))
            finally:
                closed.set()
            if future is not None:
                future.result()
