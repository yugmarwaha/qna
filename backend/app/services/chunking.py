"""Chunking for RAG ingestion (design doc 4.4.2).

Two steps:

1. A *structural split* turns a source into units: one markdown section, one
   web section, or one PDF page. It is the same in every ingestion profile.
2. The profile's *fallback chunker* runs only on a unit that is larger than its
   size limit. It is either a sliding window or a semantic chunker.

Sizes count whitespace-separated words, not model tokens. Blank lines are
dropped, but each kept line remembers its source line number, so a chunk can
report a precise `line_start` and `line_end`.

The web-page splitter (HTML normalization) lives in a separate module. It
builds `Unit` objects, which this module then chunks.
"""

from __future__ import annotations

import math
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

# An embedding function for the semantic chunker: texts in, vectors out, same order.
EmbedFn = Callable[[list[str]], Awaitable[list[list[float]]]]

NOT_APPLICABLE = -1

_ATX_HEADING = re.compile(r"^ {0,3}(#{1,4})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(```|~~~)")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class SourceLine:
    """One non-blank line of a unit. `number` is the 1-based source line, or -1."""

    text: str
    number: int = NOT_APPLICABLE


@dataclass
class Unit:
    """A structural unit: a heading (optional) and the lines under it."""

    lines: list[SourceLine]
    heading: str = ""
    heading_path: str = ""
    heading_number: int = NOT_APPLICABLE
    page: int = NOT_APPLICABLE

    @property
    def word_count(self) -> int:
        """Words in the body. The heading is not counted (design 4.4.2)."""
        return sum(len(line.text.split()) for line in self.lines)


@dataclass
class Chunk:
    """A final chunk, before embedding. `chunk_index` is assigned by the caller."""

    text: str
    heading: str
    heading_path: str
    body_lines: list[str]
    line_start: int = NOT_APPLICABLE
    line_end: int = NOT_APPLICABLE
    page: int = NOT_APPLICABLE
    # Not part of the stored metadata; kept for tests and debugging.
    word_count: int = field(default=0, repr=False)


# ---------------------------------------------------------------------------
# Structural splitters
# ---------------------------------------------------------------------------


def split_markdown(text: str) -> list[Unit]:
    """Split markdown into sections at ATX headings (`#` to `####`).

    A section is a heading and its lines, up to the next heading of any level.
    Text before the first heading is its own section with an empty heading.
    Headings inside fenced code blocks do not count. Setext headings
    (`===` or `---` underlines) are plain text.
    """
    units: list[Unit] = []
    stack: list[tuple[int, str]] = []  # (level, heading text) above the current section
    current = Unit(lines=[])
    in_fence = False
    fence_marker = ""

    def close() -> None:
        # A unit with no body line makes no chunk (design 4.4.2), so it is not kept.
        if current.lines:
            units.append(current)

    # Split on \n only. str.splitlines() also splits on form feed and U+2028, which would
    # shift the line numbers GitLab shows (design 4.4.2).
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    for number, raw in enumerate(normalized.split("\n"), start=1):
        fence = _FENCE.match(raw)
        if fence:
            marker = fence.group(1)
            if not in_fence:
                in_fence, fence_marker = True, marker
            elif marker == fence_marker:
                in_fence = False

        heading = None if in_fence or fence else _ATX_HEADING.match(raw)
        if heading:
            close()
            level, title = len(heading.group(1)), heading.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            current = Unit(
                lines=[],
                heading=title,
                heading_path=" > ".join(t for _, t in stack),
                heading_number=number,
            )
            continue

        if raw.strip():
            current.lines.append(SourceLine(raw.strip(), number))

    close()
    return units


def page_unit(page_number: int, text: str) -> Unit:
    """One PDF page is one unit. Page numbers are 1-based."""
    lines = [SourceLine(line.strip()) for line in text.split("\n") if line.strip()]
    return Unit(lines=lines, page=page_number)


# ---------------------------------------------------------------------------
# Building chunks
# ---------------------------------------------------------------------------


def _pieces_to_lines(pieces: list[tuple[str, int, int]]) -> list[tuple[str, int]]:
    """Join text pieces into lines.

    A piece is `(text, line_index, source_number)`. Pieces from the same unit
    line join with a space. Different unit lines stay on different lines.
    """
    lines: list[tuple[str, int]] = []
    last_index: int | None = None
    for text, line_index, number in pieces:
        if line_index == last_index:
            prev_text, prev_number = lines[-1]
            lines[-1] = (f"{prev_text} {text}", prev_number)
        else:
            lines.append((text, number))
        last_index = line_index
    return lines


def _make_chunk(unit: Unit, pieces: list[tuple[str, int, int]], whole: bool) -> Chunk:
    lines = _pieces_to_lines(pieces)
    body = [text for text, _ in lines]
    text = "\n".join(([unit.heading] if unit.heading else []) + body)

    numbers = [n for _, n in lines if n != NOT_APPLICABLE]
    line_start = min(numbers) if numbers else NOT_APPLICABLE
    line_end = max(numbers) if numbers else NOT_APPLICABLE
    # A chunk that is a whole section keeps its heading line in its range.
    if whole and unit.heading_number != NOT_APPLICABLE and numbers:
        line_start = min(line_start, unit.heading_number)

    return Chunk(
        text=text,
        heading=unit.heading,
        heading_path=unit.heading_path,
        body_lines=body,
        line_start=line_start,
        line_end=line_end,
        page=unit.page,
        word_count=sum(len(t.split()) for t in body),
    )


def _unit_pieces(unit: Unit) -> list[tuple[str, int, int]]:
    return [(line.text, index, line.number) for index, line in enumerate(unit.lines)]


def whole_unit_chunk(unit: Unit) -> Chunk:
    """The unit as one chunk (no fallback needed)."""
    return _make_chunk(unit, _unit_pieces(unit), whole=True)


def _word_pieces(pieces: list[tuple[str, int, int]]) -> list[tuple[str, int, int]]:
    """Break pieces into single-word pieces that keep their line identity."""
    return [
        (word, index, number) for text, index, number in pieces for word in text.split()
    ]


def _windows(
    words: list[tuple[str, int, int]], chunk_size: int, chunk_overlap: int
) -> list[list[tuple[str, int, int]]]:
    if chunk_size <= 0 or not 0 <= chunk_overlap < chunk_size:
        raise ValueError(
            "chunk_size must be positive and 0 <= chunk_overlap < chunk_size"
        )
    step = chunk_size - chunk_overlap
    windows = []
    start = 0
    while start < len(words):
        end = min(start + chunk_size, len(words))
        windows.append(words[start:end])
        if end == len(words):
            break
        start += step
    return windows


def sliding_window_chunks(
    unit: Unit, chunk_size: int, chunk_overlap: int
) -> list[Chunk]:
    """Split a unit into windows of `chunk_size` words.

    Each window starts `chunk_size - chunk_overlap` words after the one before.
    A unit that fits in one window is returned whole. Every chunk starts with the
    unit's heading, which is not counted toward `chunk_size`.
    """
    if unit.word_count <= chunk_size:
        return [whole_unit_chunk(unit)]
    words = _word_pieces(_unit_pieces(unit))
    return [
        _make_chunk(unit, w, whole=False)
        for w in _windows(words, chunk_size, chunk_overlap)
    ]


# ---------------------------------------------------------------------------
# Semantic chunker
# ---------------------------------------------------------------------------


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _sentence_pieces(unit: Unit) -> list[tuple[str, int, int]]:
    """Split each line into sentences. Every line break is also a split point."""
    pieces = []
    for index, line in enumerate(unit.lines):
        for sentence in _SENTENCE_END.split(line.text):
            if sentence.strip():
                pieces.append((sentence.strip(), index, line.number))
    return pieces


async def semantic_chunks(
    unit: Unit,
    embed: EmbedFn,
    *,
    similarity_threshold: float,
    max_size: int,
    fallback_size: int,
    fallback_overlap: int,
) -> list[Chunk]:
    """Merge neighboring sentences while their similarity stays high.

    A span grows only by the similarity rule and is never cut at `max_size`.
    A span of more than `max_size` words is then split with a sliding window
    (`fallback_size` and `fallback_overlap`). A span at or under `max_size`
    stays whole.
    """
    if unit.word_count <= max_size:
        return [whole_unit_chunk(unit)]

    sentences = _sentence_pieces(unit)
    vectors = await embed([text for text, _, _ in sentences])
    if len(vectors) != len(sentences):
        raise ValueError("embed returned a different number of vectors than texts")

    spans: list[list[tuple[str, int, int]]] = [[sentences[0]]]
    for i in range(1, len(sentences)):
        if _cosine(vectors[i - 1], vectors[i]) >= similarity_threshold:
            spans[-1].append(sentences[i])
        else:
            spans.append([sentences[i]])

    chunks: list[Chunk] = []
    for span in spans:
        words = _word_pieces(span)
        if len(words) <= max_size:
            chunks.append(_make_chunk(unit, span, whole=False))
        else:
            chunks.extend(
                _make_chunk(unit, w, whole=False)
                for w in _windows(words, fallback_size, fallback_overlap)
            )
    return chunks


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def chunk_unit(
    unit: Unit, config: dict, embed: EmbedFn | None = None
) -> list[Chunk]:
    """Apply one profile entry (`chunking["web" | "markdown" | "pdf"]`) to a unit.

    `config` has one of the shapes in design 4.4.1:
    `{"method": "sliding_window", "chunk_size": 180, "chunk_overlap": 30}` or
    `{"method": "semantic", "similarity_threshold": 0.6, "max_size": 180,
      "fallback": {"chunk_size": 120, "chunk_overlap": 20}}`.
    """
    if not unit.lines:
        return []  # a heading with nothing under it, or an empty page
    method = config.get("method")
    if method == "sliding_window":
        return sliding_window_chunks(
            unit, config["chunk_size"], config["chunk_overlap"]
        )
    if method == "semantic":
        if embed is None:
            raise ValueError("The semantic chunker needs an embed function")
        return await semantic_chunks(
            unit,
            embed,
            similarity_threshold=config["similarity_threshold"],
            max_size=config["max_size"],
            fallback_size=config["fallback"]["chunk_size"],
            fallback_overlap=config["fallback"]["chunk_overlap"],
        )
    raise ValueError(f"Unknown chunking method: {method!r}")
