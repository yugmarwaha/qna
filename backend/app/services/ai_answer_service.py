"""The auto-answer task (design doc 4.2.4).

After a student posts a question, `answer_question_task` runs the RAG pipeline
with the course's live settings and, on a match that isn't a refusal, adds one
AI answer post with citations. It runs as a FastAPI BackgroundTasks task.
"""

from __future__ import annotations

import re

import structlog
from fastapi import BackgroundTasks
from sqlalchemy import select

from ..common.exceptions import ConflictError
from ..database import AsyncSessionLocal
from ..models.qa import Question
from ..models.rag import CourseRagSettings, IngestionProfile
from . import qa_service
from .citations import build_citation
from .rag_pipeline import run_pipeline

logger = structlog.get_logger()

MAX_CITATIONS = 3
# The same cap as the /rag/compare question.
MAX_QUERY_CHARS = 2000

# Question IDs with an answer task scheduled or running. In-process, so it only
# works with one uvicorn worker (design doc 4.8). The row lock in
# qa_service.create_ai_post still allows only one AI post if two tasks run.
ANSWERS_IN_FLIGHT: set[int] = set()
# Ollama serves one chat at a time (OLLAMA_NUM_PARALLEL=1) and the 150 s chat
# timeout includes the wait in its queue, so keep that queue short.
MAX_ANSWERS_IN_FLIGHT = 4

REFUSAL_PHRASES = (
    "not contain enough information",
    "doesn't contain enough information",
    "not enough information",
    "cannot answer",
    "can't answer",
    "i don't know",
    "no information",
)
REFUSAL_MAX_WORDS = 40
# A sentence ends at a newline, or at `.`, `!` or `?` followed by whitespace and
# a character that isn't lowercase, or by the end of the text. So `3.5`,
# `e.g. the` and `section 2.1` don't end a sentence.
SENTENCE_END = re.compile(r"\n|[.!?](?=\s+[^a-z\s]|\s*\Z)")


def is_refusal(answer: str) -> bool:
    """A short answer whose first sentence says it can't answer.

    `/rag/compare` never applies this rule; only the auto-answer does.
    """
    # Split before lowercasing: the split looks at capital letters.
    end = SENTENCE_END.search(answer)
    first_sentence = (answer[: end.start()] if end else answer).lower()
    first_sentence = first_sentence.replace("’", "'")
    return len(answer.split()) < REFUSAL_MAX_WORDS and any(
        phrase in first_sentence for phrase in REFUSAL_PHRASES
    )


def citations_for(chunks: list[dict]) -> list[dict]:
    """At most 3 citations, one per distinct url, in the chunks' score order."""
    citations: list[dict] = []
    seen_urls: set[str] = set()
    for chunk in chunks:
        citation = build_citation(chunk["metadata"])
        if citation["url"] in seen_urls:
            continue
        seen_urls.add(citation["url"])
        citations.append(
            {**citation, "similarity_score": round(chunk["similarity_score"], 4)}
        )
        if len(citations) == MAX_CITATIONS:
            break
    return citations


def answers_busy() -> bool:
    """True when the backpressure cap is reached (design doc 4.2.4)."""
    return len(ANSWERS_IN_FLIGHT) >= MAX_ANSWERS_IN_FLIGHT


def schedule_answer(
    background_tasks: BackgroundTasks, course_id: int, question_id: int
) -> None:
    """Mark the question in flight, then schedule the task (in the same request)."""
    ANSWERS_IN_FLIGHT.add(question_id)
    background_tasks.add_task(answer_question_task, course_id, question_id)


async def answer_question_task(course_id: int, question_id: int) -> None:
    """Never raises: every failure is logged as ai_answer_failed."""
    log = logger.bind(course_id=course_id, question_id=question_id)
    try:
        # No session stays open during embedding or generation.
        async with AsyncSessionLocal() as db:
            rag_settings = await db.get(CourseRagSettings, course_id)
            if (
                rag_settings is None
                or not rag_settings.enabled
                or rag_settings.active_profile_id is None
            ):
                log.info("ai_answer_skipped", reason="disabled")
                return
            profile = await db.get(IngestionProfile, rag_settings.active_profile_id)
            result = await db.execute(
                select(Question.title, Question.body).where(
                    Question.id == question_id, Question.course_id == course_id
                )
            )
            row = result.one_or_none()
            if profile is None or row is None:
                log.info("ai_answer_skipped", reason="missing")
                return

        try:
            result = await run_pipeline(
                course_id,
                profile,
                f"{row.title}\n\n{row.body}"[:MAX_QUERY_CHARS],
                rag_settings.similarity_threshold,
                rag_settings.system_prompt,
                rag_settings.generation_model,
            )
        except ConflictError:
            log.info(
                "ai_answer_skipped", reason="empty_collection", profile=profile.name
            )
            return
        top_score = result.top_score
        if not result.matched:
            log.info("ai_answer_no_match", top_score=top_score, profile=profile.name)
            return
        if is_refusal(result.answer or ""):
            log.info(
                "ai_answer_skipped_refusal", top_score=top_score, answer=result.answer
            )
            return

        async with AsyncSessionLocal() as db:
            # create_ai_post must be the first statement in this transaction.
            post = await qa_service.create_ai_post(
                db, course_id, question_id, result.answer, citations_for(result.chunks)
            )
            await db.commit()
        if post is not None:
            log.info("ai_answer_posted", post_id=post.id, top_score=top_score)
    except Exception as exc:
        log.error("ai_answer_failed", error=repr(exc), exc_info=exc)
    finally:
        ANSWERS_IN_FLIGHT.discard(question_id)
