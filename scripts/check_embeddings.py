#!/usr/bin/env python3
"""
Step 0: the pooling check (design doc 4.3.4).

Checks that Infinity embeds each model the same way sentence-transformers
does, before any gte-Qwen2 profile is ingested:

1. Reads modules.json and the Pooling config of each model on Hugging Face.
   Expects last-token pooling for gte-Qwen2 and mean pooling for MiniLM, and
   confirms that both repos still exist.
2. Embeds 10 sentences of mixed length with sentence-transformers (the
   reference) and through Infinity, as one batch (a last-token padding bug
   only shows up in batches).
3. Passes when every sentence's cosine similarity is >= 0.999 and the vector
   size is 384 (MiniLM) or 1536 (gte-Qwen2).

The gte-Qwen2 queries carry the embedding-alt profile's query_prefix in both
paths. Exit code 0 means every check passed.

The reference run needs about 7 GB of RAM for gte-Qwen2. Install its packages
in a separate virtual environment; they are not in backend/requirements.txt:
    pip install sentence-transformers torch httpx

Usage:
    python scripts/check_embeddings.py
    python scripts/check_embeddings.py --infinity-url http://infinity:7997
    python scripts/check_embeddings.py --models minilm
"""

from __future__ import annotations

import argparse
import math
import sys

import httpx

HF_BASE = "https://huggingface.co"
MIN_COSINE = 0.999

MODELS = {
    "minilm": {
        "repo": "sentence-transformers/all-MiniLM-L6-v2",
        "dim": 384,
        "pooling": "pooling_mode_mean_tokens",
        "query_prefix": "",
    },
    "gte": {
        "repo": "Alibaba-NLP/gte-Qwen2-1.5B-instruct",
        "dim": 1536,
        "pooling": "pooling_mode_lasttoken",
        # Same value as the embedding-alt profile (design doc 4.4.3)
        "query_prefix": (
            "Instruct: Given a student question about a course, "
            "retrieve passages that answer it\nQuery: "
        ),
    },
}

# (is_query, text). Lengths range from a few words to a long paragraph, so the
# batch needs padding.
SENTENCES = [
    (True, "When is the second assignment due?"),
    (True, "Can I use a late day on the final project?"),
    (True, "Why does my backend container exit right after docker compose up?"),
    (True, "How many points is the deployment worth, and what is checked?"),
    (False, "Office hours are on Tuesdays."),
    (False, "Each student gets three late days for the whole term."),
    (
        False,
        "The chat server keeps one WebSocket per client and broadcasts the "
        "first message it receives to every connected client.",
    ),
    (
        False,
        "The RAG lecture covers retrieval-augmented generation: documents are split "
        "into chunks, each chunk is embedded, and at question time the closest "
        "chunks are added to the prompt so the model can cite them.",
    ),
    (
        False,
        "Assignments are scored on correctness, code quality and tests. A "
        "submission that does not build earns no correctness points, so run the "
        "full test suite before you push. Late work loses ten percent per day "
        "unless you use a late day, and no work is accepted more than three days "
        "after the deadline. Score reviews go through the forum within "
        "one week of the score being posted, and the whole submission may be "
        "re-scored, not only the part you ask about.",
    ),
    (
        False,
        "Platformer scoring guide: movement and collision 30 points, enemies 20, "
        "scoring and lives 20, level loading 15, polish 15.",
    ),
]


def texts_for(model: dict) -> list[str]:
    """The 10 sentences, with the model's query_prefix on the queries."""
    return [
        model["query_prefix"] + text if is_query else text
        for is_query, text in SENTENCES
    ]


def pooling_path(modules: list[dict]) -> str:
    """The folder of the Pooling module in a sentence-transformers modules.json."""
    for module in modules:
        if module.get("type", "").endswith(".Pooling"):
            return module["path"]
    raise ValueError("modules.json has no Pooling module")


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def compare(
    reference: list[list[float]], infinity: list[list[float]], dim: int
) -> list[str]:
    """Return one problem per failed sentence or size; empty means pass."""
    problems = []
    if len(reference) != len(infinity):
        return [f"{len(infinity)} Infinity vectors for {len(reference)} sentences"]
    for i, (ref, inf) in enumerate(zip(reference, infinity)):
        if len(ref) != dim or len(inf) != dim:
            problems.append(
                f"sentence {i}: size {len(inf)} (Infinity) / {len(ref)} "
                f"(reference), expected {dim}"
            )
            continue
        score = cosine(ref, inf)
        if score < MIN_COSINE:
            problems.append(f"sentence {i}: cosine {score:.5f} < {MIN_COSINE}")
    return problems


def check_hub(model: dict) -> list[str]:
    """Step 1: the repo exists and its Pooling config uses the expected mode."""
    repo = model["repo"]
    with httpx.Client(follow_redirects=True, timeout=30) as client:
        response = client.get(f"{HF_BASE}/{repo}/resolve/main/modules.json")
        if response.status_code != 200:
            return [f"{repo}: modules.json returned {response.status_code}"]
        path = pooling_path(response.json())
        response = client.get(f"{HF_BASE}/{repo}/resolve/main/{path}/config.json")
        if response.status_code != 200:
            return [f"{repo}: {path}/config.json returned {response.status_code}"]
        config = response.json()
    enabled = sorted(k for k, v in config.items() if k.startswith("pooling_mode") and v)
    if enabled != [model["pooling"]]:
        return [f"{repo}: pooling modes {enabled}, expected [{model['pooling']}]"]
    print(f"  hub: {path}/config.json has {model['pooling']}")
    return []


def embed_infinity(url: str, model: dict, texts: list[str]) -> list[list[float]]:
    """Step 2, Infinity path: all texts in one request."""
    response = httpx.post(
        f"{url}/embeddings",
        json={"model": model["repo"], "input": texts},
        timeout=600,
    )
    response.raise_for_status()
    data = sorted(response.json()["data"], key=lambda d: d["index"])
    return [d["embedding"] for d in data]


def embed_reference(model: dict, texts: list[str]) -> list[list[float]]:
    """Step 2, reference path: sentence-transformers on this machine."""
    from sentence_transformers import SentenceTransformer

    encoder = SentenceTransformer(model["repo"], trust_remote_code=True, device="cpu")
    vectors = encoder.encode(texts, batch_size=len(texts))
    return [vector.tolist() for vector in vectors]


def check_model(name: str, url: str) -> list[str]:
    model = MODELS[name]
    print(f"\n== {name}: {model['repo']}")
    problems = check_hub(model)
    texts = texts_for(model)
    try:
        infinity = embed_infinity(url, model, texts)
    except httpx.HTTPError as exc:
        return problems + [f"{model['repo']}: Infinity call failed: {exc}"]
    reference = embed_reference(model, texts)
    for i, (ref, inf) in enumerate(zip(reference, infinity)):
        print(f"  sentence {i}: size {len(inf)}, cosine {cosine(ref, inf):.6f}")
    return problems + compare(reference, infinity, model["dim"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--infinity-url", default="http://localhost:7997")
    parser.add_argument(
        "--models", nargs="+", choices=sorted(MODELS), default=sorted(MODELS)
    )
    args = parser.parse_args()

    failures = {name: check_model(name, args.infinity_url) for name in args.models}

    print("\n== Result (record it in design doc section 6)")
    for name, problems in failures.items():
        status = "PASS" if not problems else "FAIL"
        print(f"  {status} {MODELS[name]['repo']}")
        for problem in problems:
            print(f"    - {problem}")
    return 1 if any(failures.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
