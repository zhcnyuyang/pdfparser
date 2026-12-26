from collections.abc import Iterator
from copy import deepcopy
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.parts.hdrftr import FooterPart, HeaderPart
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from .parserbase import ParserBase, translatable


_TEXT_RUN_TAGS = {qn(tag) for tag in ("w:rPr", "w:t", "w:tab", "w:cr", "w:br")}


def _paragraphs(document) -> Iterator[Paragraph]:
    # Traversing the underlying paragraphs includes nested tables and avoids merged-cell duplicates.
    parts = [document.element.body]
    parts.extend(
        part.element for part in document.part.related_parts.values()
        if isinstance(part, (HeaderPart, FooterPart))
    )
    for part in parts:
        for element in part.iter(qn("w:p")):
            yield Paragraph(element, document)


def _text_nodes(paragraph: Paragraph):
    for item in paragraph.iter_inner_content():
        runs = [item] if isinstance(item, Run) else item.runs
        for run in runs:
            # Assigning run.text would also remove drawings, breaks and field instructions.
            for node in run._r.findall(qn("w:t")):
                if translatable(node.text):
                    yield node


def _append_translation(paragraph: Paragraph):
    # Reuse the paragraph and numbering, cloning only its formatted text and hyperlinks.
    copy = deepcopy(paragraph._p)
    for child in list(copy):
        if child.tag not in {qn("w:r"), qn("w:hyperlink")}:
            copy.remove(child)
    for run in copy.xpath("./w:r | ./w:hyperlink/w:r"):
        for child in list(run):
            if child.tag not in _TEXT_RUN_TAGS:
                run.remove(child)
            elif child.tag == qn("w:br") and child.get(qn("w:type")) in {"page", "column"}:
                run.remove(child)
    nodes = list(_text_nodes(Paragraph(copy, paragraph)))
    paragraph.add_run().add_break()
    paragraph._p.extend(copy)
    return nodes


class DocxParser(ParserBase):
    def _extract(self) -> Iterator[str]:
        document = Document(BytesIO(self.content))
        for paragraph in _paragraphs(document):
            for node in _text_nodes(paragraph):
                yield node.text

    def _write(self, target: Path, translations: Iterator[str], bilingual: bool) -> None:
        document = Document(BytesIO(self.content))
        for paragraph in _paragraphs(document):
            nodes = list(_text_nodes(paragraph))
            if not nodes:
                continue
            if bilingual:
                nodes = _append_translation(paragraph)
            for node in nodes:
                node.text = next(translations)
        document.save(target)
