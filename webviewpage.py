from __future__ import annotations

import mimetypes
import sqlite3
from pathlib import Path
from wsgiref.util import FileWrapper

import webview


FRONTPAGE_DIR = Path(__file__).resolve().parent / "frontpage"
INDEX_FILE = FRONTPAGE_DIR / "index.html"
FILES_DIR = Path(__file__).resolve().parent / "files"

create_window = webview.create_window
start = webview.start


def serve_frontpage(environ, start_response):
    request_path = environ.get("PATH_INFO", "/").lstrip("/")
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
