from collections.abc import Iterator
import os
from pathlib import Path
import re
from threading import Lock
from urllib.parse import quote, unquote, urlsplit

from lxml import etree, html
from mistletoe import Document, block_token as block, span_token as span
from mistletoe.latex_token import Math
from mistletoe.markdown_renderer import LinkReferenceDefinition, MarkdownRenderer

from .markup import extract_markup, fill_markup
from .parserbase import ParserBase, translatable


# Mistletoe stores the current document and registered token classes at module scope.
_renderer_lock = Lock()
_front_matter = re.compile(r"\A---[ \t]*\n.*?\n(?:---|\.\.\.)[ \t]*(?:\n|\Z)", re.DOTALL)
_html_url = re.compile(r"""(\b(?:src|href)\s*=\s*)(["'])(.*?)\2""", re.IGNORECASE)
_inline_code = re.compile(r"<(/?)(code|script|math|style|pre|svg)\b", re.IGNORECASE)


class _Renderer(MarkdownRenderer):
    render_math = MarkdownRenderer.render_raw_text


def _blocks(token):
    if isinstance(token, (block.Heading, block.SetextHeading, block.Paragraph, block.TableCell, block.HtmlBlock)):
        yield token
        return
    if isinstance(token, block.Table):
        yield from _blocks(token.header)
    for child in token.children or ():
        yield from _blocks(child)


def _text_nodes(token):
    protected = False
    for child in token.children or ():
        if isinstance(child, span.HtmlSpan):
            match = _inline_code.match(child.content)
            if match:
                protected = not match[1] and not child.content.endswith("/>")
        elif protected:
            continue
        elif isinstance(child, span.RawText):
            if translatable(child.content):
                yield child
        elif isinstance(child, (span.Strong, span.Emphasis, span.Strikethrough, span.Link)):
            yield from _text_nodes(child)


def _html_body(token):
    try:
        return html.fragment_fromstring(token.content, create_parent="div")
    except etree.ParserError:
        # XML declarations and document type declarations have no body.
        return None


def _rebase(url: str, source_dir: Path, target_dir: Path) -> str:
    if source_dir == target_dir or url.startswith(("/", "\\")):
        return url
    parts = urlsplit(url)
    if parts.scheme or not parts.path:
        return url
    path = source_dir / unquote(parts.path)
    try:
        relative = Path(os.path.relpath(path, target_dir)).as_posix()
    except ValueError:  # Output on a different Windows drive.
        return path.as_uri() + url[len(parts.path):]
    return parts._replace(path=quote(relative, safe="/")).geturl()


def _fix_links(token, renderer, source_dir: Path, target_dir: Path) -> None:
    if isinstance(token, (span.Link, span.Image)):
        if isinstance(token, span.Link) and token.dest_type in {"shortcut", "collapsed"}:
            # Translated link text no longer matches a shortcut reference definition.
            token.label = "".join(fragment.text for fragment in renderer.make_fragments(token.children))
            token.dest_type = "full"
        attribute = "src" if isinstance(token, span.Image) else "target"
        setattr(token, attribute, _rebase(getattr(token, attribute), source_dir, target_dir))
    elif isinstance(token, LinkReferenceDefinition):
        token.dest = _rebase(token.dest, source_dir, target_dir)
    elif isinstance(token, (span.HtmlSpan, block.HtmlBlock)):
        def replace(match):
            prefix, delimiter, url = match.groups()
            return prefix + delimiter + _rebase(url, source_dir, target_dir) + delimiter

        raw = token.children[0] if isinstance(token, block.HtmlBlock) else token
        raw.content = _html_url.sub(replace, raw.content)
    if isinstance(token, block.Table):
        _fix_links(token.header, renderer, source_dir, target_dir)
    for child in token.children or ():
        _fix_links(child, renderer, source_dir, target_dir)


class MarkdownParser(ParserBase):
    def _document(self):
        text = self.content.decode("utf-8-sig").replace("\r\n", "\n")
        match = _front_matter.match(text)
        prefix = match.group() if match else ""
        return prefix, Document(text[len(prefix):])

    def _extract(self) -> Iterator[str]:
        with _renderer_lock, _Renderer(Math):
            _, document = self._document()
            for token in _blocks(document):
                if isinstance(token, block.HtmlBlock):
                    body = _html_body(token)
                    if body is not None:
                        yield from extract_markup(body)
                else:
                    for node in _text_nodes(token):
                        yield node.content

    def _write(self, target: Path, translations: Iterator[str], bilingual: bool) -> None:
        with _renderer_lock, _Renderer(Math) as renderer:
            prefix, document = self._document()
            _fix_links(document, renderer, self.source.parent, target.resolve().parent)
            for token in _blocks(document):
                if isinstance(token, block.HtmlBlock):
                    body = _html_body(token)
                    if body is None or not any(extract_markup(body)):
                        continue
                    fill_markup(body, translations, bilingual)
                    markup = html.tostring(body, encoding="unicode")
                    token.children[0].content = markup.removeprefix("<div>").removesuffix("</div>")
                    continue
                nodes = list(_text_nodes(token))
                if not nodes:
                    continue
                if bilingual:
                    original = "\n".join(renderer.span_to_lines(token.children, max_line_length=None))
                for node in nodes:
                    value = " ".join(next(translations).splitlines())
                    node.content = re.sub(r"([\\*_\[\]<>~`])", r"\\\1", value)
                if bilingual:
                    separator = "\n\n" if isinstance(token, block.Paragraph) else "<br>"
                    children = [child for child in token.children if not isinstance(child, span.Image)]
                    token.children = [span.RawText(original + separator), *children]
            output = prefix + renderer.render(document)
        encoding = "utf-8-sig" if self.content.startswith(b"\xef\xbb\xbf") else "utf-8"
        newline = "\r\n" if b"\r\n" in self.content else "\n"
        target.write_text(output, encoding=encoding, newline=newline)
