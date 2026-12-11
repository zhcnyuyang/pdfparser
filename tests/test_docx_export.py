import base64
import sqlite3
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, local
from unittest.mock import patch

from docx import Document
from mineru.parser import ParseResult
from mineru.types import MiddleJson
from PIL import Image

import parse_utilities
import workthread


def sample_result():
    image = BytesIO()
    Image.new("RGB", (160, 80), "steelblue").save(image, format="PNG")
    image_data = base64.b64encode(image.getvalue()).decode("ascii")
    blocks = [
        {"type": "doc_title", "index": 0, "bbox": [0.1, 0.1, 0.9, 0.2], "level": 1,
         "content": [{"type": "text", "content": "导出示例"}]},
        {"type": "text", "index": 1, "bbox": [0.1, 0.2, 0.9, 0.3],
         "content": [{"type": "text", "content": "可编辑的正文"}]},
        {"type": "image", "index": 2, "bbox": [0.1, 0.3, 0.9, 0.5], "content": [
            {"type": "image_body", "index": 2, "content": "", "image_base64": f"data:image/png;base64,{image_data}"},
        ]},
        {"type": "table", "index": 3, "bbox": [0.1, 0.5, 0.9, 0.7], "content": [
            {"type": "table_body", "index": 3, "content": "<table><tr><th>Item</th><th>Count</th></tr>"
             "<tr><td>Example</td><td>1</td></tr></table>"},
        ]},
    ]
    return ParseResult(MiddleJson(
        metadata={"file_suffix": "pdf", "producer": {"name": "test", "version": "1"}},
        pages=[{"page_idx": 0, "blocks": blocks}],
        is_full_document=True,
    ))


class DocxExportTests(unittest.TestCase):
    def test_docx_reuses_parse_cache_and_embeds_image(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        database = directory / "data.db"
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))

        cache = directory / "cache"
        source = directory / "示例.pdf"
        output = directory / "exports" / "示例.DOCX"
        with (
            patch.multiple(parse_utilities, DATABASE_FILE=database, STORAGE_DIR=cache),
            patch.multiple(workthread, _stopping=Event(), _context=local()),
            patch.object(workthread, "_parse_with_progress", return_value=sample_result()) as parse_pdf,
        ):
            workthread.do_task(str(source), str(output.with_suffix(".md")), "standard")
            workthread.do_task(str(source), str(output), "standard")

        parse_pdf.assert_called_once_with(str(source), "standard")
        document = Document(output)
        self.assertEqual([p.text for p in document.paragraphs[:2]], ["导出示例", "可编辑的正文"])
        self.assertEqual(document.tables[0].cell(1, 0).text, "Example")
        self.assertEqual(len(document.inline_shapes), 1)
        self.assertEqual(list(output.parent.glob("*.tmp")), [])
