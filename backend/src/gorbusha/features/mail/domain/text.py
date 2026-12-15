"""Plain text of a message: from its HTML, without quoted history, cut without breaking emoji."""

import html
import re
import unicodedata
from html.parser import HTMLParser
from typing import Final

BLOCKS: Final = frozenset(
    {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "table", "hr"}
)
SKIPPED: Final = frozenset({"script", "style", "head", "title", "template"})
# Символы, после которых обрезать нельзя: соединитель ZWJ и селекторы вариантов.
JOINERS: Final = frozenset({"‍", "︎", "️"})
QUOTE_HEADER: Final = re.compile(r"^\s*(>|-{4,}|_{8,})")


class _TextCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag in SKIPPED:
            self._skip += 1
        elif tag in BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIPPED:
            self._skip = max(0, self._skip - 1)
        elif tag in BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(markup: str) -> str:
    """The readable text of an HTML body, one paragraph per line."""
    collector = _TextCollector()
    collector.feed(markup)
    collector.close()
    text = html.unescape("".join(collector.parts)).replace("\xa0", " ")
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def without_quotes(text: str) -> str:
    """The text above the quoted history: lines that start with `>` and what follows them."""
    kept: list[str] = []
    for line in text.splitlines():
        if QUOTE_HEADER.match(line):
            break
        kept.append(line)
    return "\n".join(kept).strip() or text.strip()


def cut(text: str, limit: int) -> str:
    """At most `limit` characters, never splitting an emoji sequence or a combining mark."""
    if len(text) <= limit:
        return text
    end = limit
    while end > 0 and (
        text[end] in JOINERS
        or unicodedata.combining(text[end])
        or 0x1F3FB <= ord(text[end]) <= 0x1F3FF
        or text[end - 1] in JOINERS
        or 0xE0020 <= ord(text[end]) <= 0xE007F
        or (_regional(text[end]) and _regional(text[end - 1]))
    ):
        end -= 1
    return text[:end].rstrip()


def _regional(char: str) -> bool:
    """A regional indicator: two of them make one flag."""
    return 0x1F1E6 <= ord(char) <= 0x1F1FF


def snippet_of(text: str, limit: int) -> str:
    """A one-line preview of the new part of a message."""
    return cut(" ".join(without_quotes(text).split()), limit)
