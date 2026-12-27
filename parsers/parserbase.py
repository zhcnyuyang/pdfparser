from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path


def translatable(text: str | None) -> bool:
    return bool(text and any(char.isalpha() for char in text))


class ParserBase(ABC):
    def __init__(self, source: Path):
        self.source = Path(source).resolve()
        # Keep the same input throughout a long translation, even if it is moved or edited.
        self.content = self.source.read_bytes()
        self._originals: list[str] | None = None

    def extract(self) -> list[str]:
        if self._originals is None:
            self._originals = list(self._extract())
        return [text.strip() for text in self._originals]

    def write(self, target: Path, translations: list[str], bilingual: bool) -> None:
        if self._originals is None:
            raise RuntimeError("请先提取文档内容。")
        if len(translations) != len(self._originals):
            raise ValueError("译文数量与原文片段数量不匹配。")
        if any(not text.strip() for text in translations):
            raise ValueError("文档含有空译文。")
        texts = (
            original.replace(original.strip(), translated.strip(), 1)
            for original, translated in zip(self._originals, translations, strict=True)
        )
        self._write(Path(target), texts, bilingual)

    @abstractmethod
    def _extract(self) -> Iterator[str]:
        """Yield plain text in reading order, including surrounding whitespace."""

    @abstractmethod
    def _write(self, target: Path, translations: Iterator[str], bilingual: bool) -> None:
        """Insert the translated segments into a fresh copy of the source structure."""
