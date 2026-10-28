import json
import sqlite3
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, local
from unittest.mock import patch
from zipfile import ZIP_STORED, ZipFile

from lxml import etree
from mineru.types import MiddleJson
from pypdf import PdfWriter

import parse_utilities
import workthread
from epub_navigation import repair_epub_navigation


NAMESPACES = {
    "opf": "http://www.idpf.org/2007/opf",
    "dc": "http://purl.org/dc/elements/1.1/",
    "ncx": "http://www.daisy.org/z3986/2005/ncx/",
    "html": "http://www.w3.org/1999/xhtml",
    "epub": "http://www.idpf.org/2007/ops",
}


class EpubNavigationTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.pdf_path = self.directory / "source.pdf"
        self.cache_path = self.directory / "source_pdf.json"
        self.target_path = self.directory / "output.epub"
        self.writer = PdfWriter()
        self.addCleanup(self.writer.close)
        for page in range(2):
            self.writer.add_blank_page(width=600, height=800)
        self.writer.write(self.pdf_path)
        self.write_cache()
        database = self.directory / "data.db"
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.executescript(parse_utilities.DATABASE_SCHEMA_FILE.read_text(encoding="utf-8"))
            connection.execute(
                "INSERT INTO parsetasks(sourcefile, targfile, option, finish) VALUES (?, ?, 'standard', 1)",
                (str(self.pdf_path), str(self.cache_path)),
            )
        self.enterContext(patch.multiple(parse_utilities, DATABASE_FILE=database, STORAGE_DIR=self.directory))
        self.enterContext(patch.multiple(workthread, _stopping=Event(), _context=local()))

    def write_cache(self, headings=True):
        pages = []
        for page_idx, title in enumerate(["Overview", "Details"]):
            block = {
                "type": "doc_title" if page_idx == 0 else "paragraph_title",
                "level": page_idx + 1,
                "index": 0,
                "bbox": [0.1, 0.1, 0.9, 0.2],
                "content": [{"type": "text", "content": title}],
            }
            if not headings:
                block["type"] = "text"
                del block["level"]
            pages.append({"page_idx": page_idx, "blocks": [block]})
        middle = MiddleJson(
            metadata={"file_suffix": "pdf", "producer": {"name": "test", "version": "1"}},
            pages=pages,
            is_full_document=True,
        )
        self.cache_path.write_text(json.dumps(middle.to_dict()), encoding="utf-8")

    def render_task(self):
        workthread.do_task(str(self.pdf_path), str(self.target_path), "standard")
        return self.target_path.read_bytes()

    def assert_navigation(self, payload):
        with ZipFile(BytesIO(payload)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.infolist()[0].filename, "mimetype")
            self.assertEqual(archive.getinfo("mimetype").compress_type, ZIP_STORED)
            self.assertEqual(archive.read("mimetype"), b"application/epub+zip")
            self.assertEqual(len(archive.namelist()), len(set(archive.namelist())))
            self.assertIn("EPUB/toc.ncx", archive.namelist())
            package = etree.fromstring(archive.read("EPUB/package.opf"))
            nav = etree.fromstring(archive.read("EPUB/nav.xhtml"))
            ncx = etree.fromstring(archive.read("EPUB/toc.ncx"))
            content = etree.fromstring(archive.read("EPUB/text/content.xhtml"))
        manifest = package.find("opf:manifest", NAMESPACES)
        spine = package.find("opf:spine", NAMESPACES)
        ncx_items = manifest.xpath("opf:item[@media-type='application/x-dtbncx+xml']", namespaces=NAMESPACES)
        self.assertEqual(len(ncx_items), 1)
        self.assertEqual(ncx_items[0].get("href"), "toc.ncx")
        self.assertEqual(spine.get("toc"), ncx_items[0].get("id"))
        self.assertEqual(len(manifest.xpath("opf:item[@properties='nav']", namespaces=NAMESPACES)), 1)
        self.assertEqual(spine.xpath("opf:itemref/@idref", namespaces=NAMESPACES), ["nav", "content"])
        self.assertEqual(
            ncx.xpath("ncx:head/ncx:meta[@name='dtb:uid']/@content", namespaces=NAMESPACES),
            [package.findtext("opf:metadata/dc:identifier", namespaces=NAMESPACES)],
        )
        nav_points = ncx.xpath(".//ncx:navPoint", namespaces=NAMESPACES)
        self.assertTrue(nav_points)
        self.assertEqual([point.get("playOrder") for point in nav_points],
                         [str(position) for position in range(1, len(nav_points) + 1)])
        links = ncx.xpath(".//ncx:content/@src", namespaces=NAMESPACES)
        self.assertEqual(links, nav.xpath(".//html:nav[@epub:type='toc']//html:a/@href", namespaces=NAMESPACES))
        for href in links:
            member, target_id = href.split("#", 1)
            self.assertEqual(member, "text/content.xhtml")
            self.assertEqual(len(content.xpath("//*[@id=$target]", target=target_id)), 1)
        return ncx

    def test_cached_task_adds_compatible_directory_from_headings(self):
        ncx = self.assert_navigation(self.render_task())
        self.assertEqual(ncx.xpath(".//ncx:navLabel/ncx:text/text()", namespaces=NAMESPACES),
                         ["Overview", "Details"])
        self.assertEqual(len(ncx.xpath("ncx:navMap/ncx:navPoint/ncx:navPoint", namespaces=NAMESPACES)), 1)

    def test_cached_task_uses_original_pdf_bookmark_hierarchy(self):
        parent = self.writer.add_outline_item("第一章 概述", 0)
        self.writer.add_outline_item("第一节 详情", 1, parent=parent)
        self.writer.write(self.pdf_path)
        payload = self.render_task()
        ncx = self.assert_navigation(payload)
        self.assertEqual(ncx.xpath(".//ncx:navLabel/ncx:text/text()", namespaces=NAMESPACES),
                         ["第一章 概述", "第一节 详情"])
        self.assertEqual(len(ncx.xpath("ncx:navMap/ncx:navPoint/ncx:navPoint", namespaces=NAMESPACES)), 1)
        repaired, count = repair_epub_navigation(payload, self.pdf_path)
        self.assertEqual(count, 2)
        self.assert_navigation(repaired)

    def test_document_without_headings_keeps_body_navigation(self):
        self.write_cache(headings=False)
        ncx = self.assert_navigation(self.render_task())
        self.assertEqual(ncx.xpath(".//ncx:content/@src", namespaces=NAMESPACES),
                         ["text/content.xhtml#content-start"])

    def test_cached_task_without_original_pdf_keeps_generated_navigation(self):
        self.pdf_path.unlink()
        ncx = self.assert_navigation(self.render_task())
        self.assertEqual(ncx.xpath(".//ncx:navLabel/ncx:text/text()", namespaces=NAMESPACES),
                         ["Overview", "Details"])


if __name__ == "__main__":
    unittest.main()
