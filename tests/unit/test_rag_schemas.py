"""
Unit tests for the RAG request schemas' validation rules.

No Docker stack required.

Run with:
    cd tests/unit && pytest test_rag_schemas.py -v
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.qa import PostResponse
from app.schemas.rag import CompareRequest, ProfileCreate, SettingsIn

SLIDING = {"method": "sliding_window", "chunk_size": 180, "chunk_overlap": 30}
SEMANTIC = {
    "method": "semantic",
    "unit": "sentence",
    "similarity_threshold": 0.6,
    "max_size": 180,
    "fallback": {"chunk_size": 120, "chunk_overlap": 20},
}


def profile(**overrides) -> dict:
    data = {
        "name": "sliding-window",
        "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "chunking": {"web": SLIDING, "markdown": SLIDING, "pdf": SLIDING},
    }
    data.update(overrides)
    return data


def test_profile_accepts_both_chunker_shapes():
    p = ProfileCreate(**profile(chunking={"web": SEMANTIC, "markdown": SLIDING, "pdf": SLIDING}))
    assert p.chunking.web.method == "semantic"
    assert p.chunking.markdown.method == "sliding_window"


@pytest.mark.parametrize("name", ["Baseline", "a", "-lead", "trail-", "has space", "x" * 41])
def test_profile_name_must_be_a_valid_collection_suffix(name):
    with pytest.raises(ValidationError):
        ProfileCreate(**profile(name=name))


def test_overlap_must_be_smaller_than_chunk_size():
    # An overlap >= chunk_size would make the sliding window never advance.
    bad = {"method": "sliding_window", "chunk_size": 100, "chunk_overlap": 100}
    with pytest.raises(ValidationError):
        ProfileCreate(**profile(chunking={"web": bad, "markdown": SLIDING, "pdf": SLIDING}))


def test_chunking_needs_every_type():
    with pytest.raises(ValidationError):
        ProfileCreate(**profile(chunking={"web": SLIDING, "markdown": SLIDING}))


def test_settings_cannot_enable_without_profile():
    with pytest.raises(ValidationError):
        SettingsIn(
            enabled=True,
            active_profile_id=None,
            similarity_threshold=0.65,
            system_prompt="guardrail",
        )


def test_compare_request_rejects_extra_fields():
    # The contract is fixed: chunking/embedding choices are never per-request.
    with pytest.raises(ValidationError):
        CompareRequest(
            question="q",
            ingestion_profile="sliding-window",
            similarity_threshold=0.65,
            system_prompt="p",
            generation_model="qwen2.5:1.5b",
            embedding_model="other",
        )


def test_human_posts_serialize_with_empty_citations():
    post = PostResponse(
        id=1,
        question_id=1,
        author={"id": "u", "display_name": "Ada"},
        author_role="STUDENT",
        kind="ANSWER",
        body="b",
        is_accepted=False,
        accepted_by=None,
        accepted_at=None,
        created_at="2026-10-19T00:00:00",
    )
    assert post.citations == []
