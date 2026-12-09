"""Build citation links from ChromaDB chunk metadata (design doc 4.1.4).

Links are built at answer time, not stored at ingestion, so a change to the link
format doesn't need a re-ingest. Ingestion stores the Text Fragment anchors
(`fragment_start`, `fragment_end`) as plain words; this module encodes them.
"""

from __future__ import annotations

from urllib.parse import quote

from ..config import settings

BLOB = "/-/blob/"
RAW = "/-/raw/"

WEB_LABELS = {"syllabus": "Syllabus", "schedule": "Schedule"}


def encode_fragment(text: str) -> str:
    """Percent-encode like JavaScript's encodeURIComponent, plus `-`.

    `-`, `,` and `&` have a meaning in Text Fragment syntax. `quote` already
    encodes `,` and `&`, but it never encodes `-`.
    """
    return quote(text, safe="!~*'()").replace("-", "%2D")


def _web_url(meta: dict) -> str:
    url = meta["source_url"]
    start = meta.get("fragment_start", "")
    if not start:
        return url
    fragment = encode_fragment(start)
    end = meta.get("fragment_end", "")
    if end:
        fragment += "," + encode_fragment(end)
    return f"{url}#:~:text={fragment}"


def _markdown_url(meta: dict) -> str:
    url = meta["source_url"]
    start, end = meta.get("line_start", -1), meta.get("line_end", -1)
    # GitLab renders markdown; #L anchors only work in the plain source view.
    if BLOB in url and start >= 1 and end >= 1:
        return f"{url}?plain=1#L{start}-{end}"
    return url


def _pdf_url(meta: dict) -> str:
    # The raw URL opens the browser's PDF viewer, which supports #page=.
    url = meta["source_url"].replace(BLOB, RAW, 1)
    page = meta.get("page", -1)
    return f"{url}#page={page}" if page >= 1 else url


def build_citation(meta: dict) -> dict:
    """Return `{"resource_type", "label", "url"}` for one chunk's metadata."""
    resource_type = meta["resource_type"]

    if resource_type in WEB_LABELS:
        label = WEB_LABELS[resource_type]
        if meta.get("heading_path"):
            label += f" — {meta['heading_path']}"
        url = _web_url(meta)
    elif resource_type == "repo_markdown":
        label = f"{meta['file_path']}, lines {meta['line_start']}–{meta['line_end']}"
        url = _markdown_url(meta)
    elif resource_type == "repo_pdf":
        label = f"{meta['file_path']}, page {meta['page']}"
        url = _pdf_url(meta)
    elif resource_type == "historical_qa":
        label = f"Earlier thread: {meta['title']}"
        # The course in the link makes a new tab open the right course.
        url = (
            settings.FRONTEND_URL.rstrip("/")
            + meta["source_url"]
            + f"?course={meta['course_id']}"
        )
    else:
        raise ValueError(f"Unknown resource_type {resource_type!r}")

    return {"resource_type": resource_type, "label": label, "url": url}
