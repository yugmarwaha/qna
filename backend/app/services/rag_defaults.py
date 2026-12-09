"""Default RAG settings shared by course settings and the compare baseline."""

# Calibrated on 2026-10-22 (design doc 4.10): fewest errors on our own question set.
DEFAULT_SIMILARITY_THRESHOLD = 0.36

DEFAULT_GENERATION_MODEL = "qwen2.5:1.5b"

# T5's required guardrail, verbatim.
BASELINE_GUARDRAIL = (
    "Only use the information provided in the tagged context to answer questions. "
    "If the context does not contain enough information to answer, say so rather "
    "than guessing."
)

AI_USERNAME = "qna-assistant"
AI_DISPLAY_NAME = "QnA Assistant"
