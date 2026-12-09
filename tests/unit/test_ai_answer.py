"""
Unit tests for ai_answer_service: the refusal rule, the backpressure cap and
citation selection (design doc 4.2.4 and 4.1.5).

No Docker stack required.

Run with:
    cd tests/unit && pytest test_ai_answer.py -v
"""

from __future__ import annotations

import pytest

from app.services import ai_answer_service
from app.services.ai_answer_service import answers_busy, citations_for, is_refusal


@pytest.mark.parametrize(
    "answer",
    [
        "The context does not contain enough information to answer this.",
        "I don’t know. The syllabus doesn't say.",
        "Sorry, I cannot answer that from the provided context.",
        "There is no information about parking in the context!",
        # A decimal or an abbreviation doesn't end the first sentence early.
        "In section 2.1 there is no information about parking.",
        "The context, e.g. the syllabus, has no information about parking.",
    ],
)
def test_short_refusals(answer):
    assert is_refusal(answer)


@pytest.mark.parametrize(
    "answer",
    [
        "Each student has three slip days for the semester.",
        # The phrase is not in the first sentence.
        "Late work loses 10% per day. Not enough information on extensions.",
        "You get 3 slip days. There is no information about extensions.",
        "You get 3.5 slip days. There is no information about extensions.",
        "Slip days: 3\nno information about extensions.",
        # 40 words or more: treated as a real answer.
        "Not enough information on extensions, but " + "the policy says more. " * 10,
    ],
)
def test_real_answers(answer):
    assert not is_refusal(answer)


def test_answers_busy_at_four_tasks(monkeypatch):
    monkeypatch.setattr(ai_answer_service, "ANSWERS_IN_FLIGHT", {1, 2, 3})
    assert not answers_busy()
    ai_answer_service.ANSWERS_IN_FLIGHT.add(4)
    assert answers_busy()


def chunk(url: str, score: float) -> dict:
    return {
        "metadata": {
            "resource_type": "syllabus",
            "origin": "UPLOAD",
            "source_url": url,
            "heading_path": "",
        },
        "similarity_score": score,
    }


def test_citations_one_per_url_at_most_three_in_score_order():
    chunks = [
        chunk("https://a", 0.91234567),
        chunk("https://a", 0.9),
        chunk("https://b", 0.8),
        chunk("https://c", 0.7),
        chunk("https://d", 0.6),
    ]

    citations = citations_for(chunks)

    assert [c["url"] for c in citations] == ["https://a", "https://b", "https://c"]
    assert citations[0] == {
        "resource_type": "syllabus",
        "label": "Syllabus",
        "url": "https://a",
        "similarity_score": 0.9123,
    }
