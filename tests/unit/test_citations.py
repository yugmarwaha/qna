"""
Unit tests for citations.build_citation: Text Fragment encoding and the GitLab
URL rules (design doc 4.1.4).

No Docker stack required.

Run with:
    cd tests/unit && pytest test_citations.py -v
"""

from __future__ import annotations

from app.config import settings
from app.services.citations import build_citation, encode_fragment

BLOB = "https://git.example.edu/course/repo/-/blob/abc123"


def meta(**fields) -> dict:
    """Chunk metadata with the not-applicable sentinels of design doc 4.1.2."""
    data = {
        "resource_type": "syllabus",
        "origin": "URL",
        "source_url": "https://course.example.edu/syllabus.html",
        "file_path": "",
        "heading_path": "",
        "line_start": -1,
        "line_end": -1,
        "page": -1,
        "fragment_start": "",
        "fragment_end": "",
        "title": "",
    }
    data.update(fields)
    return data


def test_encode_fragment_encodes_fragment_syntax_characters():
    assert encode_fragment("slip-days, late & early") == (
        "slip%2Ddays%2C%20late%20%26%20early"
    )


def test_encode_fragment_keeps_encodeuricomponent_safe_characters():
    assert encode_fragment("A_z.0!~*'()") == "A_z.0!~*'()"
    assert encode_fragment("50% off") == "50%25%20off"


def test_web_url_with_start_and_end_fragment():
    citation = build_citation(
        meta(
            heading_path="Late Policy > Slip Days",
            fragment_start="Each student has a bank",
            fragment_end="of the due date.",
        )
    )
    assert citation == {
        "resource_type": "syllabus",
        "label": "Syllabus — Late Policy > Slip Days",
        "url": "https://course.example.edu/syllabus.html"
        "#:~:text=Each%20student%20has%20a%20bank,of%20the%20due%20date.",
    }


def test_web_url_with_start_only():
    citation = build_citation(meta(resource_type="schedule", fragment_start="Week 3"))
    assert citation["url"].endswith("#:~:text=Week%203")
    assert citation["label"] == "Schedule"


def test_web_without_fragment_has_no_fragment():
    assert build_citation(meta())["url"] == "https://course.example.edu/syllabus.html"


def test_web_from_upload_has_fragment():
    uploaded = build_citation(meta(origin="UPLOAD", fragment_start="Each student"))
    assert uploaded["url"].endswith("syllabus.html#:~:text=Each%20student")


def test_markdown_on_gitlab_uses_plain_source_view():
    citation = build_citation(
        meta(
            resource_type="repo_markdown",
            source_url=f"{BLOB}/chat-server/README.md",
            file_path="chat-server/README.md",
            line_start=40,
            line_end=58,
        )
    )
    assert citation["url"] == f"{BLOB}/chat-server/README.md?plain=1#L40-58"
    assert citation["label"] == "chat-server/README.md, lines 40–58"


def test_markdown_off_gitlab_is_the_plain_url():
    url = "https://example.com/notes.md"
    citation = build_citation(
        meta(
            resource_type="repo_markdown",
            source_url=url,
            file_path="notes.md",
            line_start=1,
            line_end=5,
        )
    )
    assert citation["url"] == url


def test_pdf_on_gitlab_uses_raw_url_with_page():
    citation = build_citation(
        meta(
            resource_type="repo_pdf",
            source_url=f"{BLOB}/lecture-notes/llm-basics.pdf",
            file_path="lecture-notes/llm-basics.pdf",
            page=7,
        )
    )
    assert citation["url"] == (
        "https://git.example.edu/course/repo/-/raw/abc123/lecture-notes/llm-basics.pdf#page=7"
    )
    assert citation["label"] == "lecture-notes/llm-basics.pdf, page 7"


def test_pdf_off_gitlab_keeps_url_and_adds_page():
    citation = build_citation(
        meta(
            resource_type="repo_pdf",
            source_url="https://example.com/a.pdf",
            file_path="a.pdf",
            page=2,
        )
    )
    assert citation["url"] == "https://example.com/a.pdf#page=2"


def test_historical_qa_prefixes_frontend_url(monkeypatch):
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://qna.example.edu/")
    citation = build_citation(
        meta(
            resource_type="historical_qa",
            origin="BOARD",
            source_url="/student/questions/42",
            title="Is the midterm open book?",
            course_id=3,
        )
    )
    assert citation == {
        "resource_type": "historical_qa",
        "label": "Earlier thread: Is the midterm open book?",
        "url": "https://qna.example.edu/student/questions/42?course=3",
    }
