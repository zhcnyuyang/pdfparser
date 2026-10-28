from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from pypdf import PdfReader


XHTML_NS = "http://www.w3.org/1999/xhtml"
EPUB_NS = "http://www.idpf.org/2007/ops"
OPF_NS = "http://www.idpf.org/2007/opf"
DC_NS = "http://purl.org/dc/elements/1.1/"
NCX_NS = "http://www.daisy.org/z3986/2005/ncx/"
CONTENT_PATH = "EPUB/text/content.xhtml"
NAV_PATH = "EPUB/nav.xhtml"
PACKAGE_PATH = "EPUB/package.opf"
NCX_PATH = "EPUB/toc.ncx"
HEADING_TAGS = {f"{{{XHTML_NS}}}h{level}" for level in range(1, 7)}


@dataclass
class _Bookmark:
    title: str
    page_idx: int
    children: list[_Bookmark] = field(default_factory=list)
    href: str = ""


def _read_bookmarks(pdf_path: Path) -> list[_Bookmark]:
    reader = PdfReader(str(pdf_path))

    def read_level(items: list) -> list[_Bookmark]:
        entries: list[_Bookmark] = []
        previous: _Bookmark | None = None
        for item in items:
            if isinstance(item, list):
                children = read_level(item)
                if previous is None:
                    entries.extend(children)
                else:
                    previous.children.extend(children)
                continue

            title = " ".join(item.title.split())
            page_idx = reader.get_destination_page_number(item)
            if not title or title.casefold() == "[start of body text]" or page_idx is None:
                previous = None
                continue
            previous = _Bookmark(title=title, page_idx=page_idx)
            entries.append(previous)
        return entries

    return read_level(reader.outline)


def _title_key(title: str) -> str:
    title = unicodedata.normalize("NFKC", title).casefold()
    title = re.sub(r"^\s*(?:chapter\s+)?\d+\s*[.:-]?\s*", "", title)
    return "".join(char for char in title if char.isalnum())


def _serialize(tree: etree._ElementTree) -> bytes:
    return etree.tostring(
        tree,
        encoding="utf-8",
        xml_declaration=True,
        doctype=tree.docinfo.doctype or None,
    )


def _assign_targets(bookmarks: list[_Bookmark], content: etree._ElementTree) -> list[_Bookmark]:
    blocks_by_page: dict[int, list[etree._Element]] = {}
    existing_ids = {
        node.get("id")
        for node in content.iter()
        if node.get("id")
    }
    for block in content.iter(f"{{{XHTML_NS}}}div"):
        page_idx = block.get("data-page-idx")
        if page_idx is not None:
            blocks_by_page.setdefault(int(page_idx), []).append(block)

    if not blocks_by_page:
        return []

    page_indices = sorted(blocks_by_page)
    next_id = 1

    def target_for(bookmark: _Bookmark) -> str | None:
        nonlocal next_id
        page_idx = bookmark.page_idx
        if page_idx not in blocks_by_page:
            following = next((idx for idx in page_indices if idx > page_idx), None)
            if following is None or following - page_idx > 1:
                return None
            page_idx = following

        blocks = blocks_by_page[page_idx]
        headings = [
            child
            for block in blocks
            for child in block
            if child.tag in HEADING_TAGS
        ]
        wanted = _title_key(bookmark.title)
        if wanted and headings:
            best = max(
                headings,
                key=lambda heading: SequenceMatcher(
                    None, wanted, _title_key("".join(heading.itertext()))
                ).ratio(),
            )
            similarity = SequenceMatcher(
                None, wanted, _title_key("".join(best.itertext()))
            ).ratio()
            if similarity >= 0.7 and best.get("id"):
                return best.get("id")

        first_block = blocks[0]
        if first_block.get("id"):
            return first_block.get("id")
        while f"pdf-bookmark-{next_id}" in existing_ids:
            next_id += 1
        target_id = f"pdf-bookmark-{next_id}"
        next_id += 1
        first_block.set("id", target_id)
        existing_ids.add(target_id)
        return target_id

    def resolve(entries: list[_Bookmark]) -> list[_Bookmark]:
        resolved: list[_Bookmark] = []
        for entry in entries:
            children = resolve(entry.children)
            target_id = target_for(entry)
            if target_id is None:
                resolved.extend(children)
                continue
            entry.href = f"text/content.xhtml#{target_id}"
            entry.children = children
            resolved.append(entry)
        return resolved

    return resolve(bookmarks)


def _update_nav(nav: etree._ElementTree, bookmarks: list[_Bookmark]) -> None:
    toc = next(
        (
            node
            for node in nav.iter(f"{{{XHTML_NS}}}nav")
            if node.get(f"{{{EPUB_NS}}}type") == "toc"
        ),
        None,
    )
    if toc is None:
        raise ValueError("EPUB 中没有 toc 导航节点")
    for child in list(toc):
        if child.tag == f"{{{XHTML_NS}}}ol":
            toc.remove(child)

    def add_items(parent: etree._Element, entries: list[_Bookmark]) -> None:
        for entry in entries:
            li = etree.SubElement(parent, f"{{{XHTML_NS}}}li")
            link = etree.SubElement(li, f"{{{XHTML_NS}}}a", href=entry.href)
            link.text = entry.title
            if entry.children:
                add_items(etree.SubElement(li, f"{{{XHTML_NS}}}ol"), entry.children)

    add_items(etree.SubElement(toc, f"{{{XHTML_NS}}}ol"), bookmarks)


def _read_nav_items(nav: etree._ElementTree, content: etree._ElementTree) -> list[_Bookmark]:
    toc = next(
        (
            node
            for node in nav.iter(f"{{{XHTML_NS}}}nav")
            if node.get(f"{{{EPUB_NS}}}type") == "toc"
        ),
        None,
    )
    if toc is None:
        raise ValueError("EPUB 中没有 toc 导航节点")

    content_ids = {node.get("id") for node in content.iter() if node.get("id")}

    def read_list(ordered_list: etree._Element) -> list[_Bookmark]:
        entries: list[_Bookmark] = []
        for item in ordered_list:
            if item.tag != f"{{{XHTML_NS}}}li":
                continue
            link = item.find(f"{{{XHTML_NS}}}a")
            nested = item.find(f"{{{XHTML_NS}}}ol")
            children = read_list(nested) if nested is not None else []
            if link is None:
                entries.extend(children)
                continue
            title = " ".join("".join(link.itertext()).split())
            href = link.get("href", "")
            path, separator, target_id = href.partition("#")
            if not title or not separator or path != "text/content.xhtml" or target_id not in content_ids:
                entries.extend(children)
                continue
            entries.append(_Bookmark(title=title, page_idx=-1, children=children, href=href))
        return entries

    ordered_list = toc.find(f"{{{XHTML_NS}}}ol")
    return read_list(ordered_list) if ordered_list is not None else []


def _update_package(package: etree._ElementTree) -> tuple[str, str]:
    root = package.getroot()
    manifest = root.find(f"{{{OPF_NS}}}manifest")
    spine = root.find(f"{{{OPF_NS}}}spine")
    if manifest is None or spine is None:
        raise ValueError("EPUB 包缺少 manifest 或 spine")

    ncx_item = next(
        (item for item in manifest if item.get("href") == "toc.ncx"),
        None,
    )
    if ncx_item is None:
        ncx_item = etree.SubElement(manifest, f"{{{OPF_NS}}}item")
        ncx_item.set("id", "ncx")
        ncx_item.set("href", "toc.ncx")
        ncx_item.set("media-type", "application/x-dtbncx+xml")
    spine.set("toc", ncx_item.get("id"))
    if not any(item.get("idref") == "nav" for item in spine):
        spine.insert(0, etree.Element(f"{{{OPF_NS}}}itemref", idref="nav"))

    title = root.findtext(f"{{{OPF_NS}}}metadata/{{{DC_NS}}}title") or "Contents"
    identifier = root.findtext(f"{{{OPF_NS}}}metadata/{{{DC_NS}}}identifier") or ""
    return title, identifier


def _build_ncx(title: str, identifier: str, bookmarks: list[_Bookmark]) -> bytes:
    def depth(entries: list[_Bookmark]) -> int:
        return max((1 + depth(entry.children) for entry in entries), default=0)

    root = etree.Element(f"{{{NCX_NS}}}ncx", nsmap={None: NCX_NS}, version="2005-1")
    head = etree.SubElement(root, f"{{{NCX_NS}}}head")
    etree.SubElement(head, f"{{{NCX_NS}}}meta", name="dtb:uid", content=identifier)
    etree.SubElement(head, f"{{{NCX_NS}}}meta", name="dtb:depth", content=str(depth(bookmarks)))
    etree.SubElement(head, f"{{{NCX_NS}}}meta", name="dtb:totalPageCount", content="0")
    etree.SubElement(head, f"{{{NCX_NS}}}meta", name="dtb:maxPageNumber", content="0")
    document_title = etree.SubElement(root, f"{{{NCX_NS}}}docTitle")
    etree.SubElement(document_title, f"{{{NCX_NS}}}text").text = title
    nav_map = etree.SubElement(root, f"{{{NCX_NS}}}navMap")
    position = 0

    def add_items(parent: etree._Element, entries: list[_Bookmark]) -> None:
        nonlocal position
        for entry in entries:
            position += 1
            nav_point = etree.SubElement(
                parent,
                f"{{{NCX_NS}}}navPoint",
                id=f"navPoint-{position}",
                playOrder=str(position),
            )
            label = etree.SubElement(nav_point, f"{{{NCX_NS}}}navLabel")
            etree.SubElement(label, f"{{{NCX_NS}}}text").text = entry.title
            etree.SubElement(nav_point, f"{{{NCX_NS}}}content", src=entry.href)
            add_items(nav_point, entry.children)

    add_items(nav_map, bookmarks)
    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


def repair_epub_navigation(epub_bytes: bytes, pdf_path: Path | None = None) -> tuple[bytes, int]:
    pdf_bookmarks = _read_bookmarks(pdf_path) if pdf_path is not None and pdf_path.is_file() else []

    with ZipFile(BytesIO(epub_bytes)) as original:
        content = etree.parse(BytesIO(original.read(CONTENT_PATH)))
        nav = etree.parse(BytesIO(original.read(NAV_PATH)))
        package = etree.parse(BytesIO(original.read(PACKAGE_PATH)))
        bookmarks = _assign_targets(pdf_bookmarks, content) if pdf_bookmarks else []
        pdf_bookmark_count = 0
        if bookmarks:
            _update_nav(nav, bookmarks)
            pdf_bookmark_count = sum(1 for _ in _walk_bookmarks(bookmarks))
        else:
            bookmarks = _read_nav_items(nav, content)
        if not bookmarks:
            raise ValueError("EPUB 没有可用的目录链接")

        title, identifier = _update_package(package)
        replacements = {
            CONTENT_PATH: _serialize(content),
            NAV_PATH: _serialize(nav),
            PACKAGE_PATH: _serialize(package),
            NCX_PATH: _build_ncx(title, identifier, bookmarks),
        }

        output = BytesIO()
        with ZipFile(output, "w") as updated:
            for item in original.infolist():
                payload = replacements.pop(item.filename, None)
                updated.writestr(item, payload if payload is not None else original.read(item.filename))
            for name, payload in replacements.items():
                updated.writestr(name, payload, compress_type=ZIP_DEFLATED)

    return output.getvalue(), pdf_bookmark_count


def _walk_bookmarks(entries: list[_Bookmark]):
    for entry in entries:
        yield entry
        yield from _walk_bookmarks(entry.children)
