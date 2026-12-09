from datetime import datetime, timedelta
from types import SimpleNamespace

from app.services.qa_threads import (
    MAX_WORDS,
    build_chunk,
    build_document,
    pick_answer,
)

T0 = datetime(2026, 10, 1)


def post(pid, role="STAFF", kind="ANSWER", accepted=False, minutes=0, body="answer"):
    return SimpleNamespace(
        id=pid,
        author_role=role,
        kind=kind,
        is_accepted=accepted,
        created_at=T0 + timedelta(minutes=minutes),
        body=body,
    )


def thread(posts, status="OPEN"):
    return SimpleNamespace(
        id=7, course_id=3, title="Late days?", body="How many?", status=status,
        posts=posts,
    )  # fmt: skip


def test_open_thread_without_accepted_answer_is_skipped():
    assert pick_answer(thread([post(1)])) is None


def test_closed_thread_uses_latest_staff_answer():
    t = thread(
        [post(1, minutes=1), post(2, minutes=5), post(3, "STUDENT", minutes=9)],
        "CLOSED",
    )
    assert pick_answer(t).id == 2


def test_closed_thread_with_only_student_or_ai_answers_is_skipped():
    t = thread([post(1, "STUDENT"), post(2, "AI")], "CLOSED")
    assert pick_answer(t) is None


def test_accepted_answer_wins_over_later_staff_answer():
    t = thread(
        [post(1, "STUDENT", accepted=True, minutes=1), post(2, minutes=9)], "CLOSED"
    )
    assert pick_answer(t).id == 1


def test_open_thread_with_accepted_answer_qualifies():
    assert pick_answer(thread([post(1, "STUDENT", accepted=True)])).id == 1


def test_latest_of_several_accepted_answers():
    t = thread([post(1, accepted=True, minutes=1), post(2, accepted=True, minutes=2)])
    assert pick_answer(t).id == 2


def test_unaccepted_ai_post_is_never_used_but_accepted_one_is():
    assert pick_answer(thread([post(1, "AI")], "CLOSED")) is None
    assert pick_answer(thread([post(1, "AI", accepted=True)])).id == 1


def test_followups_are_not_used():
    t = thread([post(1, kind="FOLLOWUP", accepted=True)], "CLOSED")
    assert pick_answer(t) is None


def test_chunk_fields():
    t = thread([post(1, body="Three.")], "CLOSED")
    chunk = build_chunk(t, t.posts[0], resource_id=11)
    assert chunk.id == "qa:7"
    assert chunk.embed_text == "Late days?\n\nHow many?"
    assert chunk.document == "Q: Late days?\nHow many?\n\nA: Three."
    meta = chunk.metadata
    assert meta["resource_type"] == "historical_qa"
    assert meta["course_id"] == 3 and meta["resource_id"] == 11
    assert meta["source_url"] == "/student/questions/7"
    assert meta["question_id"] == 7 and meta["title"] == "Late days?"
    assert meta["line_start"] == -1 and meta["page"] == -1
    assert all(v is not None for v in meta.values())


def test_short_document_is_not_cut():
    assert "…" not in build_document("T", "body", "answer")


def test_long_answer_is_cut_first():
    doc = build_document("T", "short body", "word " * 900)
    assert len(doc.split()) <= MAX_WORDS
    assert doc.endswith("…")
    assert "short body" in doc


def test_long_body_is_cut_after_the_answer_is_gone():
    doc = build_document("T", "word " * 900, "answer")
    assert len(doc.split()) <= MAX_WORDS
    assert "A: " in doc
