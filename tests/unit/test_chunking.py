"""Unit tests for services/chunking.py (design 4.4.2)."""

import pytest

from app.services import chunking
from app.services.chunking import SourceLine, Unit


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


# ---------------------------------------------------------------------------
# split_markdown
# ---------------------------------------------------------------------------


def test_markdown_sections_and_heading_path():
    md = "\n".join(
        [
            "# Course",  # 1
            "Intro text.",  # 2
            "## Assessment",  # 3
            "Homework counts.",  # 4
            "### Late work",  # 5
            "Ten percent off.",  # 6
            "## Exams",  # 7
            "Two exams.",  # 8
        ]
    )
    units = chunking.split_markdown(md)
    assert [u.heading for u in units] == ["Course", "Assessment", "Late work", "Exams"]
    assert [u.heading_path for u in units] == [
        "Course",
        "Course > Assessment",
        "Course > Assessment > Late work",
        "Course > Exams",
    ]
    assert [u.heading_number for u in units] == [1, 3, 5, 7]
    assert units[2].lines == [SourceLine("Ten percent off.", 6)]


def test_markdown_text_before_first_heading_is_its_own_section():
    units = chunking.split_markdown("Preface line\n\n# Title\nBody")
    assert units[0].heading == ""
    assert units[0].heading_path == ""
    assert units[0].lines == [SourceLine("Preface line", 1)]
    assert units[1].heading == "Title"


def test_markdown_headings_inside_fenced_code_do_not_count():
    md = "# Real\n```bash\n# not a heading\n```\nafter\n~~~\n## also not\n~~~"
    units = chunking.split_markdown(md)
    assert [u.heading for u in units] == ["Real"]
    assert any(line.text == "# not a heading" for line in units[0].lines)


def test_markdown_setext_and_deep_headings_are_plain_text():
    md = "# Top\nSetext title\n==========\n##### too deep\n#hashtag"
    units = chunking.split_markdown(md)
    assert [u.heading for u in units] == ["Top"]
    texts = [line.text for line in units[0].lines]
    assert "Setext title" in texts and "##### too deep" in texts and "#hashtag" in texts


def test_markdown_blank_lines_are_dropped_but_numbers_stay_true():
    units = chunking.split_markdown("# A\n\n\nfirst\n\nsecond")
    assert units[0].lines == [SourceLine("first", 4), SourceLine("second", 6)]


def test_markdown_empty_input_gives_no_units():
    assert chunking.split_markdown("") == []
    assert chunking.split_markdown("\n\n") == []


def test_markdown_heading_without_body_makes_no_unit():
    assert chunking.split_markdown("# Only a heading") == []
    units = chunking.split_markdown("# Empty\n## Full\ntext")
    assert [u.heading for u in units] == ["Full"]
    assert units[0].heading_path == "Empty > Full"


def test_markdown_lines_split_on_newline_only():
    # Form feed and U+2028 must not shift GitLab's line numbers; CRLF and CR count once.
    md = "# T\r\nfirst\x0cstill first\r\nsecond\u2028same line\rthird"
    unit = chunking.split_markdown(md)[0]
    assert [(line.text, line.number) for line in unit.lines] == [
        ("first\x0cstill first", 2),
        ("second\u2028same line", 3),
        ("third", 4),
    ]


async def test_chunk_unit_empty_unit_gives_no_chunk():
    assert (
        await chunking.chunk_unit(
            Unit(lines=[], heading="H"),
            {"method": "sliding_window", "chunk_size": 20, "chunk_overlap": 5},
        )
        == []
    )
    assert chunking.page_unit(2, "  \n\n").lines == []


# ---------------------------------------------------------------------------
# page_unit
# ---------------------------------------------------------------------------


def test_page_unit_keeps_page_number_and_drops_blank_lines():
    unit = chunking.page_unit(7, "Slide title\n\n  bullet one  \nbullet two")
    assert unit.page == 7
    assert [line.text for line in unit.lines] == [
        "Slide title",
        "bullet one",
        "bullet two",
    ]
    assert all(line.number == -1 for line in unit.lines)


# ---------------------------------------------------------------------------
# Sliding window
# ---------------------------------------------------------------------------


def test_small_unit_is_one_whole_chunk_with_heading_in_line_range():
    unit = chunking.split_markdown(
        "# Slip days\nEach student has two.\nUse them wisely."
    )[0]
    chunks = chunking.sliding_window_chunks(unit, chunk_size=50, chunk_overlap=10)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.text == "Slip days\nEach student has two.\nUse them wisely."
    assert chunk.body_lines == ["Each student has two.", "Use them wisely."]
    assert (chunk.line_start, chunk.line_end) == (1, 3)
    assert chunk.heading_path == "Slip days"


def test_exact_size_unit_is_not_split():
    unit = Unit(lines=[SourceLine(words(10))])
    assert len(chunking.sliding_window_chunks(unit, 10, 2)) == 1


def test_sliding_window_sizes_and_overlap():
    unit = Unit(lines=[SourceLine(words(25))])
    chunks = chunking.sliding_window_chunks(unit, chunk_size=10, chunk_overlap=4)
    # step 6: windows start at 0, 6, 12, 18; the last one ends at word 25.
    assert [c.word_count for c in chunks] == [10, 10, 10, 7]
    assert chunks[0].text.split()[-4:] == chunks[1].text.split()[:4]
    assert chunks[-1].text.split()[-1] == "w24"


def test_sliding_window_no_overlap_covers_all_words_once():
    unit = Unit(lines=[SourceLine(words(20))])
    chunks = chunking.sliding_window_chunks(unit, chunk_size=5, chunk_overlap=0)
    assert [c.word_count for c in chunks] == [5, 5, 5, 5]
    joined = " ".join(c.text for c in chunks).split()
    assert joined == words(20).split()


def test_sliding_window_keeps_line_breaks_and_source_line_ranges():
    md = "# Doc\n" + words(6, "a") + "\n" + words(6, "b") + "\n" + words(6, "c")
    unit = chunking.split_markdown(md)[0]
    chunks = chunking.sliding_window_chunks(unit, chunk_size=8, chunk_overlap=2)
    # Every sub-chunk starts with the heading, and the heading is not counted.
    assert all(c.text.startswith("Doc\n") for c in chunks)
    assert chunks[0].body_lines == [words(6, "a"), "b0 b1"]
    assert (chunks[0].line_start, chunks[0].line_end) == (2, 3)
    assert (chunks[1].line_start, chunks[1].line_end) == (3, 4)
    assert (chunks[-1].line_start, chunks[-1].line_end) == (4, 4)
    # Sub-chunks do not include the heading line in their range.
    assert chunks[0].line_start == 2


def test_sliding_window_rejects_bad_overlap():
    unit = Unit(lines=[SourceLine(words(30))])
    with pytest.raises(ValueError):
        chunking.sliding_window_chunks(unit, chunk_size=10, chunk_overlap=10)


def test_pdf_page_chunks_keep_page_number():
    unit = chunking.page_unit(3, words(30))
    chunks = chunking.sliding_window_chunks(unit, chunk_size=12, chunk_overlap=2)
    assert len(chunks) > 1
    assert {c.page for c in chunks} == {3}
    assert all(c.line_start == -1 and c.line_end == -1 for c in chunks)


def test_unit_without_heading_has_no_heading_line():
    unit = Unit(lines=[SourceLine("just text")])
    chunk = chunking.sliding_window_chunks(unit, 10, 0)[0]
    assert chunk.text == "just text" and chunk.heading == ""


# ---------------------------------------------------------------------------
# Semantic chunker
# ---------------------------------------------------------------------------


def make_embed(vectors_by_prefix: dict[str, list[float]]):
    """Embed each text by its first word, so a test controls similarity."""

    async def embed(texts: list[str]) -> list[list[float]]:
        return [vectors_by_prefix[t.split()[0]] for t in texts]

    return embed


async def test_semantic_merges_similar_neighbors_and_splits_on_drop():
    lines = [
        SourceLine("alpha one two three four five.", 1),
        SourceLine("alpha six seven eight nine ten.", 2),
        SourceLine("beta one two three four five.", 3),
        SourceLine("beta six seven eight nine ten.", 4),
    ]
    unit = Unit(lines=lines, heading="T", heading_path="T", heading_number=0)
    embed = make_embed({"alpha": [1.0, 0.0], "beta": [0.0, 1.0]})
    chunks = await chunking.semantic_chunks(
        unit,
        embed,
        similarity_threshold=0.5,
        max_size=12,
        fallback_size=5,
        fallback_overlap=1,
    )
    assert [c.body_lines for c in chunks] == [
        ["alpha one two three four five.", "alpha six seven eight nine ten."],
        ["beta one two three four five.", "beta six seven eight nine ten."],
    ]
    assert [(c.line_start, c.line_end) for c in chunks] == [(1, 2), (3, 4)]
    assert all(c.text.startswith("T\n") for c in chunks)


async def test_semantic_span_over_max_size_is_cut_with_sliding_window():
    # Four similar sentences of 6 words each: one span of 24 words, over max_size 10.
    lines = [SourceLine(f"alpha {words(5, str(i))}.", i + 1) for i in range(4)]
    unit = Unit(lines=lines)
    embed = make_embed({"alpha": [1.0, 0.0]})
    chunks = await chunking.semantic_chunks(
        unit,
        embed,
        similarity_threshold=0.9,
        max_size=10,
        fallback_size=8,
        fallback_overlap=2,
    )
    assert len(chunks) > 1
    assert max(c.word_count for c in chunks) <= 8
    assert chunks[0].text.split()[-2:] == chunks[1].text.split()[:2]


async def test_semantic_span_at_or_under_max_size_is_not_cut():
    lines = [SourceLine("alpha a b c d e.", 1), SourceLine("alpha f g h i j.", 2)]
    unit = Unit(lines=lines)
    embed = make_embed({"alpha": [1.0, 0.0]})
    # 12 words total, max_size 12: the unit is not larger than the limit.
    chunks = await chunking.semantic_chunks(
        unit,
        embed,
        similarity_threshold=0.5,
        max_size=12,
        fallback_size=4,
        fallback_overlap=1,
    )
    assert len(chunks) == 1 and chunks[0].word_count == 12


async def test_semantic_splits_sentences_within_a_line():
    unit = Unit(
        lines=[SourceLine("alpha one two. beta three four. beta five six seven.", 5)]
    )
    embed = make_embed({"alpha": [1.0, 0.0], "beta": [0.0, 1.0]})
    chunks = await chunking.semantic_chunks(
        unit,
        embed,
        similarity_threshold=0.5,
        max_size=7,
        fallback_size=3,
        fallback_overlap=0,
    )
    # Sentences from one source line stay on one line inside a span.
    assert [c.body_lines for c in chunks] == [
        ["alpha one two."],
        ["beta three four. beta five six seven."],
    ]
    assert all(c.line_start == 5 and c.line_end == 5 for c in chunks)


async def test_semantic_rejects_wrong_vector_count():
    unit = Unit(lines=[SourceLine("one two three. four five six. seven eight nine.")])

    async def bad_embed(texts):
        return [[1.0]]

    with pytest.raises(ValueError):
        await chunking.semantic_chunks(
            unit,
            bad_embed,
            similarity_threshold=0.5,
            max_size=5,
            fallback_size=3,
            fallback_overlap=0,
        )


# ---------------------------------------------------------------------------
# chunk_unit dispatch
# ---------------------------------------------------------------------------


async def test_chunk_unit_sliding_window_config():
    unit = Unit(lines=[SourceLine(words(25))])
    config = {"method": "sliding_window", "chunk_size": 10, "chunk_overlap": 4}
    assert len(await chunking.chunk_unit(unit, config)) == 4


async def test_chunk_unit_semantic_config_needs_embed():
    unit = Unit(lines=[SourceLine(words(25))])
    config = {
        "method": "semantic",
        "unit": "sentence",
        "similarity_threshold": 0.6,
        "max_size": 10,
        "fallback": {"chunk_size": 8, "chunk_overlap": 2},
    }
    with pytest.raises(ValueError):
        await chunking.chunk_unit(unit, config)


async def test_chunk_unit_semantic_small_unit_needs_no_embedding_call():
    unit = Unit(lines=[SourceLine("short text")])
    config = {
        "method": "semantic",
        "similarity_threshold": 0.6,
        "max_size": 10,
        "fallback": {"chunk_size": 8, "chunk_overlap": 2},
    }

    async def embed(texts):
        raise AssertionError("must not embed a unit that fits")

    chunks = await chunking.chunk_unit(unit, config, embed)
    assert len(chunks) == 1


async def test_chunk_unit_rejects_unknown_method():
    with pytest.raises(ValueError):
        await chunking.chunk_unit(Unit(lines=[SourceLine("text")]), {"method": "nope"})


def test_cosine_of_zero_vector_is_zero():
    assert chunking._cosine([0.0, 0.0], [1.0, 1.0]) == 0.0
    assert chunking._cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)


def test_atx_trailing_hash_without_space_is_part_of_the_heading():
    units = chunking.split_markdown("# C#\n\nbody\n")
    assert units[0].heading == "C#"


def test_atx_closing_sequence_is_removed():
    units = chunking.split_markdown("## Title ##\n\nbody\n")
    assert units[0].heading == "Title"
