# `backend/app/schemas/`

Pydantic models that define the **shape of the API**: what a request body must
look like and what a response returns. They are separate from the database
models in `../models/` — a schema decides what crosses the HTTP boundary, a
model decides what is stored.

Routers in `../routers/` use these as request-body types and `response_model`s,
so FastAPI validates input and builds the OpenAPI docs from them.

## Naming conventions

| Suffix | Meaning |
|--------|---------|
| `...Create` | Request body for creating something (all required fields) |
| `...Update` / `...Patch` | Request body for a partial update (fields optional) |
| `...Response` / `...Summary` / `...Detail` | What the API sends back |
| `...Result` | Summary of a bulk operation (e.g. a CSV import) |

Two config patterns appear throughout:
- `ConfigDict(extra="forbid")` on request schemas — unknown fields are rejected
  with a 422 instead of silently ignored.
- `ConfigDict(from_attributes=True)` on some responses — they can be built
  directly from an ORM object (`CourseResponse.model_validate(course)`).

## Files

| File | Used by | Covers |
|------|---------|--------|
| `auth.py` | `routers/auth.py` | Login and tokens |
| `admin.py` | `routers/admin.py` | Courses, rosters, users, course access |
| `qa.py` | `routers/qa.py` | Categories, questions, posts, course picker |
| `rag.py` | `routers/rag.py` | RAG profiles, resources, ingestion status, settings, compare |

`__init__.py` is empty; import from the submodule (`from ..schemas.qa import ...`).

## `auth.py`

- **`LoginRequest`** — either `username` + `password`, or `netid` alone. A
  validator rejects requests with neither. The `netid` path is a dev-only
  shortcut; the router refuses it outside development.
- **`TokenResponse`** — an `access_token` (returned on password login).
- **`TempTokenResponse`** — a short-lived `temp_token`, returned by the dev
  netid login and the OAuth2 callback; the frontend exchanges it for a real
  token.
- **`RefreshResponse`** — a new `access_token` from the refresh endpoint.

## `admin.py`

- **Courses:** `CourseCreate`, `CourseUpdate`, `CourseResponse`.
- **Student roster:** `RosterRowIn` / `RosterImportPayload` (JSON import, at
  least one row), `RosterEntryResponse`, `RosterEntryPatch`,
  `RosterUploadResult` (counts of imported / updated / deactivated rows plus
  errors). Roster rows are bookkeeping — access is granted later, at login.
- **Staff import:** `StaffUploadResult`. Unlike the student roster, a staff CSV
  immediately creates accounts and grants `STAFF` access.
- **Users (local accounts):** `UserCreate` (username lowercased, 3–50 chars of
  `[a-zA-Z0-9_-]`; password 8–72 chars), `UserUpdate` (can also change global
  `role` to `USER`/`ADMIN`), `UserResponse`, `UserWithAccessResponse` (adds the
  user's course access list).
- **Course access:** `CourseAccessGrant` — `course_id` + `role`
  (`STUDENT`/`STAFF`).

## `qa.py`

- **Categories:** `CategoryCreate`, `CategoryUpdate`, `CategoryResponse`.
- **Questions:**
  - `QuestionCreate` — `title`, `body` (≤10,000 chars), and at least one
    `category_id`.
  - `QuestionSummary` — one row in the question list: status, author,
    categories, `post_count`, `has_accepted_answer`.
  - `QuestionDetail` — the full thread: the question plus its `posts`, and
    who closed it / when.
- **Posts:**
  - `PostCreate` — `kind` (`ANSWER` or `FOLLOWUP`) and `body`. The client
    **cannot** set `author_role`; the server fills it in from the poster's
    course role.
  - `PostResponse` — includes `author`, `author_role`, `kind`, and acceptance
    fields (`is_accepted`, `accepted_by`, `accepted_at`).
  - `PostAcceptPatch` — `{ "is_accepted": true | false }`, used by staff to
    accept or un-accept an answer.
- **`AuthorSummary`** — `id` + `display_name`; nested wherever a user is shown.
- **`MyCourseResponse`** — a course plus the caller's role in it, for the
  frontend's course picker.

## `rag.py`

- **Profiles:** `ProfileCreate` and `ProfileOut`. The `chunking` field is validated by
  `ChunkingConfig` (`SlidingWindowChunking` or `SemanticChunking` per source type): sizes
  20–500 words, unknown keys rejected, `semantic` needs a `fallback`.
- **Resources:** `ResourceCreate` (a URL resource), `ResourceOut` (with its `ingestions`) and
  `IngestionOut` (status, `chunk_count`, `commit_sha`, `error` per profile). `SyncRequest` holds
  `profile_ids`. Uploads are multipart form fields in the router, not a schema.
- **Settings:** `SettingsIn` and `SettingsOut`: `enabled`, `active_profile_id`,
  `similarity_threshold`, `system_prompt`, `generation_model`.
- **Answering:** `CompareRequest`, `CompareResponse` (with `RetrievedChunk` and
  `CompareMetrics`), `AiAnswerScheduled` and `EmbeddingModelsOut`.

## Things to know before changing these

- Q&A response schemas (`QuestionSummary`, `QuestionDetail`, `PostResponse`)
  are **not** built straight from ORM objects; `services/qa_service.py`
  assembles them as dicts. A new field must be added both here and there.
- `author_role` and `kind` are plain `str` in responses; the allowed values
  are enforced by the database enums in `../models/qa.py`. A new value (e.g.
  for an AI author) needs a model + migration change, and the frontends will
  need to know how to display it.
- `AuthorSummary.display_name` is a required `str`. The service fills it with
  the user's `display_name`, falling back to `username`, then `netid`, then
  `"Unknown"` (`display_name()` in `services/qa_service.py`).
