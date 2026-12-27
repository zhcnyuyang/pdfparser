"""Text runs shared by XHTML chapters and embedded Markdown HTML blocks."""

from collections.abc import Iterator
from copy import deepcopy

from lxml import etree

from .parserbase import translatable


_BLOCKS = set("""
    article aside blockquote body caption dd div dl dt figure figcaption footer form
    h1 h2 h3 h4 h5 h6 header hr li main nav ol p section table tbody td tfoot th thead tr ul
""".split())
_MEDIA = {"img", "video", "audio", "script", "svg", "style"}
_SKIP = _MEDIA | {"code", "pre", "math", "textarea", "head"}


def _tag(node) -> str:
    return etree.QName(node).localname.lower() if isinstance(node.tag, str) else ""


def _inline_text(node):
    if _tag(node) not in _SKIP and isinstance(node.tag, str):
        if translatable(node.text):
            yield node, "text"
        for child in node:
            yield from _inline_text(child)
    if translatable(node.tail):
        yield node, "tail"


def _groups(parent):
    # A block can have text both before and after a nested list or table.
    preceding = None
    inline = []
    for child in list(parent):
        if _tag(child) not in _BLOCKS:
            inline.append(child)
            continue
        yield parent, preceding, inline
        yield from _groups(child)
        preceding = child
        inline = []
    yield parent, preceding, inline


def _slots(parent, preceding, inline):
    node, key = (parent, "text") if preceding is None else (preceding, "tail")
    if translatable(getattr(node, key)):
        yield node, key
    for child in inline:
        yield from _inline_text(child)


def extract_markup(body) -> Iterator[str]:
    for group in _groups(body):
        for node, key in _slots(*group):
            yield getattr(node, key)


def _append_copy(parent, preceding, inline):
    namespace = etree.QName(parent).namespace
    line_break = etree.Element(etree.QName(namespace, "br"))
    line_break.tail = parent.text if preceding is None else preceding.tail
    copies = [deepcopy(child) for child in inline]
    for child in copies:
        for element in child.iter():
            element.attrib.pop("id", None)
            element.attrib.pop("{http://www.w3.org/XML/1998/namespace}id", None)
            if _tag(element) in _MEDIA:
                element.clear(keep_tail=True)
                element.tag = etree.QName(namespace, "span")
    last = inline[-1] if inline else preceding
    end = parent.index(last) + 1 if last is not None else 0
    parent[end:end] = [line_break, *copies]
    return _slots(parent, line_break, copies)


def fill_markup(body, translations: Iterator[str], bilingual: bool) -> None:
    for parent, preceding, inline in _groups(body):
        slots = list(_slots(parent, preceding, inline))
        if not slots:
            continue
        if bilingual:
            slots = _append_copy(parent, preceding, inline)
        for node, key in slots:
            setattr(node, key, next(translations))
