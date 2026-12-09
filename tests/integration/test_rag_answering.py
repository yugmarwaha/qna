"""
Integration tests for the RAG auto-answer, run against the live Docker stack
(design doc 4.9).

The retry tests need no ingested content: they cover the retry endpoint's
access control and its checks before scheduling. The auto-answer tests use the
session `rag_course` (an ingested syllabus, RAG enabled with qwen2.5:1.5b): a
matched question gets a cited AI post that staff can accept, an unrelated
question gets none, and retries never add a second AI post.
"""

from __future__ import annotations

import concurrent.futures
import time

import httpx
import pytest

from .conftest import login_as_netid

# Design doc 4.9: poll every 2 s for up to 180 s; wait 60 s for "no AI post".
AI_POST_TIMEOUT = 180
NO_AI_POST_WAIT = 60


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def question_id(base_url, course_id, student_token, category_id) -> int:
    r = httpx.post(
        f"{base_url}/api/courses/{course_id}/questions",
        json={
            "title": "How many slip days do we get?",
            "body": "For the projects.",
            "category_ids": [category_id],
        },
        headers=_headers(student_token),
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _retry(base_url, course_id, question_id, token) -> httpx.Response:
    return httpx.post(
        f"{base_url}/api/courses/{course_id}/questions/{question_id}/ai-answer",
        headers=_headers(token),
    )


class TestRetryAiAnswer:
    def test_rag_disabled_gives_409(
        self, base_url, course_id, staff_token, question_id
    ):
        r = _retry(base_url, course_id, question_id, staff_token)
        assert r.status_code == 409, r.text
        assert r.json()["error"] == "CONFLICT"

    def test_rag_disabled_question_gets_no_ai_post(
        self, base_url, course_id, staff_token, question_id
    ):
        r = httpx.get(
            f"{base_url}/api/courses/{course_id}/questions/{question_id}",
            headers=_headers(staff_token),
        )
        assert r.status_code == 200, r.text
        assert all(p["author_role"] != "AI" for p in r.json()["posts"])

    def test_student_gets_403(self, base_url, course_id, student_token, question_id):
        r = _retry(base_url, course_id, question_id, student_token)
        assert r.status_code == 403, r.text

    def test_outsider_gets_404(self, base_url, admin_token, course_id, question_id):
        r = httpx.post(
            f"{base_url}/api/admin/courses",
            json={"name": "Other course", "semester": "Test"},
            headers=_headers(admin_token),
        )
        assert r.status_code == 201, r.text
        outsider = login_as_netid(base_url, admin_token, r.json()["id"], "STAFF")

        r = _retry(base_url, course_id, question_id, outsider)
        assert r.status_code == 404, r.text


# ---------------------------------------------------------------------------
# Auto-answer in a course with RAG enabled (session fixture `rag_course`)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def rag_category_id(base_url, rag_course) -> int:
    r = httpx.post(
        f"{base_url}/api/courses/{rag_course['course_id']}/categories",
        json={"name": "General", "description": "Default test category"},
        headers=_headers(rag_course["staff_token"]),
        timeout=10.0,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _ask(base_url, rag_course, category_id, title) -> int:
    r = httpx.post(
        f"{base_url}/api/courses/{rag_course['course_id']}/questions",
        json={"title": title, "body": title, "category_ids": [category_id]},
        headers=_headers(rag_course["student_token"]),
        timeout=10.0,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _ai_posts(base_url, rag_course, question_id) -> list[dict]:
    r = httpx.get(
        f"{base_url}/api/courses/{rag_course['course_id']}/questions/{question_id}",
        headers=_headers(rag_course["staff_token"]),
        timeout=10.0,
    )
    assert r.status_code == 200, r.text
    return [p for p in r.json()["posts"] if p["author_role"] == "AI"]


def _wait_for_ai_post(base_url, rag_course, question_id) -> dict:
    deadline = time.time() + AI_POST_TIMEOUT
    while True:
        posts = _ai_posts(base_url, rag_course, question_id)
        if posts:
            return posts[0]
        assert time.time() < deadline, f"No AI post after {AI_POST_TIMEOUT}s"
        time.sleep(2)


@pytest.fixture(scope="module")
def answered(base_url, rag_course, rag_category_id) -> dict:
    """A question that matches the ingested syllabus, and its AI post."""
    question_id = _ask(
        base_url, rag_course, rag_category_id, "How many slip days do we get?"
    )
    post = _wait_for_ai_post(base_url, rag_course, question_id)
    return {"question_id": question_id, "post": post}


class TestAutoAnswer:
    def test_matched_question_gets_cited_ai_answer(self, answered):
        post = answered["post"]
        assert post["kind"] == "ANSWER"
        assert post["body"].strip()
        # At most 3 citations, each with exactly these fields (design doc 4.1.5).
        assert 1 <= len(post["citations"]) <= 3
        for citation in post["citations"]:
            assert set(citation) == {
                "resource_type",
                "label",
                "url",
                "similarity_score",
            }
            assert citation["resource_type"] == "syllabus"
            assert citation["url"].startswith("https://example.edu/syllabus.html")

    def test_unrelated_question_gets_no_ai_post(
        self, base_url, rag_course, rag_category_id
    ):
        question_id = _ask(
            base_url, rag_course, rag_category_id, "What is the capital of France?"
        )
        time.sleep(NO_AI_POST_WAIT)
        assert _ai_posts(base_url, rag_course, question_id) == []

    def test_staff_accept_ai_answer(self, base_url, rag_course, answered):
        r = httpx.patch(
            f"{base_url}/api/courses/{rag_course['course_id']}/questions/"
            f"{answered['question_id']}/posts/{answered['post']['id']}/accept",
            json={"is_accepted": True},
            headers=_headers(rag_course["staff_token"]),
            timeout=10.0,
        )
        assert r.status_code == 200, r.text
        post = next(p for p in r.json()["posts"] if p["id"] == answered["post"]["id"])
        assert post["is_accepted"] is True

    def test_retry_with_ai_answer_gives_409(self, base_url, rag_course, answered):
        r = _retry(
            base_url,
            rag_course["course_id"],
            answered["question_id"],
            rag_course["staff_token"],
        )
        assert r.status_code == 409, r.text
        assert "already has an AI answer" in r.json()["message"]

    def test_parallel_retries_add_at_most_one_ai_post(
        self, base_url, rag_course, rag_category_id
    ):
        # Creating the question already schedules an answer, so both retries
        # race that task too. Whatever wins, the question ends with one AI post.
        question_id = _ask(
            base_url, rag_course, rag_category_id, "How many slip days do we get?"
        )
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(
                pool.map(
                    lambda _: _retry(
                        base_url,
                        rag_course["course_id"],
                        question_id,
                        rag_course["staff_token"],
                    ),
                    range(2),
                )
            )
        assert {r.status_code for r in responses} <= {202, 409}, [
            r.text for r in responses
        ]
        _wait_for_ai_post(base_url, rag_course, question_id)
        time.sleep(10)  # let a second task, if any, finish writing
        assert len(_ai_posts(base_url, rag_course, question_id)) == 1
