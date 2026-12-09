"""
Integration tests for POST /courses/{course_id}/rag/compare, run against the
live Docker stack (design doc 4.5 and 4.9).

The access and validation tests need no profile and no ingested content. The
tests that need an ingested profile use the session `rag_course`: the response
contract, an unknown model, no board writes, and an unrelated question.
"""

from __future__ import annotations

import httpx
import pytest

from .conftest import login_as_netid


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _body(**overrides) -> dict:
    body = {
        "question": "How many slip days do we get?",
        "ingestion_profile": "sliding-window",
        "similarity_threshold": 0.5,
        "system_prompt": "Only use the information provided in the tagged context.",
        "generation_model": "qwen2.5:1.5b",
    }
    body.update(overrides)
    return body


def _compare(base_url, course_id, token, body) -> httpx.Response:
    return httpx.post(
        f"{base_url}/api/courses/{course_id}/rag/compare",
        json=body,
        headers=_headers(token),
    )


class TestCompareAccess:
    def test_student_gets_403(self, base_url, course_id, student_token):
        r = _compare(base_url, course_id, student_token, _body())
        assert r.status_code == 403, r.text

    def test_outsider_gets_404(self, base_url, admin_token, course_id):
        r = httpx.post(
            f"{base_url}/api/admin/courses",
            json={"name": "Other course", "semester": "Test"},
            headers=_headers(admin_token),
        )
        assert r.status_code == 201, r.text
        outsider = login_as_netid(base_url, admin_token, r.json()["id"], "STAFF")

        r = _compare(base_url, course_id, outsider, _body())
        assert r.status_code == 404, r.text


class TestCompareValidation:
    @pytest.mark.parametrize(
        "body",
        [
            _body(extra_field=1),
            _body(similarity_threshold=1.5),
            _body(question=""),
            _body(question="x" * 2001),
            {k: v for k, v in _body().items() if k != "generation_model"},
        ],
        ids=[
            "extra-field",
            "threshold-above-1",
            "empty-question",
            "long-question",
            "missing-field",
        ],
    )
    def test_invalid_body_gets_422(self, base_url, course_id, staff_token, body):
        r = _compare(base_url, course_id, staff_token, body)
        assert r.status_code == 422, r.text
        assert r.json()["error"] == "VALIDATION_ERROR"

    def test_unknown_profile_gets_404(self, base_url, course_id, staff_token):
        r = _compare(
            base_url, course_id, staff_token, _body(ingestion_profile="no-such-profile")
        )
        assert r.status_code == 404, r.text
        assert r.json()["error"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# Compare against an ingested profile (session fixture `rag_course`)
# ---------------------------------------------------------------------------

# Generation can take a while on CPU.
COMPARE_TIMEOUT = 180


def _rag_compare(base_url, rag_course, **overrides) -> httpx.Response:
    return httpx.post(
        f"{base_url}/api/courses/{rag_course['course_id']}/rag/compare",
        json=_body(ingestion_profile=rag_course["profile_name"], **overrides),
        headers=_headers(rag_course["staff_token"]),
        timeout=COMPARE_TIMEOUT,
    )


def _board_counts(base_url, rag_course) -> tuple[int, int]:
    """(questions, posts) in the course."""
    r = httpx.get(
        f"{base_url}/api/courses/{rag_course['course_id']}/questions",
        headers=_headers(rag_course["staff_token"]),
        timeout=10.0,
    )
    assert r.status_code == 200, r.text
    questions = r.json()
    return len(questions), sum(q["post_count"] for q in questions)


class TestCompareWithProfile:
    def test_matched_response_has_the_contract(self, base_url, rag_course):
        r = _rag_compare(base_url, rag_course)
        assert r.status_code == 200, r.text
        data = r.json()
        assert set(data) == {"matched", "retrieved_chunks", "answer", "metrics"}
        assert data["matched"] is True
        assert isinstance(data["answer"], str) and data["answer"].strip()
        assert data["retrieved_chunks"]
        for chunk in data["retrieved_chunks"]:
            assert set(chunk) == {
                "resource_type",
                "source_url",
                "similarity_score",
                "text",
            }
            # Lowercase in the metadata and the response (design doc 4.1.1).
            assert chunk["resource_type"] == "syllabus"
            assert isinstance(chunk["source_url"], str)
            assert isinstance(chunk["text"], str)
            assert 0.5 <= chunk["similarity_score"] <= 1.0
        assert set(data["metrics"]) == {
            "embedding_time_ms",
            "retrieval_time_ms",
            "generation_time_ms",
            "cpu_percent",
        }
        assert all(isinstance(v, (int, float)) for v in data["metrics"].values())
        assert data["metrics"]["generation_time_ms"] > 0

    def test_compare_writes_nothing_to_the_board(self, base_url, rag_course):
        before = _board_counts(base_url, rag_course)
        assert _rag_compare(base_url, rag_course).status_code == 200
        assert (
            _rag_compare(
                base_url, rag_course, question="What is the capital of France?"
            ).status_code
            == 200
        )
        assert _board_counts(base_url, rag_course) == before

    def test_unknown_model_gets_422(self, base_url, rag_course):
        r = _rag_compare(base_url, rag_course, generation_model="no-such-model:1b")
        assert r.status_code == 422, r.text
        assert r.json()["error"] == "MODEL_NOT_AVAILABLE"

    def test_unrelated_question_does_not_match(self, base_url, rag_course):
        # 0.99, not 1.0: a question that repeats an ingested Q&A thread word for
        # word can score 1.0 (design doc 4.9).
        r = _rag_compare(
            base_url,
            rag_course,
            question="What is the capital of France?",
            similarity_threshold=0.99,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["matched"] is False
        assert data["answer"] is None
        assert data["retrieved_chunks"] == []
        assert data["metrics"]["generation_time_ms"] == 0
