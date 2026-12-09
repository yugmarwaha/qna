"""Historical Q&A threads as chunks (design doc 4.6.5).

One qualifying thread gives exactly one chunk, with ID `qa:{question_id}`.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models.qa import Post, Question

MAX_WORDS = 600
ELLIPSIS = " …"


@dataclass
class QaChunk:
    id: str
    embed_text: str  # what is embedded: the question only
    document: str  # what is sent to the LLM: question and answer
    metadata: dict


def pick_answer(question: Question) -> Post | None:
    """The answer used for a thread, or None if the thread does not qualify.

    Qualifies: an accepted ANSWER (the latest one if there are several), or, when the
    thread is CLOSED, an ANSWER by STAFF (the latest one). Unaccepted AI posts are
    never used.
    """
    answers = [p for p in question.posts if p.kind == "ANSWER"]
    accepted = [p for p in answers if p.is_accepted]
    if accepted:
        return max(accepted, key=lambda p: (p.created_at, p.id))
    if question.status == "CLOSED":
        staff = [p for p in answers if p.author_role == "STAFF"]
        if staff:
            return max(staff, key=lambda p: (p.created_at, p.id))
    return None


def build_document(title: str, body: str, answer: str) -> str:
    """`Q: {title}\\n{body}\\n\\nA: {answer}`, at most 600 words.

    If it is longer, the answer is cut first, then the question body. A cut text ends
    with ` …`.
    """

    def render(q_body: str, a_body: str) -> str:
        return f"Q: {title}\n{q_body}\n\nA: {a_body}"

    full = render(body, answer)
    if len(full.split()) <= MAX_WORDS:
        return full

    fixed = len(f"Q: {title}\n\n\nA: ".split())
    # Reserve two words for the two possible ellipses, so the cap always holds.
    budget = max(MAX_WORDS - fixed - 2, 0)
    body_words, answer_words = body.split(), answer.split()
    answer_keep = min(len(answer_words), max(budget - len(body_words), 0))
    body_keep = min(len(body_words), budget - answer_keep)
    # Each cut word list is joined with single spaces, which is fine for the LLM.
    cut_body = " ".join(body_words[:body_keep])
    cut_answer = " ".join(answer_words[:answer_keep])
    if body_keep < len(body_words):
        cut_body += ELLIPSIS
    if answer_keep < len(answer_words):
        cut_answer += ELLIPSIS
    return render(cut_body, cut_answer)


def build_chunk(question: Question, answer: Post, resource_id: int) -> QaChunk:
    metadata = {
        "course_id": question.course_id,
        "resource_id": resource_id,
        "resource_type": "historical_qa",
        "origin": "BOARD",
        "source_url": f"/student/questions/{question.id}",
        "file_path": "",
        "commit_sha": "",
        "heading": "",
        "heading_path": "",
        "chunk_index": 0,
        "line_start": -1,
        "line_end": -1,
        "page": -1,
        "fragment_start": "",
        "fragment_end": "",
        "question_id": question.id,
        "title": question.title,
    }
    return QaChunk(
        id=f"qa:{question.id}",
        embed_text=f"{question.title}\n\n{question.body}",
        document=build_document(question.title, question.body, answer.body),
        metadata=metadata,
    )


async def select_qa_chunks(
    db: AsyncSession, course_id: int, resource_id: int
) -> list[QaChunk]:
    """Every qualifying thread of the course as a chunk, oldest thread first."""
    result = await db.scalars(
        select(Question)
        .where(Question.course_id == course_id)
        .options(selectinload(Question.posts))
        .order_by(Question.id)
    )
    chunks = []
    for question in result:
        answer = pick_answer(question)
        if answer is not None:
            chunks.append(build_chunk(question, answer, resource_id))
    return chunks
