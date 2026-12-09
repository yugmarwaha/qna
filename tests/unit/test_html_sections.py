"""Unit tests for services/html_sections.py (design 4.6.3, 4.4.2, 4.1.4)."""

import unicodedata

from app.services.chunking import NOT_APPLICABLE, Chunk
from app.services.html_sections import fragment_anchors, split_html


def lines(unit):
    return [line.text for line in unit.lines]


def only(html):
    units = split_html(html)
    assert len(units) == 1
    return units[0]


# ---------------------------------------------------------------------------
# Removed elements
# ---------------------------------------------------------------------------


def test_removes_script_style_noscript_template():
    unit = only(
        "<body><script>var a=1</script><style>p{}</style><noscript>enable js</noscript>"
        "<template><p>tpl</p></template><p>Real text</p></body>"
    )
    assert lines(unit) == ["Real text"]


def test_removes_nav_footer_aside():
    unit = only(
        "<body><nav><p>Menu</p></nav><aside><p>Side</p></aside>"
        "<p>Body</p><footer><p>Copyright</p></footer></body>"
    )
    assert lines(unit) == ["Body"]


def test_removes_hidden_and_aria_hidden():
    unit = only(
        '<body><p hidden>secret</p><div aria-hidden="true"><p>decor</p></div>'
        '<p aria-hidden="false">shown</p><p>kept</p></body>'
    )
    assert lines(unit) == ["shown", "kept"]


def test_header_without_heading_is_removed():
    unit = only("<body><header><p>Site banner</p></header><p>Body</p></body>")
    assert lines(unit) == ["Body"]


def test_header_with_heading_stays():
    units = split_html(
        "<body><header><h1>Course Title</h1><p>Fall 2026</p></header></body>"
    )
    assert units[0].heading == "Course Title"
    assert lines(units[0]) == ["Fall 2026"]


def test_header_whose_heading_is_hidden_is_removed():
    units = split_html(
        "<body><header><h1 hidden>Title</h1><p>Banner</p></header><p>Body</p></body>"
    )
    assert units[0].heading == ""
    assert lines(units[0]) == ["Body"]


def test_comments_and_doctype_are_ignored():
    unit = only("<!DOCTYPE html><body><!-- note --><p>Text</p></body>")
    assert lines(unit) == ["Text"]


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------


def test_sections_start_at_h1_to_h4_with_heading_path():
    html = (
        "<body><h1>Syllabus</h1><p>Intro</p>"
        "<h2>Late Policy</h2><p>Be on time</p>"
        "<h3>Slip Days</h3><p>You get 3</p>"
        "<h2>Exams</h2><p>Two exams</p></body>"
    )
    units = split_html(html)
    assert [u.heading for u in units] == [
        "Syllabus",
        "Late Policy",
        "Slip Days",
        "Exams",
    ]
    assert [u.heading_path for u in units] == [
        "Syllabus",
        "Syllabus > Late Policy",
        "Syllabus > Late Policy > Slip Days",
        "Syllabus > Exams",
    ]
    assert lines(units[2]) == ["You get 3"]
    assert all(line.number == NOT_APPLICABLE for u in units for line in u.lines)


def test_section_stops_at_next_heading_of_any_level():
    units = split_html("<h2>A</h2><p>a1</p><h3>B</h3><p>b1</p>")
    assert lines(units[0]) == ["a1"]
    assert lines(units[1]) == ["b1"]


def test_skipped_levels_in_heading_path():
    units = split_html("<h1>Top</h1><h3>Deep</h3><p>x</p>")
    assert units[0].heading_path == "Top > Deep"


def test_text_before_first_heading_is_a_section_with_empty_heading():
    units = split_html("<body><p>Preamble</p><h2>Topic</h2><p>Body</p></body>")
    assert units[0].heading == ""
    assert units[0].heading_path == ""
    assert lines(units[0]) == ["Preamble"]
    assert units[1].heading == "Topic"


def test_heading_with_no_body_makes_no_unit():
    units = split_html("<h2>Empty</h2><h2>Full</h2><p>Text</p><h2>Also empty</h2>")
    assert [u.heading for u in units] == ["Full"]


def test_h5_and_h6_are_ordinary_blocks():
    unit = only("<h2>Topic</h2><h5>Small heading</h5><h6>Smaller</h6><p>Text</p>")
    assert lines(unit) == ["Small heading", "Smaller", "Text"]


def test_heading_text_is_cleaned():
    units = split_html("<h2>  Late \n  <em>Policy</em> </h2><p>x</p>")
    assert units[0].heading == "Late Policy"


def test_empty_heading_does_not_start_a_section():
    units = split_html("<h2>Real</h2><p>a</p><h3> </h3><p>b</p>")
    assert len(units) == 1
    assert lines(units[0]) == ["a", "b"]


def test_empty_page_gives_no_units():
    assert split_html("<html><body></body></html>") == []
    assert split_html("") == []


# ---------------------------------------------------------------------------
# Lines
# ---------------------------------------------------------------------------


def test_each_leaf_block_is_one_line():
    unit = only(
        "<div><p>One</p><p>Two <b>bold</b> end</p><ul><li>Item A</li><li>Item B</li></ul></div>"
    )
    assert lines(unit) == ["One", "Two bold end", "Item A", "Item B"]


def test_li_with_p_gives_one_line_from_the_p():
    unit = only("<ul><li><p>Only once</p></li></ul>")
    assert lines(unit) == ["Only once"]


def test_table_row_is_one_line_with_cells_joined_by_space():
    unit = only(
        "<table><tr><th>Week</th><th>Topic</th></tr>"
        "<tr><td>1</td><td>Intro</td></tr></table>"
    )
    assert lines(unit) == ["Week Topic", "1 Intro"]


def test_text_beside_a_block_child_is_its_own_line():
    unit = only("<div>Before<p>Inner</p>After</div>")
    assert lines(unit) == ["Before", "Inner", "After"]


def test_text_directly_in_body_and_main_is_a_line():
    assert lines(only("<body>Loose text<p>Block</p></body>")) == ["Loose text", "Block"]
    assert lines(only("<main>In main</main>")) == ["In main"]


def test_br_ends_a_line():
    unit = only("<p>First<br>Second<br/>Third</p>")
    assert lines(unit) == ["First", "Second", "Third"]


def test_whitespace_runs_collapse_and_pre_formatting_is_lost():
    unit = only("<p>a   b\n\n c</p><pre>x    y\n   z</pre>")
    assert lines(unit) == ["a b c", "x y z"]


def test_entities_are_decoded():
    unit = only("<p>Q&amp;A &lt;b&gt; &nbsp;caf&eacute;</p>")
    assert lines(unit) == ["Q&A <b> café"]


def test_text_is_nfc_normalized():
    decomposed = "café"
    unit = only(f"<p>{decomposed}</p>")
    assert lines(unit) == [unicodedata.normalize("NFC", decomposed)]
    assert lines(unit)[0] == "café"


def test_empty_lines_are_dropped():
    unit = only("<p>   </p><p>Text</p><p></p><div>&nbsp;</div>")
    assert lines(unit) == ["Text"]


def test_bytes_input_detects_charset():
    html = (
        "<html><head><meta charset='iso-8859-1'></head><body><p>café</p></body></html>"
    )
    unit = only(html.encode("iso-8859-1"))
    assert lines(unit) == ["café"]


# ---------------------------------------------------------------------------
# A realistic page
# ---------------------------------------------------------------------------

SYLLABUS = """<!DOCTYPE html>
<html><head><title>Demo Course</title><style>body{}</style><script>track()</script></head>
<body>
<header><nav><a href="/">Home</a></nav></header>
<main>
  <h1>Demo Course Syllabus</h1>
  <p>Welcome to the course.</p>
  <h2>Assessment</h2>
  <ul><li>Projects: 60%</li><li>Exams: 40%</li></ul>
  <h2>Late Policy</h2>
  <p>Each student has a bank of 3 slip days.</p>
  <h3>Slip Days</h3>
  <p>A slip day extends a deadline by 24 hours.<br>You cannot split a slip day.</p>
  <table><tr><td>Slip days</td><td>3</td></tr></table>
  <h2>Contact</h2>
</main>
<footer><p>(c) 2026</p></footer>
</body></html>"""


def test_realistic_syllabus_page():
    units = split_html(SYLLABUS)
    assert [u.heading_path for u in units] == [
        "Demo Course Syllabus",
        "Demo Course Syllabus > Assessment",
        "Demo Course Syllabus > Late Policy",
        "Demo Course Syllabus > Late Policy > Slip Days",
    ]
    assert lines(units[0]) == ["Welcome to the course."]
    assert lines(units[1]) == ["Projects: 60%", "Exams: 40%"]
    assert lines(units[2]) == ["Each student has a bank of 3 slip days."]
    assert lines(units[3]) == [
        "A slip day extends a deadline by 24 hours.",
        "You cannot split a slip day.",
        "Slip days 3",
    ]


# ---------------------------------------------------------------------------
# fragment_anchors
# ---------------------------------------------------------------------------


def chunk(body_lines, heading="H"):
    return Chunk(
        text="\n".join(([heading] if heading else []) + body_lines),
        heading=heading,
        heading_path=heading,
        body_lines=body_lines,
    )


def test_fragment_short_single_line_has_no_end():
    assert fragment_anchors(chunk(["One two three four five six"])) == (
        "One two three four five",
        "",
    )
    assert fragment_anchors(chunk(["a b c d e f g h i j"])) == ("a b c d e", "")


def test_fragment_single_long_line_has_start_and_end():
    line = "a b c d e f g h i j k"  # 11 words
    assert fragment_anchors(chunk([line])) == ("a b c d e", "g h i j k")


def test_fragment_uses_first_body_line_and_last_line():
    start, end = fragment_anchors(chunk(["one two", "middle line", "x y z p q r"]))
    assert start == "one two"
    assert end == "y z p q r"


def test_fragment_two_short_lines():
    assert fragment_anchors(chunk(["alpha", "beta"])) == ("alpha", "beta")


def test_fragment_heading_only_chunk_has_none():
    assert fragment_anchors(chunk([])) == ("", "")


def test_fragment_skips_heading_line():
    # body_lines never holds the heading, so the heading is not in the anchor
    assert fragment_anchors(chunk(["Body text here"], heading="Late Policy"))[0] == (
        "Body text here"
    )


def test_inline_tags_do_not_add_spaces():
    units = split_html("<p>Hello <b>wor</b>ld, <a href='x'>link</a>.</p>")
    assert units[0].lines[0].text == "Hello world, link."


def test_table_cells_stay_separated():
    units = split_html("<table><tr><td>Mon</td><td>Lecture</td></tr></table>")
    assert units[0].lines[0].text == "Mon Lecture"
