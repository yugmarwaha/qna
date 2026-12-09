"""HTML normalization and the web-page splitter (design doc 4.6.3 and 4.4.2).

`split_html` turns a web page into section units (one `h1`-`h4` heading and the lines under
it). It aims for text close to what a browser renders, so that Text Fragment anchors match.
`chunking.chunk_unit` then chunks each unit. Web lines have no source line number.
"""

from __future__ import annotations

import re
import unicodedata

from bs4 import BeautifulSoup, Tag
from bs4.element import NavigableString, PreformattedString

from .chunking import NOT_APPLICABLE, Chunk, SourceLine, Unit

_REMOVED_TAGS = (
    "head",
    "script",
    "style",
    "noscript",
    "template",
    "nav",
    "footer",
    "aside",
)
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4}
# Each of these gives a line when it holds text directly. `h5` and `h6` are ordinary blocks.
_BLOCKS = frozenset(
    {
        "p",
        "li",
        "dd",
        "dt",
        "tr",
        "pre",
        "blockquote",
        "div",
        "section",
        "article",
        "figcaption",
        "summary",
        "caption",
        "h5",
        "h6",
    }
)
_INLINE = frozenset(
    {
        "a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "del", "dfn", "em",
        "font", "i", "ins", "kbd", "mark", "q", "s", "samp", "small", "span",
        "strong", "sub", "sup", "time", "u", "var",
    }
)  # fmt: skip
_WHITESPACE = re.compile(r"\s+")
_FRAGMENT_WORDS = 5


def _clean(text: str) -> str:
    """Collapse whitespace runs to one space, apply NFC, and trim."""
    return unicodedata.normalize("NFC", _WHITESPACE.sub(" ", text)).strip()


def _remove_hidden(soup: BeautifulSoup) -> None:
    for tag in soup.find_all(_REMOVED_TAGS):
        tag.decompose()
    for tag in soup.find_all(True):
        if tag.decomposed:
            continue
        if tag.has_attr("hidden") or str(tag.get("aria-hidden", "")).lower() == "true":
            tag.decompose()
    # A `header` that holds the page title (`h1`-`h4`) stays. Run this last, so a heading
    # inside a removed element doesn't count.
    for tag in soup.find_all("header"):
        if not tag.decomposed and tag.find(list(_HEADINGS)) is None:
            tag.decompose()


class _Builder:
    def __init__(self) -> None:
        self.units: list[Unit] = []
        self._stack: list[tuple[int, str]] = []
        self._current = Unit(lines=[])
        self._pieces: list[str] = []  # text of the line being built

    def add_text(self, text: str) -> None:
        # Keep the text as it is: inline tags like `wor<b>ld</b>` must not gain a space.
        # `_clean` collapses whitespace when the line ends.
        if text:
            self._pieces.append(text)

    def add_space(self) -> None:
        self._pieces.append(" ")

    def end_line(self) -> None:
        line = _clean("".join(self._pieces))
        self._pieces = []
        if line:
            self._current.lines.append(SourceLine(line, NOT_APPLICABLE))

    def _close(self) -> None:
        # A unit with no body line makes no chunk (design 4.4.2), so it is not kept.
        if self._current.lines:
            self.units.append(self._current)

    def start_section(self, level: int, title: str) -> None:
        self.end_line()
        self._close()
        while self._stack and self._stack[-1][0] >= level:
            self._stack.pop()
        self._stack.append((level, title))
        self._current = Unit(
            lines=[],
            heading=title,
            heading_path=" > ".join(t for _, t in self._stack),
        )

    def finish(self) -> list[Unit]:
        self.end_line()
        self._close()
        return self.units


def _walk(node: Tag, builder: _Builder) -> None:
    for child in node.children:
        if isinstance(child, PreformattedString):  # comment, doctype, CDATA
            continue
        if isinstance(child, NavigableString):
            builder.add_text(str(child))
        elif not isinstance(child, Tag):
            continue
        elif child.name == "br":
            builder.end_line()
        elif child.name in _HEADINGS:
            title = _clean(child.get_text(" ", strip=True))
            if title:
                builder.start_section(_HEADINGS[child.name], title)
        elif child.name in _BLOCKS:
            builder.end_line()
            _walk(child, builder)
            builder.end_line()
        elif child.name in _INLINE:  # its text joins the line around it
            _walk(child, builder)
        else:  # another container (td, th, ul, ...): its text is set apart by spaces
            builder.add_space()
            _walk(child, builder)
            builder.add_space()


def split_html(data: bytes | str) -> list[Unit]:
    """Split an HTML page into section units. Bytes are decoded by BeautifulSoup."""
    soup = BeautifulSoup(data, "html.parser")
    _remove_hidden(soup)
    builder = _Builder()
    _walk(soup, builder)
    return builder.finish()


def fragment_anchors(chunk: Chunk) -> tuple[str, str]:
    """Plain-word Text Fragment anchors `(fragment_start, fragment_end)` (design 4.1.4).

    Anchors never cross a line. `fragment_start` is the first 5 words of the first body
    line. `fragment_end` is the last 5 words of the last line, or "" when the chunk has one
    body line of 10 words or fewer. A chunk with no body line has no fragment.
    """
    lines = chunk.body_lines
    if not lines:
        return "", ""
    first = lines[0].split()
    start = " ".join(first[:_FRAGMENT_WORDS])
    if len(lines) == 1 and len(first) <= 2 * _FRAGMENT_WORDS:
        return start, ""
    end = " ".join(lines[-1].split()[-_FRAGMENT_WORDS:])
    return start, end
