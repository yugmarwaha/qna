# `backend/app/common/`

Shared plumbing used across the backend: authentication and course-access
dependencies, the error types and handlers, logging setup, rate limiting, and
a size-capped upload reader. Nothing here is specific to one feature.

`__init__.py` is empty; import from the submodule
(`from ..common.dependencies import require_course_staff`).

## Files

| File | What it provides | Used by |
|------|------------------|---------|
| `dependencies.py` | FastAPI dependencies: who is calling, and what they may do | Every router |
| `exceptions.py` | `QnaError` subclasses + global exception handlers | Services and routers raise; `main.py` registers handlers |
| `logging.py` | `configure_logging()` for structlog | Called once in `main.py` |
| `rate_limit.py` | The shared slowapi `limiter` | `main.py`; routers via `@limiter.limit(...)` |
| `uploads.py` | `read_upload_capped()` — read an upload with a 2 MB cap | Admin CSV import endpoints |

## `dependencies.py` — authentication and authorization

Routers declare these with `Depends(...)`; FastAPI runs them before the
endpoint body.

**Who is calling**
- `_token_from_request` — takes the JWT from the `Authorization: Bearer`
  header, or falls back to the `access_token` cookie.
- `get_current_user` — decodes the token, accepts `token_type` `access` or
  `temp`, loads the `User`. Any failure → 401.
- `get_refresh_token` — reads the `refresh_token` cookie (401 if missing).

**Global admin**
- `require_admin` — 403 unless `user.role == "ADMIN"`.

**Course-scoped access** — the core permission model:
- `require_course_member(course_id, ...)` returns a `CourseMember`
  (`user` + effective `course_role`):
  1. A global `ADMIN` is treated as `STAFF` in every course.
  2. Anyone else needs a `UserCourseAccess` row for that course; its role
     (`STUDENT`/`STAFF`) is used. No row → **404** "Course not found" (not 403,
     so non-members can't tell the course exists).
  3. **`X-App-Surface` header clamp:** if the request comes from the Student
     app (`X-App-Surface: student`), the effective role is forced to
     `STUDENT`, even for staff and admins. The header can only lower a role,
     never raise it.
- `require_course_staff` — builds on the above; 403 unless the effective role
  is `STAFF`.

## `exceptions.py` — errors

App code raises a subclass of `QnaError`; the registered handler turns it into
JSON `{"error": <code>, "message": <message>}` with the matching status:

| Exception | Status | `error` code |
|-----------|--------|--------------|
| `UnauthorizedError` | 401 | `UNAUTHORIZED` |
| `ForbiddenError` | 403 | `FORBIDDEN` |
| `NotFoundError` | 404 | `NOT_FOUND` |
| `ConflictError` | 409 | `CONFLICT` |
| `PayloadTooLargeError` | 413 | `PAYLOAD_TOO_LARGE` |
| `ModelNotAvailableError` | 422 | `MODEL_NOT_AVAILABLE` — an Ollama or Infinity model isn't served |
| `ServiceUnavailableError` | 503 | `SERVICE_UNAVAILABLE` — Ollama, Infinity or ChromaDB unreachable |

`register_exception_handlers(app)` also installs:
- a **422** handler for request-validation errors →
  `{"error": "VALIDATION_ERROR", "detail": [...]}` (uses `jsonable_encoder` so
  validator exceptions don't crash serialization into a 500);
- a catch-all **500** handler → `{"error": "INTERNAL_ERROR", ...}`, logging the
  traceback without leaking it to the client.

## `logging.py`

`configure_logging()` sets up structlog: ISO timestamps, logger name and level
on every line. Development → colored console output at DEBUG; otherwise → JSON
lines at INFO, with uvicorn's per-request access log quieted to WARNING. Code
logs with `structlog.get_logger()` and key-value pairs
(`logger.info("startup", env=...)`).

## `rate_limit.py`

One shared slowapi `Limiter`, keyed by client IP. In development the key is a
random UUID per request, so limits never trigger locally (all Docker traffic
shares one IP). Endpoints opt in with a decorator, e.g. login uses
`@limiter.limit("5/15minutes")`.

## `uploads.py`

`read_upload_capped(file, max_bytes=2 MB)` reads an `UploadFile` in 64 KB
chunks and raises `PayloadTooLargeError` (413) as soon as the total exceeds the
cap — it doesn't trust `Content-Length`. Used for roster/staff CSV uploads.

## Things to know before changing these

- New course-scoped endpoints should depend on `require_course_member` or
  `require_course_staff` rather than checking roles by hand — that's where the
  admin rule and the Student-app clamp live.
- Raise `QnaError` subclasses for expected failures; anything else becomes a
  generic 500.
- `MAX_UPLOAD_BYTES` is sized for CSVs. Uploading larger files (e.g. PDFs for
  ingestion) would need a different cap passed to `read_upload_capped`.
