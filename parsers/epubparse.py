from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
import posixpath

from ebooklib import epub
from lxml import etree

from .markup import extract_markup, fill_markup
from .parserbase import ParserBase


class _ChapterWriter(epub.EpubWriter):
    def _write_items(self) -> None:
        # EbookLib normally regenerates the navigation and chapter head from templates.
        # Use our complete XHTML instead, keeping styles, anchors and custom navigation.
        for item in self.book.get_items():
            name = posixpath.normpath(f"{self.book.FOLDER_NAME}/{item.file_name}")
            self.out.writestr(name, item.content)

    def _write_opf_spine(self, root, ncx_id) -> None:
        super()._write_opf_spine(root, ncx_id)
        if ncx_id is None:
            root.find("spine").attrib.pop("toc", None)


def _chapters(book):
    # Spine order may differ from the order of items in the manifest.
    chapters = {
        item.id: item for item in book.get_items()
        if isinstance(item, epub.EpubHtml) and not isinstance(item, epub.EpubNav)
    }
    order = [uid for uid, _ in book.spine]
    order.extend(chapters)
    for uid in dict.fromkeys(order):
        item = chapters.get(uid)
        if item is None:
            continue
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        root = etree.fromstring(item.content, parser)
        body = root.find("{*}body")
        if body is not None:
            yield item, root, body


class EpubParser(ParserBase):
    def _extract(self) -> Iterator[str]:
        book = epub.read_epub(BytesIO(self.content))
        for _, _, body in _chapters(book):
            yield from extract_markup(body)

    def _write(self, target: Path, translations: Iterator[str], bilingual: bool) -> None:
        book = epub.read_epub(BytesIO(self.content))
        for item, root, body in _chapters(book):
            fill_markup(body, translations, bilingual)
            item.set_content(etree.tostring(root.getroottree(), encoding="utf-8", xml_declaration=True))
        writer = _ChapterWriter(target, book)
        writer.process()
        writer.write()
