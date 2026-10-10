from __future__ import annotations

import mimetypes
import sys
from pathlib import Path
from queue import Empty
from tempfile import TemporaryDirectory
from threading import Event
from wsgiref.util import FileWrapper

import webview

from app_icon import ICON_FILE, load_icon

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

def generate_window(commands=None):
    if not INDEX_FILE.is_file():
        raise FileNotFoundError(f"Frontend page not found: {INDEX_FILE}")

    window = create_window(
        "PDF Parser",
        serve_frontpage,
        width=1200,
        height=800,
    )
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
        start(handle_commands if commands is not None else None, icon=str(icon))
