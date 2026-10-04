from __future__ import annotations

import mimetypes
import sqlite3
from pathlib import Path
from wsgiref.util import FileWrapper

import webview


FRONTPAGE_DIR = Path(__file__).resolve().parent / "frontpage"
INDEX_FILE = FRONTPAGE_DIR / "index.html"
FILES_DIR = Path(__file__).resolve().parent / "files"
DATABASE_FILE = FILES_DIR / "data.db"
DATABASE_SCHEMA_FILE = FILES_DIR / "config.sql"


def initialize_database() -> None:
    if DATABASE_FILE.exists():
        return

    schema = DATABASE_SCHEMA_FILE.read_text(encoding="utf-8")
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_FILE)
    try:
        connection.executescript(schema)
    finally:
        connection.close()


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


def main() -> None:
    initialize_database()

    if not INDEX_FILE.is_file():
        raise FileNotFoundError(f"Frontend page not found: {INDEX_FILE}")

    webview.create_window("PDF Parser", serve_frontpage, width=1200, height=800)
    webview.start()


if __name__ == "__main__":
    main()
