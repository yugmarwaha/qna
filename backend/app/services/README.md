# `backend/app/services/`

Business logic. Routers in `../routers/` handle HTTP (parsing, permissions via
`common/dependencies.py`, status codes); they call into these modules to do the
actual work against the database.

`__init__.py` is empty; import from the submodule.

## Conventions

- Functions are `async` and take an `AsyncSession` (`db`) as the first argument.
- Services call `db.flush()` (so new rows get IDs) but generally **don't
  commit** — the router or `get_db()` in `../database.py` commits at the end of
  the request and rolls back on any exception. The exception is
  `bootstrap.py`, which runs outside a request and opens its own session.
- Expected failures raise `QnaError` subclasses (`NotFoundError`,
  `ConflictError`, ...) from `common/exceptions.py`.
- Notable events are logged with structlog (`logger.info("post_created", ...)`).

## Files

| File | Responsibility |
|------|----------------|
| `qa_service.py` | Categories, questions, posts, accepting answers, closing threads |
| `auth_service.py` | Passwords, JWTs, user lookup, roster-based access on login |
| `roster_service.py` | Student roster import (Canvas CSV or pre-mapped rows) |
| `staff_service.py` | Staff CSV import — creates accounts and grants STAFF immediately |
| `bootstrap.py` | Creates the first admin and the AI system user at startup |
| `rag_clients.py` | Thin clients for Infinity, Ollama and ChromaDB (RAG) |
| `rag_pipeline.py` | `run_pipeline`: embed, retrieve, threshold, prompt, generate (RAG) |
| `ai_answer_service.py` | The auto-answer background task, refusal rule, retry bookkeeping |
| `citations.py` | `build_citation`: a citation link and label from chunk metadata |
| `chunking.py` | Structural splitters (markdown, PDF page) and the two fallback chunkers |
| `html_sections.py` | HTML normalization and the web-page splitter; Text Fragment anchors |
| `url_safety.py` | `check_fetch_url` and `check_repo_url`: block internal addresses |
| `repo_sources.py` | Shallow `git clone`, safe zip extraction, `.md`/`.pdf` file walk, PDF text |
| `qa_threads.py` | Selects historical Q&A threads and builds one chunk per thread |
| `ingestion_service.py` | `ingest_task`: fetch once, chunk per profile, embed, upsert, status rows |

## `qa_service.py` — the Q&A thread logic

**Serialization.** Q&A responses are built here as dicts, not straight from
ORM objects: `serialize_post`, `serialize_question_summary`,
`serialize_question_detail`. `display_name(user)` falls back from
`display_name` → `username` → `netid` → `"Unknown"`. A new field on a response
must be added here *and* in `schemas/qa.py`.

**Loading.** `_get_question` loads a question with its author, categories,
posts (and each post's author / accepter) eagerly, scoped to the `course_id`
(a question from another course is a 404). It uses `populate_existing=True`
because several functions load the same question twice in one request
(check → write → reload) and would otherwise see stale `posts`.

**Categories:** `list_categories`, `create_category` (409 on duplicate name in
the course), `update_category`, `delete_category`.

**Questions:**
- `list_questions` — newest first; optional filters by `category_id`,
  `status`, and a text search `q` (SQL `LIKE` on title and body).
- `create_question` — checks every `category_id` belongs to the course (404
  listing the unknown ones), then creates the question and its category links.

**Posts:**
- `create_post(..., author, author_role, data)` — 409 if the thread is
  `CLOSED`. `author_role` is passed in by the router (the caller's effective
  course role); it is not taken from the request body.
- `set_post_accepted(..., staff_user, is_accepted)` — only `ANSWER` posts can
  be accepted (409 otherwise). Accepting one **un-accepts any other** accepted
  post in the same question, so there is at most one accepted answer; it
  records `accepted_by_user_id` and `accepted_at`. Un-accepting clears them.
  Nothing here checks *who* wrote the post, so any answer — student or
  staff — can be accepted.

**Closing threads:** `close_question` / `reopen_question` — flip `status`, set
or clear `closed_at` / `closed_by_user_id`; 409 if already in that state.

**Courses:** `get_course` — 404 if the course doesn't exist.

These functions don't check roles themselves; the router decides who may call
them (e.g. only staff reach `set_post_accepted` and `close_question`).

## `auth_service.py` — authentication

- **Passwords:** bcrypt (12 rounds) via passlib — `hash_password`,
  `verify_password`.
- **JWTs:** RS256, signed with `JWT_PRIVATE_KEY` / verified with
  `JWT_PUBLIC_KEY` (base64 PEM in settings). If they're unset, it generates
  throwaway keys in memory and warns — tokens then die on restart.

  | Token | Lifetime | Purpose |
  |-------|----------|---------|
  | `access` | 2 hours | Calls to the API (carries the global `role`) |
  | `refresh` | 7 days | Getting a new access token |
  | `temp` | 15 minutes | Handed back after OAuth / dev netid login, exchanged for real tokens |

- **Users:** `get_user_by_id`, `get_user_by_username` (lowercased),
  `authenticate_local` (username + password, updates `last_login`).
- **`get_or_create_user_by_netid`** — used by the OAuth2 callback and the dev
  netid login. Creates the user on first login, then runs
  `_sync_roster_course_access`: for every course whose **active** roster lists
  this netid, grant `STUDENT` access if the user has no access row there yet.
  This is what turns an uploaded roster into real access. It only adds access;
  deactivating a roster row doesn't revoke an existing grant.

## `roster_service.py` — student rosters

Two entry points, same upsert logic:
- `process_roster_csv` — a Canvas gradebook export. Uses the `Student`
  (`"Last, First"` → display name `"First"`) and `SIS Login ID`
  (`NETID@SCHOOL.EDU` → netid + email) columns; skips the "Points Possible" row.
- `process_roster_rows` — rows already mapped to `netid` / `full_name` /
  `email` by the admin frontend's column-mapping wizard.

For each row: insert or update the `CourseRoster` entry and mark it active.
Afterwards, every active entry **not** in this upload is deactivated — an
upload replaces the roster. Max 1,000 rows. Returns counts plus per-row errors
(bad rows are skipped, not fatal). Does **not** create users or grant access —
that happens at login (see above).

## `staff_service.py` — staff import

`process_staff_csv` reads a CSV with `netid`, `full_name`, `email` columns
(max 200 rows, duplicates skipped). For each row it creates the `User` if
needed, fills in a missing email / display name, and grants `STAFF` access —
upgrading an existing `STUDENT` grant. Takes effect immediately, no login
needed.

## `bootstrap.py` — startup accounts

`bootstrap_admin()` runs from the app's lifespan hook in `main.py`:
- If `ADMIN_USERNAME` / `ADMIN_PASSWORD` are set and no admin exists, create
  one.
- Ensure the `qna-assistant` system user (author of AI posts) exists, and mark
  ingestions that a restart interrupted as `FAILED`.
- If the schema doesn't exist yet (migrations not run), it retries every 5
  seconds instead of crashing.

## `rag_clients.py` — RAG service clients

The only module that talks to the RAG services. These functions take no `db`.
- **Infinity:** `list_embedding_models()`, `embed(model, texts, timeout=...)`.
  `embed` sends batches of 16 and returns vectors in input order. Use
  `timeout=QUERY_EMBED_TIMEOUT` (20 s) for one query; the default is 120 s.
- **Ollama:** `list_generation_models()`, `chat(model, system, user)` —
  non-streaming, `temperature 0`, `seed 42`, `num_ctx 8192`, `num_predict 512`,
  150 s timeout. It never pulls a
  model; an unknown model raises `ModelNotAvailableError`.
- **ChromaDB:** `collection_name(course_id, profile_name)` → `c{id}-{name}`;
  `create_collection` (cosine), `delete_collection`, `count`, `add_chunks`,
  `delete_where`, `query`. `query` returns `similarity_score = 1 - distance`,
  best first. A missing collection counts as empty. The ChromaDB client is
  synchronous, so each call runs in the threadpool; the client is created on
  first use, because creating it opens a connection.
- An unreachable service or a 5xx raises `ServiceUnavailableError` (503).
- Tests replace `_client` to inject an `httpx.MockTransport`.

## `rag_pipeline.py` — the RAG pipeline

`run_pipeline(course_id, profile, question, threshold, system_prompt,
generation_model)` is shared by the auto-answer and `/rag/compare`. It raises
`ConflictError` (409) if `c{course_id}-{profile.name}` is missing or empty,
checks both models exist (422 otherwise; it never pulls or falls back), embeds
`profile.query_prefix + question`, queries `min(RAG_TOP_K, count)` chunks,
keeps those with score ≥ `threshold` (never a negative score), and calls
Ollama only if any were kept. It returns `PipelineResult(matched, chunks,
answer, metrics, top_score)`; `top_score` is the best score before the filter.
`build_user_message` wraps each chunk in a tag per resource type, replaces
`</` with `<\/` in chunk text and the question so they can't close a tag, and
applies `html.escape` to attribute values. It reads no database.

## `ai_answer_service.py` — the auto-answer task

`schedule_answer(background_tasks, course_id, question_id)` adds the ID to
`ANSWERS_IN_FLIGHT` and schedules `answer_question_task`. Both
`routers/qa.py::create_question` (after its commit) and the retry endpoint use
it. The task reads `course_rag_settings` (skips if disabled), closes its
session, runs the pipeline on the title and body cut to 2000 characters,
skips an empty collection (`reason=empty_collection`), a no-match or a refusal (`is_refusal`: a
first sentence with a "can't answer" phrase, under 40 words), then calls
`qa_service.create_ai_post` as the first statement of a new transaction.
`citations_for` keeps at most 3 citations, one per URL, in score order. The
task never raises; failures are logged as `ai_answer_failed`.
`ANSWERS_IN_FLIGHT` is in-process, so the backend must run one worker.

## `citations.py` — citation links

`build_citation(meta)` → `{resource_type, label, url}`, built at answer time
from the metadata ingestion stores, so a link format change needs no
re-ingest. Web pages from a URL get a Text Fragment
(`#:~:text=start,end`); ingestion stores the anchors as plain words and
`encode_fragment` encodes them (also `-`, `,` and `&`). GitLab markdown links
get `?plain=1#L{a}-{b}`; GitLab PDFs use the `/-/raw/` URL plus `#page=N`;
historical Q&A paths get `FRONTEND_URL` in front and `?course={course_id}`
at the end, so a new tab opens the right course.

## Ingestion (`ingestion_service.py` and helpers)

`ingest_task(resource_id, profile_ids)` runs once per sync call, behind a
process-wide lock (one ingestion at a time) and a 30-minute timeout. It fetches
the source once (`fetch_source`), splits it into units once, then runs each
profile's chunker, embeds the chunks, upserts them to the profile's ChromaDB
collection and deletes stale IDs. One failing profile does not stop the others.
The `error` column is cut to 500 characters and the GitLab token is replaced by
`***`. Web fetches follow redirects by hand and check every hop with
`url_safety`. Chunk IDs are deterministic, so a re-sync overwrites in place.
Q&A threads (`qa_threads.py`) make one chunk each, `qa:{question_id}`.

## Things to know before changing these

- New features follow the same split: logic in a service module here, HTTP and
  permission checks in a router.
- `create_post` requires a real `User` as `author` and an `author_role` the
  `post_author_role` enum accepts (`STUDENT`/`STAFF`). Posting as something
  else (e.g. an automated author) needs a model/migration change first.
- Because services don't commit, a long-running step inside a request (e.g. a
  slow external call) holds the request's database transaction open until it
  finishes.
