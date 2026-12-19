import base64
import re
import sqlite3
import unittest
from contextlib import closing, redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, local
from unittest.mock import patch

from docx import Document
from mineru.parser import ParseResult
from mineru.types import MiddleJson
from PIL import Image
from pypdf import PdfWriter

import localmain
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
        {"type": "equation", "index": 4, "bbox": [0.1, 0.7, 0.9, 0.9],
         "content": r"x^2 + y^2 = z^2"},
    ]
    return ParseResult(MiddleJson(
        metadata={"file_suffix": "pdf", "producer": {"name": "test", "version": "1"}},
        pages=[{"page_idx": 0, "blocks": blocks}],
        is_full_document=True,
    ))


class DocumentExportTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.source = self.directory / "示例%20.pdf"
        self.cache = self.directory / "cache"

    def export_from_desktop_cache(self, output):
        database = self.directory / "data.db"
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
        with (
            patch.multiple(parse_utilities, DATABASE_FILE=database, STORAGE_DIR=self.cache),
            patch.multiple(workthread, _stopping=Event(), _context=local()),
            patch.object(workthread, "_parse_with_progress", return_value=sample_result()) as parse_pdf,
        ):
            workthread.do_task(str(self.source), str(output.with_suffix(".md")), "standard")
            workthread.do_task(str(self.source), str(output), "standard")
        parse_pdf.assert_called_once_with(str(self.source), "standard")

    def test_docx_reuses_parse_cache_and_embeds_image(self):
        output = self.directory / "exports" / "示例.DOCX"
        self.export_from_desktop_cache(output)
        document = Document(output)
        self.assertEqual([p.text for p in document.paragraphs[:2]], ["导出示例", "可编辑的正文"])
        self.assertEqual(document.tables[0].cell(1, 0).text, "Example")
        self.assertEqual(len(document.inline_shapes), 1)
        self.assertEqual(list(output.parent.glob("*.tmp")), [])

    def assert_tex_document(self, output):
        source = output.read_text(encoding="utf-8")
        self.assertIn(r"\begin{document}", source)
        self.assertIn(r"\end{document}", source)
        self.assertIn("导出示例", source)
        self.assertIn("可编辑的正文", source)
        self.assertIn(r"\begin{longtable}", source)
        self.assertIn(r"x^2 + y^2 = z^2", source)
        paths = re.findall(r"\\detokenize\{(tex_resources/[^}]+)\}", source)
        self.assertEqual(len(paths), 1)
        with Image.open(output.parent / paths[0]) as image:
            self.assertEqual(image.size, (160, 80))

    def test_tex_reuses_parse_cache_and_exports_relative_figure(self):
        output = self.directory / "exports" / "示例%20.TEX"
        self.export_from_desktop_cache(output)
        self.assert_tex_document(output)
        self.assertEqual(list(output.parent.rglob("*.tmp")), [])

    def test_cli_exports_tex_from_inline_images(self):
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(self.source)
        output = self.source.with_suffix(".tex")
        with (
            patch.object(localmain, "parse_pdf", return_value=sample_result()) as parse_pdf,
            patch("sys.argv", ["localmain.py", str(self.source), "--format", "tex"]),
            redirect_stdout(StringIO()),
        ):
            localmain.main()
        parse_pdf.assert_called_once_with(self.source, "")
        self.assert_tex_document(output)
