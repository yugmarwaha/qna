"""Print the top-1 similarity score of each calibration question (design 4.10).

Sends every question in eval/calibration.json to /rag/compare at threshold 0
and prints the best score. Then suggests a default threshold: between the
highest out-of-scope score and the lowest in-scope score.

Run it against a stack where the baseline profile is already ingested:

    python eval/calibrate.py <course_id> [profile]

It reuses the harness login, so HARNESS_BASE_URL and HARNESS_ADMIN_PASSWORD work
the same way. A question with no chunk above 0 prints "none" and counts as 0.
A failed call (for example a 503) is tried 3 times. If it still fails, the question prints
"FAILED" and is left out of the summary.
"""

import json
import sys
import time
from pathlib import Path

import httpx
from compare_harness import BASE_URL, EVAL_DIR, login

BASELINE_PROMPT = (
    "Only use the information provided in the tagged context to answer questions. "
    "If the context does not contain enough information to answer, say so rather "
    "than guessing."
)
GENERATION_MODEL = "qwen2.5:1.5b"
ATTEMPTS = 3
WAIT_SECONDS = 10


def top_score(
    client: httpx.Client, course_id: int, profile: str, question: str
) -> float | None:
    """Return the best score, or None if every attempt failed (for example a 503)."""
    body = {
        "question": question,
        "ingestion_profile": profile,
        "similarity_threshold": 0.0,
        "system_prompt": BASELINE_PROMPT,
        "generation_model": GENERATION_MODEL,
    }
    for attempt in range(1, ATTEMPTS + 1):
        try:
            resp = client.post(
                f"{BASE_URL}/api/courses/{course_id}/rag/compare",
                json=body,
                timeout=180,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            print(f"    attempt {attempt} of {ATTEMPTS} failed: {exc}")
            if attempt < ATTEMPTS:
                time.sleep(WAIT_SECONDS)
            continue
        chunks = resp.json().get("retrieved_chunks", [])
        return max((c["similarity_score"] for c in chunks), default=0.0)
    return None


def score_group(
    client: httpx.Client, course_id: int, profile: str, questions: list[str]
) -> list[float]:
    scores = []
    for question in questions:
        score = top_score(client, course_id, profile, question)
        if score is None:
            print(f"  FAILED  {question}")
            continue
        print(f"  {score:6.3f}  {question}" if score > 0 else f"    none  {question}")
        scores.append(score)
    return scores


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Usage: python eval/calibrate.py <course_id> [profile]")
    course_id = int(sys.argv[1])
    profile = sys.argv[2] if len(sys.argv) > 2 else "sliding-window"
    data = json.loads(Path(EVAL_DIR / "calibration.json").read_text())

    with httpx.Client() as client:
        client.headers["Authorization"] = f"Bearer {login(client)}"
        print("In scope (should score high):")
        in_scores = score_group(client, course_id, profile, data["in_scope"])
        print("Out of scope (should score low):")
        out_scores = score_group(client, course_id, profile, data["out_of_scope"])

    if not in_scores or not out_scores:
        sys.exit(
            "Too many failed calls to suggest a threshold. Check the stack and run again."
        )
    low_in, high_out = min(in_scores), max(out_scores)
    print(f"\nLowest in-scope score:   {low_in:.3f}")
    print(f"Highest out-of-scope score: {high_out:.3f}")
    if low_in > high_out:
        print(
            f"Ranges do not overlap. Suggested default threshold: {(low_in + high_out) / 2:.3f}"
        )
    else:
        print(
            "Ranges overlap. Pick the value with the fewest errors and record the overlap."
        )


if __name__ == "__main__":
    main()
