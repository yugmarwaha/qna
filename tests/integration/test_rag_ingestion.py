"""
Integration tests for the RAG ingestion endpoints (design doc 4.6 and 4.9), run
against the live Docker stack. They need MiniLM loaded in Infinity.

No test fetches a URL from the network: content comes from uploads built here.
"""

from __future__ import annotations

import io
import uuid
import zipfile

import httpx
import pytest

from .conftest import (
    RAG_PROFILE_CHUNKING,
    wait_for_ingestion,
)

MINILM = "sentence-transformers/all-MiniLM-L6-v2"
LOCATION = "https://example.edu/course"


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _rag(base_url: str, course_id: int) -> str:
    return f"{base_url}/api/courses/{course_id}/rag"


def _profile(base_url, course_id, token, name=None, **overrides) -> httpx.Response:
    body = {
        "name": name or f"p-{uuid.uuid4().hex[:8]}",
        "embedding_model": MINILM,
        "query_prefix": "",
        "chunking": RAG_PROFILE_CHUNKING,
    }
    body.update(overrides)
    return httpx.post(
        f"{_rag(base_url, course_id)}/profiles",
        json=body,
        headers=_h(token),
        timeout=30.0,
    )


def _new_profile(base_url, course_id, token, name=None) -> dict:
    r = _profile(base_url, course_id, token, name)
    assert r.status_code == 201, r.text
    return r.json()


def _html(text: str) -> bytes:
    return (
        f"<html><body><h1>Title</h1><h2>Part</h2><p>{text}</p></body></html>".encode()
    )


def _upload(
    base_url,
    course_id,
    token,
    *,
    filename,
    data,
    resource_type="SYLLABUS",
    location=LOCATION,
) -> httpx.Response:
    form = {"resource_type": resource_type, "display_name": "Test resource"}
    if location is not None:
        form["original_location"] = location
    return httpx.post(
        f"{_rag(base_url, course_id)}/resources/upload",
        data=form,
        files={"file": (filename, data, "application/octet-stream")},
        headers=_h(token),
        timeout=30.0,
    )


def _new_html_resource(base_url, course_id, token, text="Slip days are three.") -> dict:
    r = _upload(base_url, course_id, token, filename="s.html", data=_html(text))
    assert r.status_code == 201, r.text
    return r.json()


def _zip_bytes(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buf.getvalue()


def _sync(base_url, course_id, token, resource_id, profile_ids) -> httpx.Response:
    return httpx.post(
        f"{_rag(base_url, course_id)}/resources/{resource_id}/sync",
        json={"profile_ids": profile_ids},
        headers=_h(token),
        timeout=10.0,
    )


def _compare(base_url, course_id, token, profile_name, question) -> dict:
    r = httpx.post(
        f"{_rag(base_url, course_id)}/compare",
        json={
            "question": question,
            "ingestion_profile": profile_name,
            "similarity_threshold": 0.0,
            "system_prompt": "Only use the information provided in the tagged context.",
            "generation_model": "qwen2.5:1.5b",
        },
        headers=_h(token),
        timeout=200.0,
    )
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------

_ENDPOINTS = [
    ("GET", "/embedding-models", None),
    ("GET", "/profiles", None),
    ("POST", "/profiles", {"name": "xx-denied"}),
    ("DELETE", "/profiles/1", None),
    ("GET", "/resources", None),
    ("POST", "/resources", {"resource_type": "SYLLABUS", "url": "https://a.edu/x"}),
    ("DELETE", "/resources/1", None),
    ("POST", "/resources/1/sync", {"profile_ids": [1]}),
    ("POST", "/qa-history/sync", {"profile_ids": [1]}),
    ("GET", "/settings", None),
    ("PUT", "/settings", {"enabled": False}),
]
_IDS = [f"{m} {p}" for m, p, _ in _ENDPOINTS]


class TestAccess:
    @pytest.mark.parametrize(("method", "path", "body"), _ENDPOINTS, ids=_IDS)
    def test_student_gets_403(self, base_url, rag_course, method, path, body):
        r = httpx.request(
            method,
            _rag(base_url, rag_course["course_id"]) + path,
            json=body,
            headers=_h(rag_course["student_token"]),
            timeout=10.0,
        )
        assert r.status_code == 403, r.text

    @pytest.mark.parametrize(("method", "path", "body"), _ENDPOINTS, ids=_IDS)
    def test_outsider_gets_404(self, base_url, rag_course, method, path, body):
        r = httpx.request(
            method,
            _rag(base_url, rag_course["course_id"]) + path,
            json=body,
            headers=_h(rag_course["outsider_token"]),
            timeout=10.0,
        )
        assert r.status_code == 404, r.text

    def test_staff_of_another_course_cannot_use_a_resource_or_profile_id(
        self, base_url, rag_course
    ):
        # The outsider is staff of another course. The IDs belong to rag_course,
        # so the lookup that includes the course in the path gets 404.
        other = rag_course["outsider_token"]
        r = httpx.get(f"{base_url}/api/courses/mine", headers=_h(other))
        other_course = r.json()[0]["id"]
        r = _sync(base_url, other_course, other, rag_course["resource_id"], [1])
        assert r.status_code == 404, r.text
        r = httpx.delete(
            f"{_rag(base_url, other_course)}/profiles/{rag_course['profile_id']}",
            headers=_h(other),
        )
        assert r.status_code == 404, r.text

    def test_unauthenticated_gets_401(self, base_url, rag_course):
        r = httpx.get(f"{_rag(base_url, rag_course['course_id'])}/profiles")
        assert r.status_code in (401, 403), r.text


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------


class TestProfiles:
    def test_create_and_list(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        created = _new_profile(base_url, cid, tok)
        assert created["embedding_model"] == MINILM
        listed = httpx.get(f"{_rag(base_url, cid)}/profiles", headers=_h(tok)).json()
        assert created["id"] in [p["id"] for p in listed]

    def test_duplicate_name_gets_409(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        r = _profile(base_url, cid, tok, name=rag_course["profile_name"])
        assert r.status_code == 409, r.text

    @pytest.mark.parametrize(
        "overrides",
        [
            {"name": "Bad Name!"},
            {"embedding_model": "no/such-model"},
            {"chunking": {"web": RAG_PROFILE_CHUNKING["web"]}},
            {
                "chunking": {
                    **RAG_PROFILE_CHUNKING,
                    "web": {
                        "method": "sliding_window",
                        "chunk_size": 50,
                        "chunk_overlap": 50,
                    },
                }
            },
            {
                "chunking": {
                    **RAG_PROFILE_CHUNKING,
                    "web": {
                        "method": "sliding_window",
                        "chunk_size": 5,
                        "chunk_overlap": 0,
                    },
                }
            },
            {"chunking": {**RAG_PROFILE_CHUNKING, "extra": 1}},
        ],
        ids=[
            "bad-name",
            "unknown-model",
            "missing-types",
            "overlap-not-below-size",
            "size-too-small",
            "unknown-key",
        ],
    )
    def test_invalid_profile_gets_422(self, base_url, rag_course, overrides):
        r = _profile(
            base_url, rag_course["course_id"], rag_course["staff_token"], **overrides
        )
        assert r.status_code == 422, r.text

    def test_delete_profile(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        r = httpx.delete(
            f"{_rag(base_url, cid)}/profiles/{profile['id']}",
            headers=_h(tok),
            timeout=30.0,
        )
        assert r.status_code == 204, r.text
        listed = httpx.get(f"{_rag(base_url, cid)}/profiles", headers=_h(tok)).json()
        assert profile["id"] not in [p["id"] for p in listed]

    def test_delete_active_profile_gets_409(self, base_url, rag_course):
        r = httpx.delete(
            f"{_rag(base_url, rag_course['course_id'])}/profiles/{rag_course['profile_id']}",
            headers=_h(rag_course["staff_token"]),
        )
        assert r.status_code == 409, r.text

    def test_delete_profile_during_ingestion_gets_409(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        resource = _slow_zip_resource(base_url, cid, tok)
        assert (
            _sync(base_url, cid, tok, resource["id"], [profile["id"]]).status_code
            == 202
        )
        r = httpx.delete(
            f"{_rag(base_url, cid)}/profiles/{profile['id']}", headers=_h(tok)
        )
        assert r.status_code == 409, r.text
        wait_for_ingestion(base_url, cid, tok, resource["id"], [profile["id"]])

    def test_embedding_models_lists_minilm(self, base_url, rag_course):
        r = httpx.get(
            f"{_rag(base_url, rag_course['course_id'])}/embedding-models",
            headers=_h(rag_course["staff_token"]),
            timeout=15.0,
        )
        assert r.status_code == 200, r.text
        assert MINILM in r.json()["models"]


# ---------------------------------------------------------------------------
# Resources: create and upload
# ---------------------------------------------------------------------------


class TestResourceCreate:
    @pytest.mark.parametrize(
        "url",
        [
            "http://chromadb:8000/",
            "http://127.0.0.1/",
            "https://chromadb/",
            "https://user:pass@example.com/x",
            "ftp://example.com/x",
            "javascript:alert(1)",
            "not a url",
        ],
    )
    def test_unsafe_or_non_http_url_gets_422(self, base_url, rag_course, url):
        r = httpx.post(
            f"{_rag(base_url, rag_course['course_id'])}/resources",
            json={"resource_type": "SYLLABUS", "url": url, "display_name": "x"},
            headers=_h(rag_course["staff_token"]),
            timeout=15.0,
        )
        assert r.status_code == 422, r.text

    def test_other_host_repository_gets_422(self, base_url, rag_course):
        r = httpx.post(
            f"{_rag(base_url, rag_course['course_id'])}/resources",
            json={
                "resource_type": "REPOSITORY",
                "url": "https://github.com/a/b",
                "display_name": "x",
            },
            headers=_h(rag_course["staff_token"]),
            timeout=15.0,
        )
        assert r.status_code == 422, r.text

    def test_historical_qa_type_is_rejected(self, base_url, rag_course):
        r = httpx.post(
            f"{_rag(base_url, rag_course['course_id'])}/resources",
            json={
                "resource_type": "HISTORICAL_QA",
                "url": "https://example.com/x",
                "display_name": "x",
            },
            headers=_h(rag_course["staff_token"]),
            timeout=15.0,
        )
        assert r.status_code == 422, r.text


class TestUpload:
    def test_missing_original_location_gets_422(self, base_url, rag_course):
        r = _upload(
            base_url,
            rag_course["course_id"],
            rag_course["staff_token"],
            filename="s.html",
            data=_html("x"),
            location=None,
        )
        assert r.status_code == 422, r.text

    @pytest.mark.parametrize(
        "location", ["javascript:alert(1)", "ftp://x/y", "no scheme"]
    )
    def test_non_http_original_location_gets_422(self, base_url, rag_course, location):
        r = _upload(
            base_url,
            rag_course["course_id"],
            rag_course["staff_token"],
            filename="s.html",
            data=_html("x"),
            location=location,
        )
        assert r.status_code == 422, r.text

    @pytest.mark.parametrize(
        ("resource_type", "filename"),
        [("SYLLABUS", "s.pdf"), ("SYLLABUS", "s.zip"), ("REPOSITORY", "r.html")],
    )
    def test_wrong_file_type_gets_422(
        self, base_url, rag_course, resource_type, filename
    ):
        r = _upload(
            base_url,
            rag_course["course_id"],
            rag_course["staff_token"],
            filename=filename,
            data=b"data",
            resource_type=resource_type,
        )
        assert r.status_code == 422, r.text

    def test_upload_response_shape(self, base_url, rag_course):
        resource = _new_html_resource(
            base_url, rag_course["course_id"], rag_course["staff_token"]
        )
        assert resource["origin"] == "UPLOAD"
        assert resource["original_location"] == LOCATION
        assert resource["ingestions"] == []


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------


def _slow_zip_resource(base_url, course_id, token) -> dict:
    """A zip with enough text that an ingestion takes a few seconds."""
    words = " ".join(f"word{i}" for i in range(400))
    files = {f"docs/file{i}.md": f"# Part {i}\n\n{words}\n" for i in range(40)}
    r = _upload(
        base_url,
        course_id,
        token,
        filename="repo.zip",
        data=_zip_bytes(files),
        resource_type="REPOSITORY",
    )
    assert r.status_code == 201, r.text
    return r.json()


class TestSync:
    def test_the_session_syllabus_was_ingested(self, base_url, rag_course):
        r = httpx.get(
            f"{_rag(base_url, rag_course['course_id'])}/resources",
            headers=_h(rag_course["staff_token"]),
        )
        resource = next(x for x in r.json() if x["id"] == rag_course["resource_id"])
        row = resource["ingestions"][0]
        assert row["status"] == "SUCCEEDED"
        assert row["chunk_count"] > 0
        assert row["profile_name"] == rag_course["profile_name"]

    def test_second_profile_gets_its_own_collection(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        second = _new_profile(base_url, cid, tok)
        resource = _new_html_resource(base_url, cid, tok, "Office hours are on Friday.")
        first_id = rag_course["profile_id"]

        assert _sync(base_url, cid, tok, resource["id"], [first_id]).status_code == 202
        rows = wait_for_ingestion(base_url, cid, tok, resource["id"], [first_id])
        first_count = rows[first_id]["chunk_count"]
        assert rows[first_id]["status"] == "SUCCEEDED" and first_count > 0

        assert (
            _sync(base_url, cid, tok, resource["id"], [second["id"]]).status_code == 202
        )
        rows = wait_for_ingestion(base_url, cid, tok, resource["id"], [second["id"]])
        assert rows[second["id"]]["status"] == "SUCCEEDED"
        assert rows[second["id"]]["chunk_count"] > 0
        # The first profile's row is unchanged.
        assert rows[first_id]["chunk_count"] == first_count
        assert rows[first_id]["status"] == "SUCCEEDED"

    def test_resync_replaces_chunks_without_doubling(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        resource = _new_html_resource(
            base_url, cid, tok, "Quizzes happen every second week."
        )
        pid, rid = profile["id"], resource["id"]

        counts = []
        for _ in range(2):
            assert _sync(base_url, cid, tok, rid, [pid]).status_code == 202
            rows = wait_for_ingestion(base_url, cid, tok, rid, [pid])
            assert rows[pid]["status"] == "SUCCEEDED", rows[pid]
            counts.append(rows[pid]["chunk_count"])
        assert counts[0] == counts[1] > 0

        # The collection holds each chunk once: no repeated text in the results.
        result = _compare(base_url, cid, tok, profile["name"], "How often are quizzes?")
        texts = [c["text"] for c in result["retrieved_chunks"]]
        assert len(texts) == len(set(texts))

    def test_second_sync_while_pending_gets_409(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        resource = _slow_zip_resource(base_url, cid, tok)
        rid, pid = resource["id"], profile["id"]

        r = _sync(base_url, cid, tok, rid, [pid])
        assert r.status_code == 202, r.text
        assert r.json()[0]["status"] == "PENDING"
        assert _sync(base_url, cid, tok, rid, [pid]).status_code == 409
        wait_for_ingestion(base_url, cid, tok, rid, [pid])

    def test_delete_resource_during_sync_gets_409(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        resource = _slow_zip_resource(base_url, cid, tok)
        rid, pid = resource["id"], profile["id"]

        assert _sync(base_url, cid, tok, rid, [pid]).status_code == 202
        r = httpx.delete(f"{_rag(base_url, cid)}/resources/{rid}", headers=_h(tok))
        assert r.status_code == 409, r.text
        wait_for_ingestion(base_url, cid, tok, rid, [pid])

    def test_sync_validation(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        rid, pid = rag_course["resource_id"], rag_course["profile_id"]
        assert _sync(base_url, cid, tok, rid, []).status_code == 422
        assert _sync(base_url, cid, tok, rid, [pid, pid]).status_code == 422
        assert _sync(base_url, cid, tok, rid, [999999999]).status_code == 404
        assert _sync(base_url, cid, tok, 999999999, [pid]).status_code == 404

    def test_zip_repository_is_ingested(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        data = _zip_bytes(
            {
                "proj/README.md": "# Project\n\nBuild the chat server with rooms.\n",
                "proj/notes.txt": "ignored",
            }
        )
        r = _upload(
            base_url,
            cid,
            tok,
            filename="repo.zip",
            data=data,
            resource_type="REPOSITORY",
            location="https://git.example.edu/g/r/-/blob/main",
        )
        assert r.status_code == 201, r.text
        rid = r.json()["id"]
        assert _sync(base_url, cid, tok, rid, [profile["id"]]).status_code == 202
        rows = wait_for_ingestion(base_url, cid, tok, rid, [profile["id"]])
        assert rows[profile["id"]]["status"] == "SUCCEEDED", rows[profile["id"]]
        assert rows[profile["id"]]["chunk_count"] > 0

    def test_zip_with_parent_path_entry_is_rejected(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        data = _zip_bytes(
            {"../evil.md": "# Evil\n\nescape\n", "ok.md": "# Ok\n\nfine\n"}
        )
        r = _upload(
            base_url,
            cid,
            tok,
            filename="repo.zip",
            data=data,
            resource_type="REPOSITORY",
        )
        rid = r.json()["id"]
        assert _sync(base_url, cid, tok, rid, [profile["id"]]).status_code == 202
        rows = wait_for_ingestion(base_url, cid, tok, rid, [profile["id"]])
        assert rows[profile["id"]]["status"] == "FAILED"
        assert rows[profile["id"]]["error"]

    def test_failed_ingestion_shows_a_safe_error(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        r = _upload(
            base_url,
            cid,
            tok,
            filename="repo.zip",
            data=b"this is not a zip",
            resource_type="REPOSITORY",
        )
        rid = r.json()["id"]
        assert _sync(base_url, cid, tok, rid, [profile["id"]]).status_code == 202
        rows = wait_for_ingestion(base_url, cid, tok, rid, [profile["id"]])
        row = rows[profile["id"]]
        assert row["status"] == "FAILED"
        assert row["error"] and len(row["error"]) <= 500
        assert "oauth2:" not in row["error"]

    def test_html_without_text_fails_with_no_text_found(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        r = _upload(
            base_url,
            cid,
            tok,
            filename="s.html",
            data=b"<html><body><script>var x = 1;</script></body></html>",
        )
        rid = r.json()["id"]
        assert _sync(base_url, cid, tok, rid, [profile["id"]]).status_code == 202
        row = wait_for_ingestion(base_url, cid, tok, rid, [profile["id"]])[
            profile["id"]
        ]
        assert row["status"] == "FAILED"
        assert "No text found" in row["error"]

    def test_delete_resource_removes_its_chunks(self, base_url, rag_course):
        cid, tok = rag_course["course_id"], rag_course["staff_token"]
        profile = _new_profile(base_url, cid, tok)
        marker = "Zebra crossings appear on the final exam."
        resource = _new_html_resource(base_url, cid, tok, marker)
        rid, pid = resource["id"], profile["id"]
        assert _sync(base_url, cid, tok, rid, [pid]).status_code == 202
        wait_for_ingestion(base_url, cid, tok, rid, [pid])

        before = _compare(base_url, cid, tok, profile["name"], "zebra crossings exam")
        assert any(marker in c["text"] for c in before["retrieved_chunks"])

        r = httpx.delete(
            f"{_rag(base_url, cid)}/resources/{rid}", headers=_h(tok), timeout=30.0
        )
        assert r.status_code == 204, r.text
        # The profile's only resource is gone, so its collection is empty and compare
        # answers 409 (design 4.5).
        r = httpx.post(
            f"{_rag(base_url, cid)}/compare",
            json={
                "question": "zebra crossings exam",
                "ingestion_profile": profile["name"],
                "similarity_threshold": 0.0,
                "system_prompt": "Only use the information provided in the tagged context.",
                "generation_model": "qwen2.5:1.5b",
            },
            headers=_h(tok),
            timeout=30.0,
        )
        assert r.status_code == 409, r.text
        listed = httpx.get(f"{_rag(base_url, cid)}/resources", headers=_h(tok)).json()
        assert rid not in [x["id"] for x in listed]


# ---------------------------------------------------------------------------
# Historical Q&A
# ---------------------------------------------------------------------------


class TestQaHistory:
    def _ask(self, base_url, course_id, student_token, category_id, title) -> int:
        r = httpx.post(
            f"{base_url}/api/courses/{course_id}/questions",
            json={
                "title": title,
                "body": f"{title} Details here.",
                "category_ids": [category_id],
            },
            headers=_h(student_token),
        )
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def test_accepted_thread_is_ingested_and_open_thread_is_skipped(
        self, base_url, course_id, student_token, staff_token, category_id
    ):
        profile = _new_profile(base_url, course_id, staff_token)
        answered = self._ask(
            base_url, course_id, student_token, category_id, "How do slip days work?"
        )
        self._ask(
            base_url,
            course_id,
            student_token,
            category_id,
            "Where is the lecture hall?",
        )

        r = httpx.post(
            f"{base_url}/api/courses/{course_id}/questions/{answered}/posts",
            json={"kind": "ANSWER", "body": "You get three slip days per semester."},
            headers=_h(staff_token),
        )
        assert r.status_code == 201, r.text
        post_id = next(p["id"] for p in r.json()["posts"] if p["kind"] == "ANSWER")
        r = httpx.patch(
            f"{base_url}/api/courses/{course_id}/questions/{answered}/posts/{post_id}/accept",
            json={"is_accepted": True},
            headers=_h(staff_token),
        )
        assert r.status_code == 200, r.text

        r = httpx.post(
            f"{_rag(base_url, course_id)}/qa-history/sync",
            json={"profile_ids": [profile["id"]]},
            headers=_h(staff_token),
            timeout=10.0,
        )
        assert r.status_code == 202, r.text

        listed = httpx.get(
            f"{_rag(base_url, course_id)}/resources", headers=_h(staff_token)
        )
        qa = next(x for x in listed.json() if x["resource_type"] == "HISTORICAL_QA")
        assert qa["origin"] == "BOARD"
        rows = wait_for_ingestion(
            base_url, course_id, staff_token, qa["id"], [profile["id"]]
        )
        assert rows[profile["id"]]["status"] == "SUCCEEDED", rows[profile["id"]]
        assert rows[profile["id"]]["chunk_count"] == 1

    def test_course_with_no_qualifying_thread_ends_with_zero_chunks(
        self, base_url, course_id, student_token, staff_token, category_id
    ):
        profile = _new_profile(base_url, course_id, staff_token)
        self._ask(base_url, course_id, student_token, category_id, "Anyone there?")
        r = httpx.post(
            f"{_rag(base_url, course_id)}/qa-history/sync",
            json={"profile_ids": [profile["id"]]},
            headers=_h(staff_token),
            timeout=10.0,
        )
        assert r.status_code == 202, r.text
        listed = httpx.get(
            f"{_rag(base_url, course_id)}/resources", headers=_h(staff_token)
        )
        qa = next(x for x in listed.json() if x["resource_type"] == "HISTORICAL_QA")
        rows = wait_for_ingestion(
            base_url, course_id, staff_token, qa["id"], [profile["id"]]
        )
        assert rows[profile["id"]]["status"] == "SUCCEEDED"
        assert rows[profile["id"]]["chunk_count"] == 0


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def _settings_body(**overrides) -> dict:
    body = {
        "enabled": False,
        "active_profile_id": None,
        "similarity_threshold": 0.5,
        "system_prompt": "Only use the information provided in the tagged context.",
        "generation_model": "qwen2.5:1.5b",
    }
    body.update(overrides)
    return body


class TestSettings:
    def test_defaults_when_no_row_exists(self, base_url, course_id, staff_token):
        r = httpx.get(f"{_rag(base_url, course_id)}/settings", headers=_h(staff_token))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["enabled"] is False
        assert body["active_profile_id"] is None
        assert 0 <= body["similarity_threshold"] <= 1
        assert body["system_prompt"] and body["generation_model"]

    def test_put_then_get_round_trips(self, base_url, course_id, staff_token):
        profile = _new_profile(base_url, course_id, staff_token)
        body = _settings_body(
            enabled=True, active_profile_id=profile["id"], similarity_threshold=0.7
        )
        r = httpx.put(
            f"{_rag(base_url, course_id)}/settings",
            json=body,
            headers=_h(staff_token),
            timeout=30.0,
        )
        assert r.status_code == 200, r.text
        assert r.json() == body
        got = httpx.get(
            f"{_rag(base_url, course_id)}/settings", headers=_h(staff_token)
        )
        assert got.json() == body

    @pytest.mark.parametrize(
        "overrides",
        [
            {"enabled": True, "active_profile_id": None},
            {"similarity_threshold": 1.5},
            {"system_prompt": ""},
            {"generation_model": "no-such-model:1b"},
            {"active_profile_id": 999999999},
        ],
        ids=[
            "enabled-without-profile",
            "threshold-above-1",
            "empty-prompt",
            "unknown-model",
            "unknown-profile",
        ],
    )
    def test_invalid_settings_get_422(
        self, base_url, course_id, staff_token, overrides
    ):
        r = httpx.put(
            f"{_rag(base_url, course_id)}/settings",
            json=_settings_body(**overrides),
            headers=_h(staff_token),
            timeout=30.0,
        )
        assert r.status_code == 422, r.text

    def test_profile_from_another_course_gets_422(
        self, base_url, admin_token, course_id, staff_token, rag_course
    ):
        r = httpx.put(
            f"{_rag(base_url, course_id)}/settings",
            json=_settings_body(
                enabled=True, active_profile_id=rag_course["profile_id"]
            ),
            headers=_h(staff_token),
            timeout=30.0,
        )
        assert r.status_code == 422, r.text
