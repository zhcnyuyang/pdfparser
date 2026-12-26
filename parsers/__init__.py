from pathlib import Path

from .docxparse import DocxParser
from .epubparse import EpubParser
from .mdparse import MarkdownParser
from .parserbase import ParserBase


def parser_for(source: Path) -> ParserBase:
    source = Path(source)
    parser = {".md": MarkdownParser, ".docx": DocxParser, ".epub": EpubParser}.get(source.suffix.lower())
    if parser is None:
        raise ValueError(f"不支持翻译此文件格式：{source.suffix}")
    return parser(source)
