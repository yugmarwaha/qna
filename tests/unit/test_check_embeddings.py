"""
Unit tests for scripts/check_embeddings.py: the Pooling module lookup, the
query prefix and the pass/fail comparison (design doc 4.3.4).

No Docker stack, network or sentence-transformers required.

Run with:
    cd tests/unit && pytest test_check_embeddings.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from check_embeddings import (  # noqa: E402
    MODELS,
    SENTENCES,
    compare,
    cosine,
    pooling_path,
    texts_for,
)


def test_pooling_path_finds_pooling_module():
    modules = [
        {
            "idx": 0,
            "name": "0",
            "path": "",
            "type": "sentence_transformers.models.Transformer",
        },
        {
            "idx": 1,
            "name": "1",
            "path": "1_Pooling",
            "type": "sentence_transformers.models.Pooling",
        },
        {
            "idx": 2,
            "name": "2",
            "path": "2_Normalize",
            "type": "sentence_transformers.models.Normalize",
        },
    ]
    assert pooling_path(modules) == "1_Pooling"


def test_pooling_path_without_pooling_module_raises():
    with pytest.raises(ValueError):
        pooling_path([{"path": "", "type": "sentence_transformers.models.Transformer"}])


def test_gte_queries_get_prefix_and_passages_do_not():
    texts = texts_for(MODELS["gte"])
    prefix = MODELS["gte"]["query_prefix"]
    for (is_query, text), sent in zip(SENTENCES, texts):
        assert sent == (prefix + text if is_query else text)


def test_minilm_texts_are_unchanged():
    assert texts_for(MODELS["minilm"]) == [text for _, text in SENTENCES]


def test_sentences_mix_queries_and_lengths():
    assert len(SENTENCES) == 10
    assert any(q for q, _ in SENTENCES) and not all(q for q, _ in SENTENCES)
    lengths = [len(text.split()) for _, text in SENTENCES]
    assert max(lengths) > 5 * min(lengths)


def test_cosine():
    assert cosine([1.0, 0.0], [2.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_compare_passes_on_identical_vectors():
    vectors = [[1.0, 2.0, 3.0], [0.5, -1.0, 2.0]]
    assert compare(vectors, [list(v) for v in vectors], dim=3) == []


def test_compare_fails_on_low_cosine():
    problems = compare([[1.0, 0.0, 0.0]], [[0.9, 0.1, 0.0]], dim=3)
    assert len(problems) == 1 and "cosine" in problems[0]


def test_compare_fails_on_wrong_size():
    problems = compare([[1.0, 0.0]], [[1.0, 0.0]], dim=3)
    assert len(problems) == 1 and "expected 3" in problems[0]


def test_compare_fails_on_missing_vectors():
    assert compare([[1.0], [1.0]], [[1.0]], dim=1) != []
