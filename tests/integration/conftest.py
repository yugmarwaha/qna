"""
Session-level fixtures for the QnA integration test suite.

Stack lifecycle
---------------
The `docker_stack` fixture detects whether the stack is already running
(by calling /api/health). If it is, nothing is started or stopped — the
dev stack is used as-is. If it is not, `docker compose up -d --build` is
run from the repo root and `docker compose down` is called on teardown.

Test isolation
--------------
Every test gets a freshly-created course (via the `course_id` fixture), so
category-name collisions and question lists don't leak between tests.
Courses have no DELETE endpoint, so they're left as inert records — same
convention as the rest of this course's projects.
"""
from __future__ import annotations

import logging
import pathlib
import subprocess
import time
import uuid

import httpx
import pytest

logger = logging.getLogger(__name__)

_REPO_ROOT = pathlib.Path(__file__).parent.parent.parent


# ---------------------------------------------------------------------------
# pytest options
# ---------------------------------------------------------------------------


def pytest_addoption(parser):
    parser.addoption(
        "--base-url",
        default="http://localhost:8000",
        help="Backend base URL (default: http://localhost:8000)",
    )


@pytest.fixture(scope="session")
def base_url(request) -> str:
    return request.config.getoption("--base-url").rstrip("/")


# ---------------------------------------------------------------------------
# Docker stack lifecycle
# ---------------------------------------------------------------------------


def _is_healthy(url: str) -> bool:
    try:
        r = httpx.get(f"{url}/api/health", timeout=3.0)
        return r.status_code == 200
    except Exception:
        return False


def _wait_healthy(url: str, timeout: int = 120) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _is_healthy(url):
            return
        time.sleep(2)
    raise RuntimeError(
        f"Stack at {url} did not become healthy within {timeout}s. "
        "Check `docker compose logs backend`."
    )


@pytest.fixture(scope="session")
def docker_stack(base_url: str):
    already_running = _is_healthy(base_url)

    if not already_running:
        logger.info("Stack not detected — running docker compose up --build")
        subprocess.run(["docker", "compose", "up", "-d", "--build"], check=True, cwd=_REPO_ROOT)
        logger.info("Waiting for stack to become healthy…")
        _wait_healthy(base_url)
        logger.info("Stack is healthy")

    yield

    if not already_running:
        logger.info("Tearing down stack started by this session")
        subprocess.run(["docker", "compose", "down"], check=True, cwd=_REPO_ROOT)


# ---------------------------------------------------------------------------
# Admin token (session-scoped — one login for the whole session)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def admin_token(docker_stack, base_url: str) -> str:
    """Log in as the bootstrap admin. Credentials come from .env / environment."""
    import os

    env_path = _REPO_ROOT / ".env"
    env_vars: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env_vars[k.strip()] = v.strip()

    username = env_vars.get("ADMIN_USERNAME") or os.environ.get("ADMIN_USERNAME", "admin")
    password = env_vars.get("ADMIN_PASSWORD") or os.environ.get("ADMIN_PASSWORD", "change_me_admin")

    r = httpx.post(
        f"{base_url}/api/auth/login",
        json={"username": username, "password": password},
        timeout=10.0,
    )
    assert r.status_code == 200, (
        f"Admin login failed ({r.status_code}): {r.text}\n"
        f"Set ADMIN_USERNAME / ADMIN_PASSWORD in .env or environment."
    )
    token = r.json().get("access_token")
    assert token, "Login response missing access_token"
    return token


def admin_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Dev-only netid login helper — mints a distinct STUDENT or STAFF identity
# and grants it course access, using the same dev fallback the frontend uses.
# ---------------------------------------------------------------------------


def login_as_netid(base_url: str, admin_token: str, course_id: int, role: str) -> str:
    netid = f"test-{role.lower()}-{uuid.uuid4().hex[:8]}"

    r = httpx.post(f"{base_url}/api/auth/login", json={"netid": netid}, timeout=10.0)
    assert r.status_code == 200, f"netid login failed: {r.text}"
    temp_token = r.json()["temp_token"]

    r = httpx.post(
        f"{base_url}/api/auth/exchange-temp",
        headers={"Authorization": f"Bearer {temp_token}"},
        timeout=10.0,
    )
    assert r.status_code == 200, f"exchange-temp failed: {r.text}"
    access_token = r.json()["access_token"]

    r = httpx.get(f"{base_url}/api/admin/users", headers=admin_headers(admin_token), timeout=10.0)
    assert r.status_code == 200
    user = next(u for u in r.json() if u["netid"] == netid)

    r = httpx.post(
        f"{base_url}/api/admin/users/{user['id']}/course-access",
        json={"course_id": course_id, "role": role},
        headers=admin_headers(admin_token),
        timeout=10.0,
    )
    assert r.status_code == 204, f"grant course-access failed: {r.text}"

    return access_token


@pytest.fixture()
def course_id(docker_stack, base_url: str, admin_token: str) -> int:
    tag = uuid.uuid4().hex[:8]
    r = httpx.post(
        f"{base_url}/api/admin/courses",
        json={"name": f"Test Course {tag}", "semester": "Test"},
        headers=admin_headers(admin_token),
        timeout=10.0,
    )
    assert r.status_code == 201, f"Create course failed: {r.text}"
    return r.json()["id"]


@pytest.fixture()
def student_token(base_url: str, admin_token: str, course_id: int) -> str:
    return login_as_netid(base_url, admin_token, course_id, "STUDENT")


@pytest.fixture()
def staff_token(base_url: str, admin_token: str, course_id: int) -> str:
    return login_as_netid(base_url, admin_token, course_id, "STAFF")


@pytest.fixture()
def category_id(base_url: str, course_id: int, staff_token: str) -> int:
    """A default category for tests that need one to post a question but
    aren't themselves testing category behavior (every question requires
    at least one category — see QuestionCreate.category_ids)."""
    r = httpx.post(
        f"{base_url}/api/courses/{course_id}/categories",
        json={"name": "General", "description": "Default test category"},
        headers={"Authorization": f"Bearer {staff_token}"},
        timeout=10.0,
    )
    assert r.status_code == 201, f"Create category failed: {r.text}"
    return r.json()["id"]


# ---------------------------------------------------------------------------
# RAG fixture (design doc 4.9): one course with RAG fully set up, built once
# per session. It needs the live stack with qwen2.5:1.5b pulled and MiniLM
# loaded in Infinity.
# ---------------------------------------------------------------------------

RAG_SYLLABUS_HTML = """<html><body>
<h1>Demo Course Syllabus</h1><p>Welcome to the course.</p>
<h2>Late Policy</h2>
<p>Each student gets three slip days for the whole semester. A slip day extends one
assignment deadline by 24 hours. No more than one slip day may be used per assignment.</p>
<h2>Assessment</h2>
<p>Projects are worth sixty percent of the grade and the final exam is worth forty percent.</p>
</body></html>"""

RAG_PROFILE_CHUNKING = {
    "web": {"method": "sliding_window", "chunk_size": 180, "chunk_overlap": 30},
    "markdown": {"method": "sliding_window", "chunk_size": 180, "chunk_overlap": 30},
    "pdf": {"method": "sliding_window", "chunk_size": 180, "chunk_overlap": 30},
}


RAG_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def wait_for_embedding_model(
    base_url: str,
    course_id: int,
    token: str,
    model: str = RAG_EMBEDDING_MODEL,
    timeout: int = 600,
) -> None:
    """Poll until Infinity serves `model`. The backend's /api/health doesn't wait
    for Infinity, which can take many minutes to load its models (much longer
    on Apple Silicon, where the amd64 image runs under emulation)."""
    deadline = time.time() + timeout
    while True:
        try:
            r = httpx.get(
                f"{base_url}/api/courses/{course_id}/rag/embedding-models",
                headers={"Authorization": f"Bearer {token}"},
                timeout=15.0,
            )
            if r.status_code == 200 and model in r.json()["models"]:
                return
        except httpx.HTTPError:
            pass
        assert time.time() < deadline, (
            f"Infinity did not serve {model} within {timeout}s. "
            "Check `docker compose logs infinity`."
        )
        time.sleep(5)


def wait_for_ingestion(
    base_url: str,
    course_id: int,
    token: str,
    resource_id: int,
    profile_ids: list[int],
    timeout: int = 180,
) -> dict[int, dict]:
    """Poll until every given profile's ingestion row is SUCCEEDED or FAILED."""
    deadline = time.time() + timeout
    while True:
        r = httpx.get(
            f"{base_url}/api/courses/{course_id}/rag/resources",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10.0,
        )
        assert r.status_code == 200, r.text
        resource = next(x for x in r.json() if x["id"] == resource_id)
        rows = {i["profile_id"]: i for i in resource["ingestions"]}
        if all(
            pid in rows and rows[pid]["status"] in ("SUCCEEDED", "FAILED")
            for pid in profile_ids
        ):
            return rows
        assert time.time() < deadline, f"Ingestion did not finish in {timeout}s: {rows}"
        time.sleep(2)


@pytest.fixture(scope="session")
def rag_course(docker_stack, base_url: str, admin_token: str) -> dict:
    """A fresh course with a staff user, a student, an outsider (staff of another
    course), a `sliding-window` profile and one uploaded syllabus synced into it.
    RAG is enabled with qwen2.5:1.5b."""
    tag = uuid.uuid4().hex[:8]
    admin = admin_headers(admin_token)

    def make_course(name: str) -> int:
        r = httpx.post(
            f"{base_url}/api/admin/courses",
            json={"name": f"{name} {tag}", "semester": "Test"},
            headers=admin,
            timeout=10.0,
        )
        assert r.status_code == 201, r.text
        return r.json()["id"]

    cid = make_course("RAG Course")
    staff = login_as_netid(base_url, admin_token, cid, "STAFF")
    student = login_as_netid(base_url, admin_token, cid, "STUDENT")
    outsider = login_as_netid(base_url, admin_token, make_course("Other Course"), "STAFF")
    headers = {"Authorization": f"Bearer {staff}"}
    rag = f"{base_url}/api/courses/{cid}/rag"

    # Creating the profile gets 422 while Infinity doesn't serve the model yet.
    wait_for_embedding_model(base_url, cid, staff)

    r = httpx.post(
        f"{rag}/profiles",
        json={
            "name": "sliding-window",
            "embedding_model": RAG_EMBEDDING_MODEL,
            "query_prefix": "",
            "chunking": RAG_PROFILE_CHUNKING,
        },
        headers=headers,
        timeout=30.0,
    )
    assert r.status_code == 201, f"Create profile failed: {r.text}"
    profile_id = r.json()["id"]

    r = httpx.post(
        f"{rag}/resources/upload",
        data={
            "resource_type": "SYLLABUS",
            "display_name": "Syllabus",
            "original_location": "https://example.edu/syllabus.html",
        },
        files={"file": ("syllabus.html", RAG_SYLLABUS_HTML.encode(), "text/html")},
        headers=headers,
        timeout=30.0,
    )
    assert r.status_code == 201, f"Upload failed: {r.text}"
    resource_id = r.json()["id"]

    r = httpx.post(
        f"{rag}/resources/{resource_id}/sync",
        json={"profile_ids": [profile_id]},
        headers=headers,
        timeout=10.0,
    )
    assert r.status_code == 202, r.text
    rows = wait_for_ingestion(base_url, cid, staff, resource_id, [profile_id])
    assert rows[profile_id]["status"] == "SUCCEEDED", rows[profile_id]

    r = httpx.put(
        f"{rag}/settings",
        json={
            "enabled": True,
            "active_profile_id": profile_id,
            "similarity_threshold": 0.5,
            "system_prompt": "Only use the information provided in the tagged context.",
            "generation_model": "qwen2.5:1.5b",
        },
        headers=headers,
        timeout=30.0,
    )
    assert r.status_code == 200, f"Enable RAG failed: {r.text}"

    return {
        "course_id": cid,
        "staff_token": staff,
        "student_token": student,
        "outsider_token": outsider,
        "profile_id": profile_id,
        "profile_name": "sliding-window",
        "resource_id": resource_id,
    }
