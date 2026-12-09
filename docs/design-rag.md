# Design: RAG Auto-Responder for QnA

Status: implemented. First agreed 2026-10-18, before any code; kept up to date since.

This document is the specification for the RAG feature. It must be enough on its own to
implement the feature. If implementation shows a flaw, update this document first, then the
code.

Terms used throughout:

- **Resource**: one thing staff register for ingestion: a syllabus page, a schedule page, a
  course repository, or the course's historical Q&A.
- **Chunk**: one piece of ingested text, stored in ChromaDB with its embedding and metadata.
- **Ingestion profile** (or "profile"): a named, per-course choice of chunking configuration and
  embedding model. Each profile has its own ChromaDB collection.
- **Pipeline**: embed a question, retrieve chunks, filter by threshold, build the prompt,
  generate the answer.

### Context a new reader needs

The feature has these requirements:

| Area | What it requires (summary) |
|---|---|
| Design | This design, written before any code, and revised after a zero-context review |
| Ingestion | Resource ingestion: syllabus and schedule by URL (upload as fallback), repositories by shallow clone (zip upload as fallback), historical Q&A from the board; re-sync; named ingestion profiles that coexist as separate ChromaDB collections; type-appropriate chunking; precise citation metadata |
| Pipeline | Local pipeline: Ollama, Infinity, ChromaDB in Compose; no answer below the threshold; tagged context with a guardrail prompt; matched questions get a labeled AI answer with a citation; staff accept it through the normal mechanism, with no pre-approval |
| Comparison | A fixed `/rag/compare` contract and a one-factor-at-a-time comparison along five axes (below) |
| Tests | Integration tests |
| Theming | Light/dark theming with semantic tokens across all apps |
| Deployment | Deployment to a 16 GB, 4 vCPU VM (`e2-standard-4`) |

**The five comparison axes.** A fixed baseline, then one comparison per axis that changes
only that axis:

1. Chunking: `sliding-window` profile vs. `type-tailored` profile (same embedding model).
2. Embedding model: MiniLM (`sentence-transformers/all-MiniLM-L6-v2`) vs.
   `Alibaba-NLP/gte-Qwen2-1.5B-instruct` (same chunking).
3. Similarity threshold: the default vs. a meaningfully different value.
4. System prompt: the baseline guardrail vs. at least two hardened alternatives.
5. Generation model: `qwen2.5:1.5b` vs. at least one other Ollama model.

Axes 1 and 2 are ingestion-time (choose a different `ingestion_profile`); axes 3–5 are
per-request fields.

**The harness.** `eval/compare_harness.py` reads
`eval/configs.json`, calls `/rag/compare` once per ground-truth question per configuration with a
180 s timeout, and writes a report. `eval/configs.json` has the shape
`{"course_id": int, "baseline": {ingestion_profile, similarity_threshold, system_prompt,
generation_model}, "comparisons": [{"dimension", "label", <exactly one of the four baseline
fields>}]}`. `eval/ground_truth.json` holds questions `q01`–`q13`, each with an
`expected_source` path; the harness counts a retrieval hit when any returned `source_url`
**contains** that path as a substring.

**Existing code this design reuses** (already in the repository): `qa_service._get_question`
(loads a question with its posts, 404 if not in the course), `qa_service.set_post_accepted`
(the accept endpoint's logic; doesn't check the author), `auth_service.authenticate_local`
(password login; returns `None` for a user without a password hash), `common.uploads.read_upload_capped`
(reads an upload with a byte cap, 413 above it), and the error handlers in
`common/exceptions.py` (turn `QnaError` subclasses into `{"error", "message"}` JSON). Redis is
already in the stack but no feature uses it; this design doesn't either.

---

## 1. Problem

QnA is a course Q&A board. Students post questions; staff and students answer them. Many
questions are already answered by the syllabus, the schedule, the course repositories, or old
threads on the board. Students still wait for a human.

We add an auto-responder. When a student posts a question, the system searches the ingested
course resources. If a chunk is similar enough to the question, the system posts an answer
that a local LLM writes from those chunks. The answer is labeled as AI-generated and links to
the exact source location. If no chunk is similar enough, the system does nothing and the
question waits for a human, as it does today.

We also add `POST /api/courses/{course_id}/rag/compare`. This dry-run endpoint lets the
provided harness (`eval/compare_harness.py`) compare RAG configurations along five axes.

Everything runs locally in Docker Compose: Ollama (generation), Infinity (embeddings) and
ChromaDB (vector store). No external AI API is used.

---

## 2. Technical Plan

### 2.1 Overview

```
Staff app ──► /rag/resources, /rag/profiles ──► ingestion task (BackgroundTasks)
                                                  │ fetch / clone / read upload / read board
                                                  │ structural split → fallback chunker
                                                  │ embed (Infinity, profile's model)
                                                  ▼
                                    ChromaDB collection "c{course_id}-{profile}"

Student posts question ──► POST /questions (commit) ──► answer task (BackgroundTasks)
                                                  │ read course_rag_settings
                                                  │ run_pipeline(...)
                                                  │ matched and not a refusal?
                                                  ▼
                                    new Post(author_role=AI, kind=ANSWER, citations=[...])

Harness ──► POST /rag/compare ──► run_pipeline(...) ──► JSON response, nothing persisted
```

`run_pipeline` is one function. The auto-answer and `/rag/compare` both call it, so the
harness measures exactly what production does.

### 2.2 Main decisions

| Topic | Decision |
|---|---|
| Citation storage | Flat metadata on every ChromaDB chunk. One function builds the link at answer time. The post stores the built citations in a `Post.citations` JSON column. |
| AI author | New `post_author_role` value `AI`. A system `User` named `qna-assistant` is the author. The post is `kind=ANSWER`, so the existing accept endpoint works with no change. |
| Citations in the post | Our code adds them from the retrieved chunks. The LLM doesn't write them. |
| Background work | FastAPI `BackgroundTasks`, in the backend process. All blocking work runs in a threadpool. No Redis queue. |
| Profiles | MySQL table `ingestion_profiles`. One ChromaDB collection per (course, profile). A profile can't be changed after it is created. |
| Live settings | Per-course table `course_rag_settings`: enabled, active profile, threshold, system prompt, generation model. |
| Historical Q&A | Ingested as a resource of type `HISTORICAL_QA`. It is synced only when staff click re-sync. |
| Refusals | If the model refuses on a matched question, no post is created. The refusal is logged. |
| Eval vs. demo | Two courses. The eval course uses uploads, so `source_url` contains the `eval/sample_data/...` path the harness checks. The demo course ingests the live syllabus and schedule by URL. |

### 2.3 Files that will be touched

New backend files:

| File | Contents |
|---|---|
| `backend/app/models/rag.py` | `IngestionProfile`, `Resource`, `ResourceIngestion`, `CourseRagSettings` |
| `backend/app/migrations/versions/002_rag.py` | New tables; `AI` added to `post_author_role`; `posts.citations` column. `downgrade()` drops the new tables and `posts.citations`, deletes posts with `author_role='AI'`, then removes `AI` from the enum (MySQL rejects removing an enum value that rows still use). |
| `backend/app/schemas/rag.py` | Profile, resource, settings, compare request and response schemas |
| `backend/app/routers/rag.py` | `APIRouter()` with no prefix (mounted at `/api` like `qa.py`), so it holds both the `/courses/{course_id}/rag/...` endpoints and `/courses/{course_id}/questions/{question_id}/ai-answer` |
| `backend/app/services/rag_defaults.py` | `DEFAULT_SIMILARITY_THRESHOLD` (0.36, the calibrated value in 4.10; it was 0.65 before calibration), `BASELINE_GUARDRAIL`, `DEFAULT_GENERATION_MODEL = "qwen2.5:1.5b"` |
| `backend/app/services/rag_clients.py` | Thin async clients for Infinity and Ollama; ChromaDB client wrapper (threadpool) |
| `backend/app/services/chunking.py` | Structural splitters for markdown and PDF pages; sliding-window and semantic fallback chunkers |
| `backend/app/services/html_sections.py` | HTML normalization and the web-page splitter (4.6.3); builds the section units that `chunking.py` chunks |
| `backend/app/services/citations.py` | `build_citation(meta)` → `{resource_type, label, url}`; Text Fragment encoding |
| `backend/app/services/url_safety.py` | `check_fetch_url(url)` and `check_repo_url(url)` (4.6.3) |
| `backend/app/services/repo_sources.py` | Shallow `git clone`, safe zip extraction, the `.md`/`.pdf` file walk, PDF page text |
| `backend/app/services/qa_threads.py` | Selects historical Q&A threads and builds one chunk per thread (4.6.5) |
| `backend/app/services/ingestion_service.py` | Fetch, clone, upload handling, Q&A selection, embed, write to ChromaDB, status updates |
| `backend/app/services/rag_pipeline.py` | `run_pipeline(...)`, prompt construction, metrics |
| `backend/app/services/ai_answer_service.py` | The answer task, refusal detection, AI user lookup |
| `scripts/check_embeddings.py` | Step 0: Infinity vs. `sentence-transformers` pooling check |
| `eval/calibrate.py` | Runs `eval/calibration.json` through `/rag/compare` at threshold 0, prints top-1 scores |
| `scripts/build_eval_zip.sh` | Builds `eval_repo.zip` from the repository root (`zip -r eval_repo.zip eval/sample_data/repo`), so paths inside the zip start with `eval/sample_data/repo/` (section 4.1.3). The zip is a build output and is not committed. |

Changed backend files:

| File | Change |
|---|---|
| `backend/app/models/qa.py` | `post_author_role` enum gets `AI`; `Post.citations` (JSON, nullable) |
| `backend/app/models/__init__.py` | Re-export the new models |
| `backend/app/schemas/qa.py` | `CitationOut`; `PostResponse.citations: list[CitationOut] = []` |
| `backend/app/services/qa_service.py` | `serialize_post` adds `citations`; new `create_ai_post(...)` |
| `backend/app/services/bootstrap.py` | Ensure the `qna-assistant` user exists; mark `PENDING`/`RUNNING` ingestions `FAILED` at startup |
| `backend/app/routers/qa.py` | `create_question` schedules the answer task after `db.commit()` |
| `backend/app/main.py` | `app.include_router(rag.router, prefix="/api")` |
| `backend/app/common/exceptions.py` | `ModelNotAvailableError` (422), `ServiceUnavailableError` (503) |
| `backend/app/config.py` | `OLLAMA_URL`, `INFINITY_URL`, `CHROMA_HOST`, `CHROMA_PORT`, `GITLAB_TOKEN`, `GITLAB_HOST`, `UPLOAD_DIR`, `RAG_TOP_K`. `FRONTEND_URL` already exists (default `http://localhost:8080`, also in `.env.template`) and is reused for Q&A thread links; no change. |
| `backend/requirements.txt` | `chromadb-client` (same version as the server image), `beautifulsoup4`, `pypdf`, `psutil`; `httpx` if not present |
| `backend/Dockerfile` | Install `git` (needed for the shallow clone) |

Infrastructure:

| File | Change |
|---|---|
| `docker-compose.yml` | Services `ollama`, `infinity`, `chromadb`; volumes `ollama_models`, `infinity_cache`, `chroma_data`, `resource_uploads`; backend env vars |
| `infinity/Dockerfile` | Infinity CPU image without `ctranslate2` (section 4.3.1) |
| `docker-compose.prod.yml` | Created by the deployment work. It runs prebuilt images (`nginx`, `backend`, `infinity`) and the public images for `ollama`, `chromadb`, `mysql` and `redis`. It has the same three RAG services and volumes as `docker-compose.yml`, publishes no port except nginx on 80, and sets `APP_ENV=production`. |
| CI | The image build also builds the Infinity image from `infinity/Dockerfile`, so the VM uses the same patched image as development. The deploy step copies `docker-compose.prod.yml` to the VM. |
| `.env.template` | `GITLAB_TOKEN=` (empty), RAG URLs with Compose defaults |
| `.gitignore` | Ignore `eval_repo.zip` (a build output) |
| `nginx/*.conf` | No change. `proxy_read_timeout 300s` and `client_max_body_size 50m` are already enough. |

Frontend:

| File | Change |
|---|---|
| `frontend/student/src/lib/types.ts`, `frontend/staff/src/lib/types.ts` | `author_role` may be `'AI'`; `Post.citations`. The staff file also gets the `Profile`, `Resource`, `Ingestion` and `RagSettings` types. |
| `frontend/student/src/lib/CourseContext.tsx` | Select the course named in a `?course=` query parameter, when the user has access to it (4.1.4) |
| `frontend/student/src/pages/QuestionDetailPage.tsx`, `frontend/staff/src/pages/QuestionDetailPage.tsx` | "AI-generated" badge on AI posts; citation list rendered as links |
| `frontend/staff/src/pages/ResourcesPage.tsx` (new) | List resources and per-profile status; add by URL; upload; re-sync; sync Q&A |
| `frontend/staff/src/pages/RagSettingsPage.tsx` (new) | Create and delete profiles; edit `course_rag_settings` |
| `frontend/staff/src/App.tsx` | Routes for the two new pages, and two new `NavLink`s ("Resources", "RAG settings") in the `<nav>` inside `Layout`, next to "Questions" and "Categories" |
| `frontend/staff/src/lib/api.ts` | API calls for the two new pages; "Retry AI answer" call |
| `frontend/staff/src/pages/QuestionDetailPage.tsx` | "Retry AI answer" button (staff only, open threads with no AI post) |

The admin app has no change. All new UI uses the semantic theme tokens of the light/dark theming.

Tests, eval and docs:

| File | Contents |
|---|---|
| `tests/integration/test_rag_ingestion.py` | See section 4.9 |
| `tests/integration/test_rag_answering.py` | See section 4.9 |
| `tests/integration/test_rag_compare.py` | See section 4.9 |
| `tests/integration/conftest.py` | Add the session fixture described in 4.9. The existing fixtures don't change. |
| `tests/unit/test_chunking.py`, `tests/unit/test_html_sections.py`, `tests/unit/test_url_safety.py`, `tests/unit/test_citations.py` | Splitters, line ranges, HTML normalization, URL safety, fragment encoding |
| `eval/calibration.json` | Our own calibration questions (section 4.10) |
| `eval/configs.json`, `eval/report.json`, `eval/report.md` | The comparison config and its output (local, not committed) |
| `backend/app/{models,schemas,routers,services,common}/README.md`, `frontend/{student,staff}/README.md` | Describe the new files |

No new README is needed for `infinity/`, `scripts/` or `tests/`. `eval/README.md` describes the
evaluation kit. CI gets `build` and `deploy` stages (see section 2.3). The pull request checks still run ruff, `tsc` and secret detection. The
integration tests need the live stack and the models, so they run locally, not in CI.
`scripts/check_embeddings.py` and `eval/calibrate.py` run on a laptop. Their packages
(`sentence-transformers`, `torch`) are installed in a separate virtual environment and are not added
to `backend/requirements.txt`.

### 2.4 Implementation order

0. **Pooling check (blocking for the embedding axis).** Run `scripts/check_embeddings.py`
   (section 4.3.4) before any profile with gte-Qwen2 is ingested.
1. Compose services, config, client wrappers. Pull `qwen2.5:1.5b`.
2. Schema: models, migration, AI user, `Post.citations`, serialization.
3. Ingestion: resources, profiles, chunkers, citations metadata, Q&A selection.
4. Pipeline, auto-answer task, retry endpoint, refusal skip.
5. `/rag/compare`.
6. Staff UI and the AI badge and citations in both apps.
7. Calibration, choose the thresholds, `eval/configs.json`, harness run.
8. Integration tests (they can be written alongside steps 3–5).

`citations.py` (`build_citation` and its unit tests) belongs to step 4, because it runs at
answer time. Step 3 only writes the metadata fields in 4.1.2.

---

## 3. Alternatives considered

| Alternative | Why we rejected it |
|---|---|
| Redis queue (arq) with worker services | More robust against restarts, but it adds two services and a Redis eviction-policy change. No requirement asks for it. `BackgroundTasks` plus the mitigations in 4.8 is enough. |
| Generate the answer inside `POST /questions` | The student waits 10–60 s. The request's DB transaction stays open during generation. |
| A separate `post_citations` table | A JSON column on `Post` is simpler. We never query citations by source. |
| Let the LLM write the citations | Small models (1.5B) invent or drop citations. Our code knows exactly which chunks were in the context. |
| One ChromaDB collection with a `profile` metadata filter | Profiles must coexist as separate collections. Embedding sizes also differ between models (384 vs. 1536), and one collection can't hold both. |
| Embedding model or chunking as a request field on `/rag/compare` | Wrong by design. These are fixed at ingestion time. |
| Global env-var settings instead of `course_rag_settings` | The two courses need different system prompts. |
| A server-rendered "source snapshot" page for uploads, so uploaded pages also get a highlight | Uploaded pages already get a Text Fragment on their original location (4.1.4), so no copy of the page is needed. Serving uploaded HTML also adds an XSS risk. |
| Event-driven Q&A sync on accept/close/reopen | Not required. Re-sync on demand is enough. It adds an event hook in three endpoints. |
| `ai_answer_attempts` table for idempotency and audit | The idempotency check ("no AI post exists yet") and structlog logging cover what we need. |
| A per-profile `recommended_threshold` column | The comparison uses one baseline threshold for all runs. The per-profile value would only feed a default. |
| Ingest the live syllabus in the eval course | The harness checks that `source_url` contains `eval/sample_data/web/syllabus.html`. A live URL doesn't contain it, so q01–q05 would score 0%. |
| Both live and uploaded copies in one course | Duplicate chunks would fill the top-k slots. |

---

## 4. Detailed Implementation

### 4.1 The citation data model

#### 4.1.1 Resource types

| `resource_type` (Chroma metadata and compare response) | `Resource.resource_type` (MySQL) | Origin |
|---|---|---|
| `syllabus` | `SYLLABUS` | `URL` (primary) or `UPLOAD` |
| `schedule` | `SCHEDULE` | `URL` or `UPLOAD` |
| `repo_markdown`, `repo_pdf` | `REPOSITORY` (one resource gives both kinds of chunks) | `URL` (shallow clone) or `UPLOAD` (zip) |
| `historical_qa` | `HISTORICAL_QA` (at most one per course) | `BOARD` |

The lowercase values match `resource_type` in `eval/ground_truth.json`.

#### 4.1.2 Chunk metadata in ChromaDB

ChromaDB metadata values must be scalar and must not be `null`. Fields that don't apply use the
sentinel shown.

| Field | Type | Meaning | Not applicable |
|---|---|---|---|
| `course_id` | int | Course | — |
| `resource_id` | int | `resources.id` | — |
| `resource_type` | str | See 4.1.1 | — |
| `origin` | str | `URL`, `UPLOAD` or `BOARD` | — |
| `source_url` | str | Identity of the source. Returned as `source_url` by `/rag/compare`. See 4.1.3. | — |
| `file_path` | str | Path inside the repository (repo chunks) | `""` |
| `commit_sha` | str | `HEAD` SHA of the clone | `""` |
| `heading` | str | The chunk's own heading text. It is the first line of the chunk text. Empty for text before the first heading and for PDF pages. | `""` |
| `heading_path` | str | Headings above the chunk, joined with ` > `. The last part is `heading`. | `""` |
| `chunk_index` | int | 0-based counter over **all** final chunks from the same (resource, `file_path`, `page`), in document order, assigned after the fallback chunker. It never restarts per section, so IDs are unique. | — |
| `line_start`, `line_end` | int | 1-based, inclusive line range (markdown) | `-1` |
| `page` | int | 1-based page number (PDF) | `-1` |
| `fragment_start`, `fragment_end` | str | Text Fragment anchors (web pages, from a URL or an upload) | `""` |
| `question_id` | int | Thread ID (historical Q&A) | `-1` |
| `title` | str | Thread title (historical Q&A) | `""` |

The ChromaDB document is the chunk text that is sent to the LLM. The embedding is passed in by
our code; ChromaDB never computes embeddings.

Chunk IDs are deterministic: `r{resource_id}:{file_path}:{page}:{chunk_index}` for resources,
and `qa:{question_id}` for threads.

#### 4.1.3 `source_url` per origin

| Origin | `source_url` |
|---|---|
| Web page from a URL | The registered URL, without a fragment |
| Web page upload | The required **original location** field from the upload form |
| Repository clone | `{repo_web_url}/-/blob/{commit_sha}/{file_path}` |
| Repository zip upload | `{original_location}/{path inside the zip}`. Staff give a base URL as the original location. |
| Historical Q&A | `/student/questions/{question_id}` (a path; `build_citation` adds `FRONTEND_URL` at answer time, so changing `FRONTEND_URL` doesn't need a re-ingest) |

`repo_web_url` is the registered repository URL without a trailing `/` or `.git`. It must not
contain user information (`user:pass@`); `check_repo_url` rejects it (4.6.3).

Rules that apply to every `source_url`:

- **Web page from a URL:** the registered URL exactly as the staff member typed it, after
  trimming spaces and removing the fragment. The query string stays. It is not the final URL after
  a redirect, so a citation doesn't change when a site moves.
- **`file_path`** in the metadata is the raw path. In `source_url` each path segment is
  percent-encoded (`urllib.parse.quote(path, safe="/")`), so spaces, `#`, `?` and `%` are safe.
- **Zip uploads:** the path inside the zip is used as it is. No top-level folder is removed.
  Backslashes become `/`.
- **Only `http` and `https` are allowed** in a registered `url` and in `original_location`. Any
  other scheme (for example `javascript:`) gets 422. The student and staff apps also render a
  citation as a link only when its URL starts with `http://` or `https://`; otherwise they show
  the label as plain text.

For the eval course, the original location is a GitLab blob URL into this repository, for
example `https://gitlab.example.com/acme/qna/-/blob/main/eval/sample_data/web/syllabus.html`.
The zip of `eval/sample_data/repo/` is built from the repository root by
`scripts/build_eval_zip.sh`, so its internal paths
start with `eval/sample_data/repo/`. Its original location is
`https://gitlab.example.com/acme/qna/-/blob/main`.
Every resulting `source_url` contains the `expected_source` path that the harness checks by
substring.

#### 4.1.4 Building the citation link

`citations.build_citation(meta) -> {"resource_type", "label", "url"}`. It runs at answer time, so
a change to the link format doesn't need a re-ingest.

| Chunk | `url` | `label` example |
|---|---|---|
| Web page, origin `URL` or `UPLOAD` | `{source_url}#:~:text={start},{end}` (or `text={start}` if `fragment_end` is empty) | `Syllabus — Late Policy > Grace Days` |
| Markdown | `{source_url}?plain=1#L{line_start}-{line_end}` if `source_url` contains `/-/blob/`; else `{source_url}` | `eval/sample_data/repo/chat-server/README.md, lines 14–24` |
| PDF | `source_url` with `/-/blob/` replaced by `/-/raw/`, plus `#page={page}`; else `{source_url}#page={page}` | `eval/sample_data/repo/lecture-notes/llm-basics.pdf, page 2` |
| Historical Q&A | `{FRONTEND_URL}{source_url}?course={course_id}` (`FRONTEND_URL` already exists in `config.py`) | `Earlier thread: {title}` |

**Labels.** The label is built from the metadata, never from the URL:

- Web page: `{Type} — {heading_path}`, where `Type` is `Syllabus` or `Schedule`, taken from
  `resource_type` (not from `display_name`). If `heading_path` is empty, the label is just `{Type}`.
- Markdown and PDF: the stored `file_path` as it is (for the eval zip it starts with
  `eval/sample_data/repo/`), then `, lines {a}–{b}` or `, page {n}`.
- Historical Q&A: `Earlier thread: {title}`.

GitLab renders markdown, and `#L` anchors only work in the source view, so we add `?plain=1`.
The raw PDF URL opens in the browser's PDF viewer, which supports `#page=`.

Text Fragment anchors are computed at ingestion from the normalized chunk text (4.6.3). A browser
generally can't match a fragment term that crosses a block boundary, so anchors never cross a
line (each line is one block element):

- Skip the heading line: the first line of the chunk text when the `heading` field is not empty.
  A chunk with an empty `heading` (text before the first heading) has no heading line, so its
  first line is a body line. Take the first **body** line of the chunk and the last line.
- `fragment_start` = the first 5 words of the first body line (fewer if the line is shorter).
- `fragment_end` = the last 5 words of the last line, or `""` if the chunk has only one body
  line of 10 words or fewer (then `fragment_start` is that whole line).
- A chunk with no body line (heading only) gets no fragment; its link is the page URL.
- Ingestion stores `fragment_start` and `fragment_end` as **plain words**, not encoded.
  `build_citation` percent-encodes each anchor like JavaScript's `encodeURIComponent`. The
  characters `-`, `,` and `&` must also be percent-encoded, because they have a meaning in the
  fragment syntax. Encoding at answer time means an encoding fix needs no re-ingest.

The Q&A link carries the course in `?course={course_id}`, and `build_citation` adds it from the
chunk's `course_id`. The student app's `CourseContext` selects that course when the user has
access to it. Without the parameter, a link opened in a new tab could open under a different
stored course.

#### 4.1.5 Citations on the post

`Post.citations` is a JSON list, `null` for human posts:

```json
[{"resource_type": "syllabus", "label": "Syllabus — Late Policy > Grace Days",
  "url": "https://…#:~:text=Each%20student%20has%20a%20bank,…", "similarity_score": 0.81}]
```

`build_citation` returns the first three fields; `ai_answer_service` adds `similarity_score` from
the chunk's score. `CitationOut` (in `schemas/qa.py`) has exactly these four fields:
`resource_type: str`, `label: str`, `url: str`, `similarity_score: float`.

At most 3 citations, one per distinct `url`, in order of similarity score. They come from the
chunks that passed the threshold and were sent to the LLM (up to 4). A citation shows the
context that grounded the answer. It does not claim that the model used every passage.
Stored citations keep the URL they had when the post was created (section 5).

### 4.2 How an AI answer fits the thread model

#### 4.2.1 Schema

- `post_author_role` enum: `STUDENT`, `STAFF`, **`AI`**. This is a database enum, so migration
  `002_rag.py` alters it.
- `posts.citations`: JSON, nullable.
- AI user: `bootstrap.py` makes sure a `User` exists with `username="qna-assistant"`,
  `display_name="QnA Assistant"`, `role="USER"`, `password_hash=NULL`, no `netid`, and no
  `UserCourseAccess` rows. `authenticate_local` already returns `None` for a user with no
  password hash, so nobody can log in as this user. `Post.author_user_id` is non-nullable, which
  is why a real row is needed.

#### 4.2.2 Creating the AI post

New function `qa_service.create_ai_post(db, course_id, question_id, body, citations) -> Post | None`. It looks up the `qna-assistant` user itself, after it takes the lock:

1. Lock the question row: `SELECT … FROM questions WHERE id = :id AND course_id = :course_id
   FOR UPDATE` (404 if missing). Two tasks for the same question now run steps 2–5 one after
   the other, never interleaved, so the check in step 3 can't race.
2. If `status == "CLOSED"`: return without writing. Log `ai_answer_skipped reason=closed`.
3. If the thread already has a post with `author_role == "AI"`: return without writing. Log
   `ai_answer_skipped reason=duplicate`. This is the idempotency check for retries. It is a
   **locking read** (`SELECT … FROM posts WHERE question_id = :id AND author_role = 'AI' FOR
   UPDATE`). Under MySQL's default REPEATABLE READ, a plain `SELECT` would read the snapshot
   taken before the lock was granted and could miss a post the other task just committed; a
   locking read always sees the latest committed rows.
4. Insert a `Post` with `author_user_id` = the AI user's ID, `author_role="AI"`, `kind="ANSWER"`, `body=body`, `citations=citations`.
5. `db.flush()`. The caller commits.

Nothing else changes on the question. The existing model has no stored "answered" flag or
counter: `post_count` and `has_accepted_answer` are computed from the posts when a response is
serialized, and the existing `create_post` also only inserts the row. There are no
notifications.

The existing `create_post` endpoint and `PostCreate` schema don't change. Clients still can't
set `author_role`.

#### 4.2.3 Display and acceptance

- `serialize_post` adds `citations` (the stored list, or `[]`). `PostResponse` gets
  `citations: list[CitationOut] = []`. `author_role` stays a plain `str` and can now be `"AI"`.
- Student and staff `QuestionDetailPage`: a post with `author_role === 'AI'` shows an
  "AI-generated" badge next to the author name and a "Sources" list below the body. Each citation
  is a link (`target="_blank"`, `rel="noopener noreferrer"`) with its label as the text.
- Acceptance: `PATCH …/posts/{p}/accept` and `set_post_accepted` don't change. They don't check
  the author, and the AI post is an `ANSWER`, so staff accept it like any other answer. The post
  is visible as soon as it is created. There is no pre-approval step.
- Effects on existing behavior (checked against the code):
  - `post_count` counts the AI post. `has_accepted_answer` changes only when staff accept it.
  - The question list filters only by category and status. There is no "unanswered" filter.
  - The app has no edit or delete for questions or posts. Nobody can change or remove an AI
    post, and a question can't change after it is posted.
  - `serialize_post` takes `author_role` from the stored post, not from `UserCourseAccess`, so
    `qna-assistant` needs no access rows. The admin app's Users list shows this user. That is
    accepted.

#### 4.2.4 The answer task

`ai_answer_service.answer_question_task(course_id, question_id)` runs as a `BackgroundTasks`
task, scheduled by `routers/qa.py::create_question` **after** `await db.commit()`.

1. Open a session from `AsyncSessionLocal` (in `database.py`). Read `course_rag_settings` for the
   course. If there is no row, `enabled` is false, or there is no active profile: log
   `ai_answer_skipped reason=disabled` and stop.
2. Read the question title and body and the profile. Close the session. No session stays open
   during embedding or generation.
3. Query text = `title + "\n\n" + body`, cut to 2000 characters (the same cap as `/rag/compare`).
4. Call `run_pipeline` with the settings' profile, threshold, system prompt and model. If the profile's collection is empty (`ConflictError`): log `ai_answer_skipped reason=empty_collection` and stop.
5. If `matched` is false: log `ai_answer_no_match top_score=…` and stop.
6. If the answer is a refusal (rule below): log `ai_answer_skipped_refusal` with the question
   ID, the top score and the full answer text. Stop.
7. Open a new session and call `create_ai_post` **first**, before any other read in that
   transaction (it looks up the AI user itself after taking the lock), then commit.
8. Any exception: log `ai_answer_failed` with the error. Never raise out of the task.

**Refusal rule.** Lowercase the answer, replace curly apostrophes (`’`) with `'`, and take its
first sentence. The first sentence ends at the first newline, or at the first `.`, `!` or `?`
that is followed by whitespace and then a character that is not a lowercase letter, or by the
end of the text. So `3.5`, `e.g. the` and `section 2.1` don't end a sentence. (The check uses
the original answer for the "not a lowercase letter" test, before lowercasing.) It is a refusal
if the first sentence contains one of these phrases **and** the whole answer has fewer than 40
words. A first-200-characters rule was rejected: it covers almost the whole of a short answer,
so "You get 3 slip days. There is no information about extensions." became a refusal. The
phrases are: `not contain enough information`, `doesn't contain enough
information`, `not enough information`, `cannot answer`, `can't answer`, `i don't know`,
`no information`. `/rag/compare` never applies this rule. It always returns the answer.

**Retry.** `POST /api/courses/{course_id}/questions/{question_id}/ai-answer`, staff only
(`require_course_staff`). It returns 409 if the thread is closed, already has an AI post, already has an answer task running, or 4 answer tasks are already running. Otherwise it schedules `answer_question_task` and returns
`202 {"status": "scheduled"}`. The staff app shows a "Retry AI answer" button on open threads with no AI post. After a click, the app polls the thread every 3 s for up to 180 s. The slowest task is a 20 s embedding plus a 150 s generation, plus a cold model load if the model isn't warm (4.8). If no AI post appears, it shows "No AI answer was posted (no match, or the model declined). See the backend log."

"Already running" uses an in-process set `ANSWERS_IN_FLIGHT` of question IDs. Whoever schedules
the task (`create_question` or the retry endpoint) adds the ID **before** scheduling it, in the
same request; the task removes it in a `finally`. If RAG is disabled for the course, retry
returns 409 `CONFLICT` ("RAG is disabled for this course") instead of scheduling a no-op. This is enough because the backend runs a single uvicorn worker (4.8).

**Cases that don't block an AI post.** A human may answer while the task runs. The AI post is
still created, labeled, and staff decide. The question author may be staff. The AI still
answers, which also helps testing. **Backpressure:** at most 4 answer tasks run at once
(`len(ANSWERS_IN_FLIGHT) >= 4`). Ollama runs with `OLLAMA_NUM_PARALLEL=1`, so it serves one chat
at a time and queues the rest. The 150 s chat timeout includes that queue time. With a cap of 20,
most of a full queue timed out. 4 keeps the queue short enough for the usual generation time. A new question beyond that logs
`ai_answer_skipped reason=busy` and waits for a human. **Body length:** Ollama stops after 512
generated tokens (4.3.2), and the task also cuts the stored answer to 5,000 characters. Even if two tasks did run, the row lock in `create_ai_post` still allows
only one AI post.

### 4.3 The service architecture

#### 4.3.1 Compose services

| Service | Image | Internal address | Volume | Notes |
|---|---|---|---|---|
| `ollama` | `ollama/ollama:0.40.3` | `http://ollama:11434` | `ollama_models:/root/.ollama` | Env `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=30m` |
| `infinity` | Built from `infinity/Dockerfile`: `michaelf34/infinity:0.0.77-cpu` with `ctranslate2` removed (below) | `http://infinity:7997` | `infinity_cache:/app/.cache` | Command: `v2 --model-id sentence-transformers/all-MiniLM-L6-v2 --model-id Alibaba-NLP/gte-Qwen2-1.5B-instruct --engine torch --engine torch --batch-size 16 --port 7997`. `platform: linux/amd64` (the CPU image is amd64 only). |
| `chromadb` | `chromadb/chroma:1.5.9` | `chromadb:8000` | `chroma_data:/data` (the image's persist path) | `chromadb-client` in `requirements.txt` must match this version |

**Infinity build.** The CPU image picks the ONNX engine on CPU by default. Its `onnxruntime`
and `ctranslate2` libraries need an executable stack, which Docker Desktop on Apple Silicon
(amd64 emulation) refuses, so Infinity crashes at startup. `--engine torch` avoids
`onnxruntime`. `infinity/Dockerfile` deletes the `ctranslate2` package, because Infinity imports
it whenever it is installed. The torch engine is also the one the step 0 check compares against.
`--batch-size 16` matches the embedding batches below and limits the warmup memory peak.

All three join `qna_network`. In `docker-compose.prod.yml` none of them publishes a port. Each has a healthcheck: `ollama list`; a Python call to `http://localhost:7997/health` for Infinity; a TCP connection to port 8000 for ChromaDB. The first start of Infinity downloads both embedding models into the `infinity_cache` volume (gte-Qwen2 is several GB), so it needs internet access; later starts read the volume. gte-Qwen2 loads under the pinned command (step 1 checked it live: vector sizes 384 and 1536). The backend uses `depends_on` with `condition: service_started`, not
`service_healthy`, because Infinity can take minutes to load gte-Qwen2. If a RAG service isn't
ready, a RAG call fails and is logged, and the rest of the board works as before.

The backend also gets the volume `resource_uploads` mounted at `UPLOAD_DIR` (`/data/uploads`).

Generation models are pulled by hand, once per machine (laptop and VM):
`docker compose exec ollama ollama pull qwen2.5:1.5b`, plus every model named in
`eval/configs.json`. The app never pulls a model.

Memory on the e2-standard-4 VM (16 GB): gte-Qwen2 in fp32 ≈ 6.5 GB, Ollama with one model loaded
≈ 2.5 GB, MySQL + ChromaDB + Redis ≈ 2 GB, backend ≈ 0.5 GB. About 12 GB in total. Embedding
batches are kept small (16 inputs) to limit memory peaks.

#### 4.3.2 Client calls

| Service | Calls | Client |
|---|---|---|
| Infinity | `GET /models` (served models); `POST /embeddings` with `{"model": …, "input": [...]}` | `httpx.AsyncClient`, timeout 300 s for ingestion batches; 60 s for a compare or answer query (one short text) |
| Ollama | `GET /api/tags` (pulled models); `POST /api/chat` with `stream: false`, `options: {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 512}` | `httpx.AsyncClient`, timeout 150 s. Query embedding (60 s) + retrieval + generation (150 s) can add up to more than the harness's 180 s in the worst case on both. Typical calls are far shorter. |
| ChromaDB | `get_or_create_collection` (profile creation only), `get_collection`, `get`, `upsert`, `delete`, `query`, `count`, `delete_collection` | `chromadb.HttpClient`. It is synchronous, so every call runs in the threadpool. |

Collections are created with metadata `{"hnsw:space": "cosine", "embedding_model": …,
"profile_id": …}`. Similarity = `1 - distance`. chromadb 1.5.9 honors the `hnsw:space` metadata (step 1 checked it live).

**Context budget.** Ollama truncates a prompt that is too long silently, from the start, and the
start is the guardrail. So every `/api/chat` call sets `num_ctx = 8192` and `num_predict = 512`.
Before the call, `run_pipeline` estimates the prompt size as `len(text) / 3` tokens. While the
estimate is above 7,000, it drops the lowest-scored chunk. A dropped chunk also leaves
`chunks`, so it is not in `retrieved_chunks` (4.5) or in the citations (4.1.5). Both list only
the chunks the model saw. It never drops the system prompt or the
question. The system prompt is at most 10,000 characters (about 3,300 tokens), so the guardrail
always fits.

**Timeouts and errors.** `GET /api/tags` and Infinity `GET /models` time out after 10 s. A
timeout, a 5xx reply, a connection error or an invalid JSON body from Infinity, Ollama or
ChromaDB becomes `ServiceUnavailableError` (503). An Ollama reply that a model doesn't exist
becomes `ModelNotAvailableError` (422). Ollama loads a model on its first request, which can take
longer than the 150 s timeout, so send a warm-up call after a start or a pull (4.8).

#### 4.3.3 Blocking work and the threadpool

The backend is async. Any blocking call in a request or a background task freezes the event loop
for every user. These calls **must** run through `starlette.concurrency.run_in_threadpool` (or
`anyio.to_thread.run_sync`):

- every ChromaDB client call;
- `git clone` (a `subprocess` call);
- PDF text extraction with `pypdf`;
- HTML parsing with BeautifulSoup;
- zip extraction and file reads and writes in `UPLOAD_DIR`.

HTTP calls to Infinity, Ollama and web pages use `httpx.AsyncClient` and need no threadpool.

#### 4.3.4 Step 0: the pooling check

We have not confirmed that Infinity applies last-token pooling to gte-Qwen2. If it applies mean
pooling, the embedding comparison is invalid. `scripts/check_embeddings.py` checks it before any
gte-Qwen2 profile is ingested:

1. Read `modules.json` and `1_Pooling/config.json` in the Hugging Face repo of each model. Expect
   `pooling_mode_lasttoken: true` for gte-Qwen2 and `pooling_mode_mean_tokens: true` for MiniLM.
   Confirm that `Alibaba-NLP/gte-Qwen2-1.5B-instruct` still exists.
2. Embed 10 sentences of mixed length with `sentence-transformers` (the reference) and through
   Infinity. Send them through Infinity **as one batch**, because a last-token padding bug only
   shows up in batches.
3. Pass: for every sentence, the cosine similarity between the two vectors is ≥ 0.999. The
   dimension is 384 for MiniLM and 1536 for gte-Qwen2.
4. For gte-Qwen2, prefix the queries with the profile's `query_prefix` in both paths.

If it fails: try another pinned Infinity version. If that also fails, record the result in this
document. Don't switch to another model without saying so. The reference run needs about 7 GB of RAM, so run it on a laptop. Install `sentence-transformers`, `torch` and `httpx` in a separate virtual environment for it. They are not in `backend/requirements.txt`.

### 4.4 The configuration split: ingestion time vs. query time

| Setting | Decided at | Stored in | Can change without re-ingesting? |
|---|---|---|---|
| Chunking configuration (per resource type) | Ingestion | `ingestion_profiles.chunking` | No: create a new profile |
| Embedding model (+ `query_prefix`) | Ingestion | `ingestion_profiles` | No: create a new profile |
| Similarity threshold | Query | Request (`/rag/compare`) or `course_rag_settings` | Yes |
| System prompt | Query | Request or `course_rag_settings` | Yes |
| Generation model | Query | Request or `course_rag_settings` | Yes |

#### 4.4.1 `ingestion_profiles`

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `course_id` | FK `courses.id`, `ON DELETE CASCADE` | |
| `name` | String(40) | Regex `^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$`. Unique with `course_id`. |
| `embedding_model` | String(200) | Must be in Infinity's `GET /models` list when the profile is created (else 422) |
| `query_prefix` | Text, default `""` | Put before the question text when embedding a query. Not used for documents. |
| `chunking` | JSON | Shape below |
| `created_by_user_id`, `created_at` | | |

A profile is immutable after creation. The collection name is `c{course_id}-{name}`. It fits
ChromaDB's rules (3–63 characters, `[a-zA-Z0-9._-]`, starts and ends with a letter or digit).
Deleting a profile deletes its collection and its `resource_ingestions` rows. Deleting the
course's active profile returns 409.

When a profile is created, nothing is ingested yet. Staff then sync each resource (and the Q&A
history) into it.

`chunking` JSON, one entry per type that can need a fallback chunker. Historical Q&A is never
chunked and has no entry.

```json
{
  "web":      {"method": "sliding_window", "chunk_size": 180, "chunk_overlap": 30},
  "markdown": {"method": "sliding_window", "chunk_size": 180, "chunk_overlap": 30},
  "pdf":      {"method": "sliding_window", "chunk_size": 180, "chunk_overlap": 30}
}
```

A semantic entry looks like this:

```json
{"method": "semantic", "unit": "sentence", "similarity_threshold": 0.6, "max_size": 180,
 "fallback": {"chunk_size": 120, "chunk_overlap": 20}}
```

Sizes count whitespace-separated words, not model tokens. This is an approximation. MiniLM
truncates input at 256 word-piece tokens, which is about 190 English words, so 180 words stays under the limit for English prose. Code, URLs and tables use more tokens per
word, so a chunk of them can be longer than the model reads. There is no token-based guard
(section 5).

**Validation.** The `chunking` JSON is validated by the Pydantic models in `schemas/rag.py`:
`method` is required; `chunk_size`, `max_size` and `fallback.chunk_size` are 20–500 words;
`0 ≤ chunk_overlap < chunk_size`; unknown keys are rejected; a `semantic` entry needs a
`fallback` and `unit = "sentence"`. Each of `web`, `markdown` and `pdf` may use either method.

#### 4.4.2 Chunking: structural split first, fallback chunker second

The **structural split** is the same in every profile:

| Type | Structural unit |
|---|---|
| Web page | Section: one `h1`–`h4` heading plus the text after it, up to the next `h1`–`h4` heading **of any level** (an `h2` section stops at its first `h3`; no text is duplicated). Text before the first heading is its own section with `heading_path = ""`. The heading text is the first line of the chunk text and the last part of `heading_path`. Both sample pages are built from `h2`/`h3` sections and `li` lists. |
| Markdown | Section: one ATX heading (`#` to `####`) and its lines, up to the next ATX heading of any level. Text before the first heading is its own section. Headings inside fenced code blocks don't count. Setext headings (`===`/`---` underlines) are treated as plain text. Each section keeps its line range, heading line included. |
| PDF | Page (pypdf, one unit per page) |
| Historical Q&A | One thread (4.6.5) |

The **fallback chunker** from the profile runs only on a unit larger than its size limit:

- `sliding_window`: windows of `chunk_size` words; each window starts `chunk_size -
  chunk_overlap` words after the one before.
- `semantic`: split the unit into sentences with the regex `(?<=[.!?])\s+`, and also at every
  line break (list items and table rows become separate units). Embed the sentences with the
  profile's model, 16 per Infinity request. Compare each sentence with the sentence right before it (not with the span so far). Merge it into the current span while that cosine similarity is ≥ `similarity_threshold`; start a new span when it drops. Sentences from the same line join with a space; sentences from different lines stay on different lines. Each sentence remembers its source line (markdown) or page (PDF), so a span's line range runs from its first to its last sentence. Spans grow only by
  that rule, never cut at `max_size`. After merging, any span longer than `max_size` words is
  split with `sliding_window` using the `fallback` settings; spans at or under `max_size` stay
  whole.
- "Larger than its size limit" means more words than `chunk_size` (sliding window) or
  `max_size` (semantic).

Sliding windows run over words but keep the line breaks between them, so a window's text still
has one line per block. Every sub-chunk of a section starts with the section's heading line
(the heading isn't counted toward `chunk_size`), so each chunk carries its context.

For markdown, each sub-chunk keeps its own `line_start` and `line_end`. The code splits each line on whitespace and remembers the source line of every word, then joins the words back into lines for the chunk text. A chunk that is a whole section keeps its heading line in its range; a sub-chunk's range covers only its own body lines. For PDF, sub-chunks keep the page number.

**Details that decide the output:**

- **Markdown lines.** Decode the file as UTF-8 (a file that is not valid UTF-8 is skipped and listed in the ingestion `error`). Replace `\r\n` and `\r` with `\n`, then split on `\n` only. Do not use `str.splitlines()`: it also splits on form feed and U+2028, which would shift the line numbers GitLab shows. Blank lines are dropped from the chunk text, but the line numbers of the other lines stay true.
- **ATX headings.** Up to 3 spaces of indent, 1 to 4 `#`, then a space or tab, then optional closing `#`s. `#hashtag` is text. Levels 5 and 6 are text.
- **Skipped levels.** `heading_path` contains only the headings that exist: an `h1` followed by an `h3` gives `H1 > H3`.
- **Empty units.** A unit with no body line (a heading with nothing under it, or a PDF page with no text) makes no chunk.
- **Size counting.** The heading is not counted toward the limit, but every sub-chunk repeats it, so a chunk can be longer than the limit by the length of the heading. There is no minimum size. Windows start every `chunk_size - chunk_overlap` words, and the last window ends exactly at the last word, so each window holds at least one word that no earlier window holds.
- **PDF.** A page with no text is skipped. A PDF that `pypdf` cannot open (encrypted or damaged) is skipped and its path is listed in the ingestion `error`. The sync still succeeds if the other files give chunks (4.6.4).

#### 4.4.3 The profiles we create

Eval course:

| Profile | Embedding model | `query_prefix` | Chunking |
|---|---|---|---|
| `sliding-window` (baseline) | `sentence-transformers/all-MiniLM-L6-v2` | `""` | All three types: `sliding_window`, 180 / 30 |
| `type-tailored` | same | `""` | Web: `semantic`, max 180, fallback 120/20 (prose sections with uneven length). Markdown: `sliding_window` 180/30 (sections are already short and well marked). PDF: `sliding_window` 120/20 (slide pages are short and dense). These are starting values. |
| `embedding-alt` | `Alibaba-NLP/gte-Qwen2-1.5B-instruct` | `Instruct: Given a student question about a course, retrieve passages that answer it\nQuery: ` | Same as `sliding-window` |

Demo course: one profile, `sliding-window`, with the baseline settings.

#### 4.4.4 `course_rag_settings`

| Column | Type | Notes |
|---|---|---|
| `course_id` | PK, FK `courses.id`, `ON DELETE CASCADE` | |
| `enabled` | bool, default false | No row also means disabled |
| `active_profile_id` | FK `ingestion_profiles.id`, nullable, `ON DELETE SET NULL` | Must belong to the same course (checked on save, 422) |
| `similarity_threshold` | float, 0–1 | |
| `system_prompt` | Text | Prefilled in the UI with the baseline guardrail (4.5.3) |
| `generation_model` | String(100) | Must be in Ollama's `GET /api/tags` on save (422 otherwise) |
| `updated_by_user_id`, `updated_at` | | |

If staff save a prompt that doesn't contain the baseline guardrail sentence, the UI shows a
warning. It doesn't block the save.

### 4.5 `POST /api/courses/{course_id}/rag/compare`

#### 4.5.1 Contract (fixed; the harness depends on it)

Permission: `require_course_staff`. A global admin counts as staff. The harness logs in as an
admin.

Request (`ConfigDict(extra="forbid")`):

| Field | Type | Validation |
|---|---|---|
| `question` | str | 1–2000 characters |
| `ingestion_profile` | str | Profile name in this course |
| `similarity_threshold` | float | 0.0–1.0 |
| `system_prompt` | str | 1–10,000 characters. Used verbatim. |
| `generation_model` | str | 1–100 characters. An Ollama tag. |

Response:

```json
{
  "matched": true,
  "retrieved_chunks": [
    {"resource_type": "syllabus", "source_url": "...", "similarity_score": 0.83, "text": "..."}
  ],
  "answer": "string, or null if matched is false",
  "metrics": {"embedding_time_ms": 120, "retrieval_time_ms": 15,
              "generation_time_ms": 900, "cpu_percent": 45.2}
}
```

Errors (`{"error": …, "message": …}` through the existing handlers):

| Case | Status | `error` |
|---|---|---|
| Caller isn't staff in this course | 403 / 404 (existing dependency) | `FORBIDDEN` / `NOT_FOUND` |
| Request body fails validation (missing field, extra field, out of range) | 422 | `VALIDATION_ERROR` (existing handler) |
| Profile name not found in this course | 404 | `NOT_FOUND` |
| Profile's collection is empty or doesn't exist (nothing ingested yet) | 409 | `CONFLICT` |
| `generation_model` not in Ollama's `/api/tags` | 422 | `MODEL_NOT_AVAILABLE` |
| The profile's `embedding_model` is no longer in Infinity's `/models` | 422 | `MODEL_NOT_AVAILABLE` |
| Ollama, Infinity or ChromaDB unreachable | 503 | `SERVICE_UNAVAILABLE` |

**Order of checks.** (1) Profile name: 404. (2) Collection missing or empty: 409. (3) A service
is unreachable: 503. (4) Model checks: 422. Request validation (422 `VALIDATION_ERROR`) comes
before all of these.

**Dry run.** Apart from the auth dependency's access check, the endpoint reads only the profile
row from MySQL. It ends the read
transaction (`await db.rollback()`) before it calls the RAG services. It never creates a
`Question` or `Post` row and never writes to ChromaDB. It never pulls a model and never falls
back to another model.

#### 4.5.2 `run_pipeline`

`run_pipeline(course_id, profile, question, threshold, system_prompt, generation_model) ->
PipelineResult(matched, chunks, answer, metrics)`:

1. Take `t0 = psutil.cpu_times()` (a snapshot; no shared state, unlike
   `psutil.cpu_percent(interval=None)`, whose module-wide baseline overlapping calls would reset).
2. Use `get_collection` (never `get_or_create_collection`) and count the collection. Missing or empty → `ConflictError` (409). Then check `generation_model` against Ollama `GET /api/tags` (exact tag match, `qwen2.5:1.5b`).
   Missing → `ModelNotAvailableError`. Check `profile.embedding_model` against Infinity
   `GET /models`. Missing → `ModelNotAvailableError`. If Infinity doesn't answer (still
   starting or loading models) → `ServiceUnavailableError` (503), not 422.
3. Embed `profile.query_prefix + question` with `profile.embedding_model`. Record
   `embedding_time_ms`.
4. Query collection `c{course_id}-{profile.name}` for `n_results = min(RAG_TOP_K, count)` results (`RAG_TOP_K` = 4), with documents,
   metadatas and distances. Record `retrieval_time_ms`.
5. `similarity_score = 1 - distance`. Keep only chunks with score ≥ `threshold`. A score below 0 is never kept, even at threshold 0.
   `matched = len(kept) > 0`. `retrieved_chunks` in the response is this kept list, minus any
   chunk that the context budget drops in step 7, so it shows exactly the context the model saw.
6. If not matched: `answer = null`, `generation_time_ms = 0`. Skip to step 9.
7. Build the prompt (4.5.3), applying the context budget (4.3.2). A chunk that the budget
   drops is removed from `chunks` too. `matched` doesn't change: the budget always keeps at least one chunk. Call Ollama
   `/api/chat`. Record `generation_time_ms`.
8. `answer` = the model's message content, trimmed.
9. Take `t1 = psutil.cpu_times()`. `cpu_percent = 100 × (busy(t1) − busy(t0)) / (total(t1) −
   total(t0))`, where `total` is the sum of all fields and `busy = total − idle − iowait`; `0.0`
   if the total didn't change. This is the host-wide average CPU over the call. Inside Docker,
   `/proc/stat` shows the whole host, so the number includes Ollama's and Infinity's CPU.

The auto-answer builds citations from `chunks` (4.1.5). Compare returns `source_url` as stored
in the metadata (4.1.3).

#### 4.5.3 Prompt construction

System message: the `system_prompt` text, verbatim. The baseline guardrail is:

> Only use the information provided in the tagged context to answer questions. If the context
> does not contain enough information to answer, say so rather than guessing.

User message:

```
<context>
<syllabus source="{source_url}" section="{heading_path}">…chunk text…</syllabus>
<schedule source="{source_url}" section="{heading_path}">…</schedule>
<repo_markdown file="{file_path}" lines="{line_start}-{line_end}">…</repo_markdown>
<repo_pdf file="{file_path}" page="{page}">…</repo_pdf>
<qa_thread title="{title}">…</qa_thread>
</context>

Question: {question}
```

Chunks appear in order of score. In chunk text, in the question and in attribute values, `</` is replaced with `<\/`, so retrieved text can't close a tag early. In attribute values (`source`, `section`, `file`, `title`), `&`, `<`, `>` and `"` are also escaped with `html.escape(value, quote=True)`. `/rag/compare` returns `text` as stored, before this escaping.

### 4.6 Ingestion

#### 4.6.1 Tables

`resources`:

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `course_id` | FK, cascade | |
| `resource_type` | enum `SYLLABUS`, `SCHEDULE`, `REPOSITORY`, `HISTORICAL_QA` | One `HISTORICAL_QA` row per course at most |
| `origin` | enum `URL`, `UPLOAD`, `BOARD` | |
| `url` | String(1000), nullable | Fetch or clone URL (`URL` origin) |
| `original_location` | String(1000), nullable | Required for `UPLOAD` |
| `display_name` | String(200) | |
| `upload_path` | String(500), nullable | Stored file under `UPLOAD_DIR/{resource_id}/` |
| `created_by_user_id`, `created_at` | | |

`resource_ingestions` (one row per resource × profile, overwritten on every sync):

| Column | Type |
|---|---|
| `id` | int PK |
| `resource_id` | FK, cascade |
| `profile_id` | FK, cascade |
| `status` | enum `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED` |
| `chunk_count` | int |
| `commit_sha` | String(40), nullable |
| `error` | Text, nullable (never contains the token) |
| `started_at`, `finished_at` | DateTime |

Unique `(resource_id, profile_id)`.

#### 4.6.2 Endpoints (all `require_course_staff`, under `/api/courses/{course_id}/rag`)

| Endpoint | Request | Response | Errors |
|---|---|---|---|
| `GET /embedding-models` | — | `{"models": [str]}` from Infinity | 503 |
| `GET /profiles` | — | `[ProfileOut]` | |
| `POST /profiles` | `{name, embedding_model, query_prefix = "", chunking}`; `chunking` must have `web`, `markdown`, `pdf` entries in one of the two shapes in 4.4.1. Validation: the Pydantic models in `schemas/rag.py` (4.4.1): sizes (`chunk_size`, `max_size`, `fallback.chunk_size`) 20–500 words, unknown keys rejected, `method` required, `semantic` needs a `fallback`, `0 ≤ chunk_overlap < chunk_size`, `unit` must be `"sentence"`, the semantic `similarity_threshold` (a chunking setting, unrelated to the retrieval threshold) in 0–1. | `201 ProfileOut`. Creates the ChromaDB collection (cosine). Ingests nothing. | 409 duplicate name; 422 bad name, unknown model, bad `chunking` |
| `DELETE /profiles/{id}` | — | 204. Deletes the collection and its `resource_ingestions` rows. | 409 if it is the active profile, or if any of its ingestions is `PENDING`/`RUNNING` |
| `GET /resources` | — | `[ResourceOut]`, each with `ingestions: [IngestionOut]` | |
| `POST /resources` | `{resource_type, url, display_name}`; `resource_type` ∈ `SYLLABUS`, `SCHEDULE`, `REPOSITORY` | `201 ResourceOut`. `URL` origin. Doesn't start a sync. | 422 for `HISTORICAL_QA`, a URL that fails 4.6.3's checks, or a non-http(s) URL; 409 if the course already has a resource with the same type and URL |
| `POST /resources/upload` | Multipart: `resource_type`, `display_name`, `original_location`, `file`. HTML for syllabus/schedule; `.zip` for repositories. Read with `read_upload_capped(file, max_bytes=50 MB)`. The file type is decided by the extension (`.html`, `.htm` or `.zip`). The stored name is fixed (`source.html` or `source.zip`), never the client's file name. An upload can't be replaced: delete the resource and upload again. | `201 ResourceOut`. Doesn't start a sync. | 413 too large; 422 missing or non-http(s) `original_location`, or wrong file type |
| `DELETE /resources/{id}` | — | 204. Deletes the chunks from every profile's collection, the stored file and the row. | 409 if any of its ingestions is `PENDING`/`RUNNING` |
| `POST /resources/{id}/sync` | `{profile_ids: [int]}` (at least one) | 202 `[IngestionOut]`. Sets those rows to `PENDING`, schedules one task for the whole call, which fetches the source once (4.6.4). This is re-sync: it doesn't delete and re-add the resource. | 409 if any requested row is already `PENDING`/`RUNNING` (nothing is scheduled); 404 unknown profile; 422 if `profile_ids` has a duplicate |
| `POST /qa-history/sync` | `{profile_ids: [int]}` | Creates the course's `HISTORICAL_QA` resource if missing, then works like `/sync` | same as `/sync` |
| `GET /settings` | — | `SettingsOut`; if no row exists, the defaults below with `enabled = false` | |
| `PUT /settings` | Full `SettingsIn` (all five fields) | `SettingsOut`. Creates the row if missing (upsert). | 422 profile from another course, unknown model, or `enabled = true` without an active profile |
| `POST /compare` | Section 4.5 | | |

Every endpoint that takes a resource ID or a profile ID loads it together with the `course_id` in the path. An ID that belongs to another course gets 404.

Shapes:

- `ProfileOut`: `id, name, embedding_model, query_prefix, chunking, created_at`.
- `ResourceOut`: `id, resource_type, origin, url, original_location, display_name, created_at, ingestions`.
- `IngestionOut`: `profile_id, profile_name, status, chunk_count, commit_sha, error, started_at, finished_at`.
- `SettingsIn` / `SettingsOut`: `enabled: bool`, `active_profile_id: int | null`,
  `similarity_threshold: float (0–1)`, `system_prompt: str (1–10,000)`, `generation_model: str`.
  Defaults when no row exists: `enabled = false`, `active_profile_id = null`,
  `similarity_threshold = DEFAULT_SIMILARITY_THRESHOLD`, `system_prompt = BASELINE_GUARDRAIL`,
  `generation_model = DEFAULT_GENERATION_MODEL` (all from `services/rag_defaults.py`). The table columns are `NOT NULL`
  except `active_profile_id`.

Plus `POST /api/courses/{course_id}/questions/{question_id}/ai-answer` (4.2.4).

#### 4.6.3 Fetching and normalizing

- **URL safety** (`url_safety.py`). The backend can reach internal services (`chromadb`,
  `ollama`, `mysql`, …), so a staff-entered URL must not point at them.
  - `check_fetch_url` (syllabus, schedule): scheme `https` (also `http` when `APP_ENV` is
    development). Reject a URL with user information (`user:pass@`). Resolve the host and reject it unless every resolved address is global (`ipaddress.ip_address(...).is_global`; unwrap an IPv4-mapped IPv6 address first). Reject hosts without a dot (Compose service names). Checked when the resource is created **and** before every fetch.
  - Redirects are followed by hand, at most 5, and every hop's URL goes through
    `check_fetch_url` again.
  - `check_repo_url` (repositories): `https` only, no port, and the host must equal `GITLAB_HOST`
    (new setting, default `gitlab.com`), because the token and the `/-/blob/` link rules
    are GitLab-specific. Other hosts get 422. If `GITLAB_TOKEN` is empty, the clone runs without
    credentials (works for public repositories; a private one fails and the row shows the git error). `check_repo_url` also runs again before every clone.
  - The host is resolved once for the check and again when `httpx` connects, so a DNS rebinding attack could still reach a private address. Only staff can register URLs, so we accept this (section 5).
- **Web page from a URL**: `httpx` GET (redirects as above), 30 s timeout, at most 10 MB, `text/html` only. Each sync fetches the page again. A status other than 200, or another content type, makes the ingestion `FAILED` with a short message (`HTTP 404`, `Not an HTML page`). A page that needs JavaScript or a login gives little or no text and ends as `FAILED` (`No text found`).
- **Web page upload**: stored once at upload time; each sync reads the stored file. The bytes go straight to BeautifulSoup, which detects the character set.
- **HTML normalization** (BeautifulSoup, in the threadpool). The goal is text as close as possible
  to what the browser renders, so the Text Fragment anchors match.
  1. Remove `script`, `style`, `noscript`, `template`, `nav`, `footer`, `aside`, elements with the
     `hidden` attribute or `aria-hidden="true"`, and every `header` that contains no `h1`–`h4`.
     (A `header` that holds the page title stays.)
  2. Walk the remaining elements in document order. Each `h1`–`h4` starts a new section (4.4.2).
     `h5` and `h6` are ordinary blocks.
  3. A **line** is the text of a *leaf block*: a block element with no block element inside it. The
     block elements are `p`, `li`, `dd`, `dt`, `tr`, `pre`, `blockquote`, `div`, `section`,
     `article`, `figcaption`, `summary`, `caption`, `h5` and `h6`. For `li > p` the line comes from
     the `p`; the `li` gives no second line. A `tr` is one line (its cells joined with a space).
  4. Text that sits directly inside a block that also has block children, or directly in `body` or
     `main`, becomes its own line (an anonymous block) in document order. A `<br>` ends the line
     it is in and starts a new one.
  5. Join the text of each leaf block as the browser would: text inside an inline tag (`a`, `b`,
     `em`, `span`, `code`, ...) joins with no added space (`wor<b>ld</b>` is `world`), and any other
     container tag (`td`, `th`, ...) sets its text apart with a space. Inside a line, decode
     entities, collapse whitespace runs to one space (so `pre` formatting is lost), and apply Unicode NFC
     normalization. Lines are joined with `\n`. A line with no text is dropped.
- **Repository clone**: in the threadpool, `git clone --depth 1` to a temporary directory, with
  `GIT_TERMINAL_PROMPT=0` and a 120 s timeout. The URL becomes
  `https://oauth2:{GITLAB_TOKEN}@{host}/{path}.git`. The token comes only from the `GITLAB_TOKEN`
  environment variable. It is never stored in the database and never logged; logs and errors use
  the URL without the token, and git's output is scrubbed (the token is replaced by `***`) before it
  is stored. While `git` runs, the token is visible in the process arguments inside the backend
  container only; we accept this (section 5). Read the `HEAD` SHA. Walk the tree and keep files
  whose extension is `.md` or `.pdf` (case-insensitive). Skip `.git`, every directory whose name
  starts with `.`, `node_modules`, `vendor` and `__MACOSX`, and every file whose name starts with
  `._` (macOS zip junk). Skip a file larger than 5 MB, a Git LFS pointer file (its text starts with
  `version https://git-lfs`) and a markdown file that is not valid UTF-8 (the skipped files are
  listed in the ingestion `error`). More than 500 kept files makes the
  ingestion `FAILED` (`Too many files`). Delete the directory in a `finally`.
- **Repository zip upload**: extract in the threadpool. Reject an entry with an absolute path or
  `..`, and reject symbolic links. Allow at most 2000 entries. If the total uncompressed size is
  over 100 MB, the ingestion is `FAILED` and nothing is kept. Apply the same file filters as the
  clone (extension, skipped directories, 5 MB per file, at most 500 files). A PDF has at most 300
  pages; a longer one is skipped and listed in the ingestion `error`.

#### 4.6.4 The ingestion task

`ingestion_service.ingest_task(resource_id, profile_ids)` is scheduled by `BackgroundTasks`, once
per sync call. It fetches the source **once** and ingests it into each selected profile, one after
the other. Every profile therefore gets the same page version or commit, which the
one-factor-at-a-time comparison needs.

1. Acquire a process-wide `asyncio.Lock`, so only one ingestion runs at a time and they don't
   compete for CPU. (Answer tasks and compare calls don't take this lock; see 4.8.) Run the rest
   inside `asyncio.wait_for(..., 1800)`. If 30 minutes pass, mark every row that is not finished
   `FAILED` (`Timed out`), so the lock is always released.
2. Load the resource and the profiles. If the resource or a profile no longer exists (the course
   was deleted while the task waited): stop without writing anything. Otherwise set the rows to
   `RUNNING` and commit (short session). The delete endpoints return 409 while a row is `PENDING`
   or `RUNNING`, so only deleting the whole course can reach the stop case. The task uses
   `get_collection`, never `get_or_create_collection`, so it can never recreate a deleted
   collection.
3. Fetch the content once (4.6.3) or select the Q&A threads (4.6.5). Run the structural split once
   (it is the same in every profile). If a resource that is not Q&A gives no units, mark every
   row `FAILED` (`No text found`) and stop.
4. For each profile, in order. A failure in one profile does not stop the others:
   1. Run the profile's fallback chunker on each unit (4.4.2) and build each chunk's metadata,
      including the fragment anchors for `URL`-origin web pages (4.1.4). More than 5000 chunks
      makes this profile `FAILED` (`Too many chunks`).
   2. Embed the chunks through Infinity, 16 per request. One failed request fails this profile.
   3. In ChromaDB: list the resource's old IDs (`get(where={"resource_id": id}, include=[])`),
      `upsert` the new chunks in batches of at most `client.get_max_batch_size()` (IDs are
      deterministic, 4.1.2), then `delete(ids=old − new)`. The old chunks stay until the new ones
      are written, so a failure midway never leaves the resource empty. If there are no chunks
      (e.g. no Q&A thread qualifies yet), skip the upsert (ChromaDB rejects an empty list), delete
      the old IDs, and record `chunk_count = 0` with `SUCCEEDED`.
   4. Set `SUCCEEDED`, `chunk_count`, `commit_sha`, `finished_at`, and commit.
   5. On any exception: set `FAILED` with a short `error` and commit. The `error` is at most 500
      characters, and the token is replaced by `***` in it.
5. In a `finally`: delete the temporary clone directory.

Between the upsert and the delete of stale IDs a query can see a few old chunks next to the new
ones. This lasts seconds and is accepted.

#### 4.6.5 Historical Q&A

A thread is ingested if it is in the course **and** one of these is true:

- it has an `ANSWER` post with `is_accepted = true`; or
- `status = 'CLOSED'` and it has an `ANSWER` post with `author_role = 'STAFF'`.

The answer used is the accepted `ANSWER` if there is one. Otherwise it is the latest `STAFF`
`ANSWER` by `created_at`. An AI post is only used when staff accepted it. Unaccepted AI posts are
never used, so the system never cites its own unverified answers. Follow-ups are not used. The board has no private threads, anonymous posts, or deleted or hidden posts, so every thread of the course that meets the rule is eligible. Author names are not part of the text. If a thread somehow has more than one accepted answer, the latest one is used.

One thread gives exactly one chunk, with ID `qa:{question_id}`:

- **Embedded text:** `title + "\n\n" + body` of the question only. MiniLM truncates long input.
  A new question also matches an old question better than it matches an old question plus its
  answer.
- **Document text (sent to the LLM):** `Q: {title}\n{body}\n\nA: {answer body}`, capped at 600 words. If it is longer, the answer is cut first, then the question body, and the text ends with ` …`.

Q&A is synced only when staff click "Sync Q&A history" (`POST /qa-history/sync`). A sync
rebuilds all of the course's Q&A chunks in the chosen profiles. A thread that is closed or
accepted after the last sync isn't retrievable until the next sync. Run a sync after
`scripts/seed_demo.py` and after creating a profile.

### 4.7 Auto-answer flow, end to end

1. A student posts a question. `create_question` commits it and returns the response.
2. After the response is sent, `answer_question_task` runs (4.2.4).
3. If a chunk scores at or above the course threshold, and the answer is not a refusal, an AI
   post with citations appears in the thread, usually within 10–60 s.
4. Otherwise nothing is posted. The question waits for a human.
5. Staff can accept the AI post, or retry the AI answer if it never appeared.

### 4.8 Background work: failure handling

`BackgroundTasks` run in the backend process. **The backend must run exactly one uvicorn
worker** (no `--workers` flag, in development and in `docker-compose.prod.yml`). The ingestion
lock and `ANSWERS_IN_FLIGHT` are in-process, so they only work with one worker.
In `docker-compose.prod.yml` uvicorn also runs with `--proxy-headers --forwarded-allow-ips='*'`, so the login rate limit counts each client's real address, not the nginx container's. Only nginx can reach the backend, so trusting the header is safe.

A restart (a deploy, a crash, or `--reload` in development) kills running tasks. Mitigations:

- **Startup cleanup.** In `bootstrap.py`, after the schema exists: set every
  `resource_ingestions` row in `PENDING` or `RUNNING` to `FAILED` with
  `error = "Interrupted by restart"`. The staff UI then shows the truth, and staff can re-sync.
- **Retry.** Ingestion: the re-sync button. AI answers: the "Retry AI answer" endpoint and
  button (4.2.4).
- **Operational rule.** Don't redeploy while an ingestion runs on the VM. Every deploy
  restarts the backend.
- **Warm-up.** After pulling or restarting Ollama, send one `/rag/compare` call for each
  generation model and wait for it, before the harness runs. The first call loads the model and
  can be slow.
- **Order on the VM.** Ingest every profile first. Then run the harness. Don't use the VM for
  anything else during the harness run, so the CPU metrics aren't skewed.

### 4.9 Tests

Integration tests (`tests/integration/` at the repository root, next to the existing
`test_qa_flow.py` and `test_security.py`, against the live stack). They reuse the existing
`tests/integration/conftest.py` login fixtures and add one session fixture in the same file:
it creates a fresh course with a staff user, a student and an outsider, a `sliding-window`
profile, and one uploaded syllabus synced into it, and enables RAG with `qwen2.5:1.5b`. The
stack must already have that model pulled and MiniLM loaded in Infinity. They assert behavior,
including errors and access control:

- `test_rag_ingestion.py`
  - A staff member uploads an HTML syllabus with an original location; a sync reaches
    `SUCCEEDED`; `chunk_count > 0`.
  - A sync into a second profile creates a separate collection, and the first profile's
    content is unchanged.
  - A re-sync of the same resource replaces its chunks; the count isn't doubled.
  - A second sync request while the first is `PENDING`/`RUNNING` gets 409; deleting the resource during a sync gets 409. The sync endpoint sets the rows to `PENDING` before it returns, so a second request sent right after the first always sees `PENDING`. The test needs no slow ingestion.
  - Registering `http://chromadb:8000/` or `http://127.0.0.1/` as a syllabus URL gets 422.
  - A student gets 403 or 404 on every `/rag/...` endpoint. A user from another course gets 404.
  - An upload without an original location gets 422. A zip with a `..` entry is rejected.
  - Q&A sync ingests a thread with an accepted answer, and skips an open thread with no
    accepted answer.
- `test_rag_answering.py`
  - A question that matches ingested content gets an `AI` `ANSWER` post with at least one
    citation (poll every 2 s for up to 180 s).
  - An unrelated question gets no AI post (wait 60 s, then assert).
  - Staff accept the AI post through the existing accept endpoint; `is_accepted` becomes true.
  - Retry returns 409 when an AI post already exists.
  - Two retries sent at the same time produce at most one AI post.
  - A course with RAG disabled gets no AI post.
- `test_rag_compare.py`
  - The response has exactly the contract fields, with the right types.
  - The `Question` and `Post` counts for the course are the same before and after compare
    calls.
  - An unknown model gets 422 `MODEL_NOT_AVAILABLE`. An unknown profile gets 404.
  - A student gets 403.
  - A question unrelated to the course ("What is the capital of France?") at threshold 0.99
    gives `matched: false`, `answer: null`, `retrieved_chunks: []`. (Not 1.0: a question that
    repeats an ingested Q&A thread word for word can score 1.0.)

Unit tests (`tests/unit/`): markdown section split with line ranges (including headings inside
code fences), the sliding window with overlap, Text Fragment encoding of `-`, `,` and `&`, the GitLab URL rules in `build_citation`, URL safety (private and IPv4-mapped addresses, user information, redirect hops), and HTML normalization (nested blocks, `<br>`, a `header` that holds the title).

Manual check before a release: open 5 syllabus and schedule citations from the demo course in
Chrome and Firefox and confirm the highlight. Record the result in the pull request.

The existing tests stay unchanged and must still pass.

### 4.10 Evaluation setup

**Courses.**

- **Eval course** = the seeded "AI-Assisted Software Development" course. It must be this
  course, because ground-truth questions q12 and q13 come from its seeded threads. Its
  `course_id` on the VM goes into `eval/configs.json`.
  - Uploads: `syllabus.html` (`SYLLABUS`) and `schedule.html` (`SCHEDULE`) with GitLab blob URLs
    as original locations, and the `eval/sample_data/repo/` zip (`REPOSITORY`) (4.1.3).
  - Q&A history synced.
  - Profiles: `sliding-window`, `type-tailored`, `embedding-alt` (4.4.3).
  - Auto-answer enabled with the baseline settings. Enable it **after** `scripts/seed_demo.py` has run; otherwise each seeded question starts an AI job.
  - `scripts/seed_demo.py` already (no change needed) marks some seeded threads accepted and
    closes others through the normal API, so the Q&A sync
    has threads that meet 4.6.5's rule. Check after the first sync that the threads behind q12
    and q13 were ingested (`chunk_count`, or a compare call with their wording).
- **Demo course** = a new course for the live resources, created by an admin in the existing
  admin app (Courses page), like any other course. The live syllabus and schedule are
  registered by URL, so their citations highlight the passage. A course repository can be
  registered by URL (clone). Auto-answer is enabled.

**Calibration.** `eval/calibration.json` holds our own questions, kept separate from
`ground_truth.json` so we don't tune on the test set: about 15 in-scope questions (worded
differently from the ground truth) and 10 out-of-scope questions. `eval/calibrate.py` sends
them to `/rag/compare` on the baseline profile at threshold 0 and prints the top-1 scores. A chunk with a negative score is never kept, so a question whose best chunk scores below 0 prints `none` and counts as 0.

- Default threshold: between the highest out-of-scope score and the lowest correct in-scope
  score. If the two ranges overlap, take the value with the fewest errors and record the overlap.
- Second threshold for the threshold axis: a value that changes `matched` for several
  questions, so the comparison shows a real behavioral difference (axis 3).

**Calibration result (2026-10-22, baseline profile on the VM, 14 in-scope and 10 out-of-scope
questions, measured on an earlier and larger version of the evaluation corpus; re-run
`eval/calibrate.py` on the current corpus before relying on the exact numbers).** The lowest in-scope top-1 score is 0.315 and the highest out-of-scope score is 0.440,
so the ranges overlap. Errors at each value: 0.33 to 0.38 give 2 errors (one on-topic question
unanswered, one off-topic question answered: "What time does the library close?" at 0.440);
0.45 gives 5 errors (5 on-topic questions unanswered, 0 wrong answers). Chosen values: default
**0.36**, second threshold for axis 3 **0.45** (changed to 0.54 on 2026-10-24: every
ground-truth question scored at least 0.486, so 0.45 changed nothing in the report; 0.54 changed
`matched` for three questions and stayed 0.010 below the lowest question that stays answered). The sample is small, and the scores belong to the
MiniLM profile. A course that already saved its RAG settings keeps its saved threshold; change it
on the RAG settings page.

**`eval/configs.json`.** One baseline (`sliding-window`, the default threshold, the baseline
guardrail verbatim, `qwen2.5:1.5b`) and one comparison per axis, each changing exactly one
field. Two alternative system prompts. At least one other generation model, pulled on the VM.

---

## 5. Known limitations

- **q12 and q13 can never be retrieval hits.** Their `expected_source` is
  `"in-app thread (seeded by scripts/seed_demo.py)"`, and no URL contains that text. The best
  possible hit rate is 11/13. We don't change the harness or fake a `source_url`. The answers are
  still compared by hand.
- **One threshold doesn't fit all profiles.** MiniLM and gte-Qwen2, and different chunk sizes,
  produce different score ranges. The embedding and chunking comparisons use the baseline
  threshold, so they partly measure calibration. Any report of the results must say this.
- **Uploaded web pages have no highlight.** Their citations open the GitLab page without a
  fragment.
- **Text Fragment anchors aren't checked for uniqueness.** If the first 5 words also appear
  earlier on the page, the browser highlights the earlier place.
- **Anchors can span block elements.** If a chunk's first or last 5 words cross a block boundary
  (heading to paragraph, list item to list item), the browser may not match them. The link still
  opens the right page, with no highlight.
- **Answer tasks and compare calls share the CPU with ingestion.** The ingestion lock doesn't
  cover them. That's why 4.8 says to finish ingesting before running the harness.
- **Q&A isn't synced automatically.** Newly closed or accepted threads need a staff sync.
- **Restarts lose background tasks.** See 4.8.
- **Temperature 0 isn't fully deterministic.** A seed and temperature 0 reduce the variation
  between harness runs, but they don't remove it.
- **Word counts approximate token counts.** Code, URLs and tables use more tokens per word, so
  MiniLM can truncate such a chunk. There is no token-based guard.
- **The refusal rule is a heuristic.** It can skip a short answer whose first sentence says
  "not enough information" and then answers anyway. The sentence split can also miss an
  abbreviation followed by a capital letter ("Dr. Smith").
- **The backpressure cap is not a queue.** A fifth question while 4 tasks run gets no AI answer.
  Staff can use "Retry AI answer" later.


- **Stored citations keep their original URL.** A later change to the link format or to
  `FRONTEND_URL` doesn't change posts that already exist.
- **One `GITLAB_TOKEN` serves every course.** Staff of any course can ingest any repository the
  token can read. Use a read-only token that can read only the course repositories.
- **DNS rebinding.** The URL check and the fetch resolve the host separately (4.6.3). Only staff
  can register URLs.
- **The token is visible in `git`'s process arguments** inside the backend container while a
  clone runs. Errors and logs are scrubbed.
- **Deleting a course leaves ChromaDB collections and upload folders** behind. MySQL rows are
  removed by `ON DELETE CASCADE`.
- **Pages that need JavaScript or a login aren't supported.** They end as `FAILED`
  (`No text found`).

- **Resource limits.** `git clone` has a 120 s timeout but no size cap, so a very large repository can fill the disk. A crafted PDF of 5 MB or less can use much CPU, and a timeout cannot stop a thread that already runs. There is no cap on resources per course. Only staff can add resources, so we accept this.
- **Racing requests.** Two syncs for the same resource that start at the same moment can both pass the busy check. Two first `qa-history/sync` calls can create two `HISTORICAL_QA` rows (the oldest is used). Both need a double click or a script, and the result is wasted work, not wrong data.
- **Upload location is not fetched.** `original_location` of an upload only builds citation links, so it is checked for `http(s)` but not for private addresses.

## 6. Open items

- **Live course site URL** for the demo course's syllabus and schedule. Set it per deployment.
- ~~**Exact image tags**~~ Done in step 1: `ollama/ollama:0.40.3`,
  `michaelf34/infinity:0.0.77-cpu` (through `infinity/Dockerfile`), `chromadb/chroma:1.5.9` with
  `chromadb-client==1.5.9`.
- ~~**Step 0 result**~~ (4.3.4). PASS for both models, run on 2026-10-22 on the VM. All 10
  sentences have cosine 1.000000 for gte-Qwen2 (size 1536) and MiniLM (size 384). The Hugging Face
  configs show `pooling_mode_lasttoken` and `pooling_mode_mean_tokens`. Infinity was
  `michaelf34/infinity:0.0.77-cpu`. The reference used `transformers==4.49.0` and
  `sentence-transformers==3.3.1` (the versions inside that image). Newer `transformers` releases
  cannot run the gte-Qwen2 model code (`rope_theta`, then `DynamicCache.get_usable_length`).
  Infinity's torch engine also runs `sentence-transformers`, so the check confirms that Infinity
  applies each repo's pooling config, which is what 4.3.4 asks.
- ~~**Second generation model**~~ `qwen2.5:3b`, checked in the Ollama library on 2026-10-22. It
  is in `eval/configs.json` and must be pulled on the VM before the harness runs.

---

## 7. Revisions

Fresh-context reviews ("cold reads") read only this document and reported gaps. The document
was revised after each one.

**Cold read 1.** Gaps found, and what the revision added:

- Concurrency rules: 409 on a duplicate sync or a delete during ingestion, and a row lock against
  duplicate AI posts.
- URL safety for fetching and cloning (4.6.3).
- A "Context a new reader needs" section, so the document stands alone: the requirements, the five axes
  and the harness.
- Full endpoint schemas and the settings defaults (4.6.2).
- Unambiguous chunk IDs, section splitting and the semantic chunker (4.1.2, 4.4.2).
- One citation shape (4.1.4, 4.1.5).
- A CPU metric and timeouts that fit the harness.

**Cold read 2.** The file list in 2.3 was incomplete. The revision completed it.

**Cold read 3** (a brand-new session that read only this document) reported 52 gaps (ranked high, medium
and low). This revision fixed them as follows:

- **Citations (4.1):** a `heading` field, label rules, `source_url` rules, http(s)-only links,
  and a Q&A link that carries the course.
- **Chunking (4.4):** validation, the semantic chunker, markdown line numbering, ATX headings,
  empty units, size counting and PDF edge cases.
- **Ingestion (4.6):** HTML normalization, fetch failures, limits and timeouts, one fetch per
  sync, upsert then delete stale IDs, error scrubbing, upload rules, duplicate and cross-course
  resources, and a cap on Q&A text.
- **Answering and services (4.2, 4.3, 4.5):** the `create_ai_post` signature, skip rules, effects
  on existing behavior, retry feedback, backpressure, the refusal rule, prompt escaping, the
  context budget, error mapping and the order of checks.
- **Files and tests (2.3, 4.9, 4.10):** `conftest.py`, `.gitignore`, `html_sections.py`, the staff
  types, notes on CI and READMEs, test waits and the seed order.
- **Accepted limitations** moved to section 5.

**Changes made while implementing.** The document is updated first, then the code:

- Ingestion stores the Text Fragment anchors as plain words. `build_citation` encodes them at
  answer time, so an encoding fix needs no re-ingest (4.1.4).
- `citations.py` belongs to step 4, because it runs at answer time. Step 3 only writes the
  metadata fields in 4.1.2.
- Answer task cap from 20 to 4, because Ollama serves one chat at a time (4.2.4).
- Retry button and integration test wait 180 s instead of 120 s, longer than the slowest
  task (4.2.4, 4.9).
- Refusal rule checks the first sentence, not the first 200 characters (4.2.4).
- A chunk dropped by the context budget also leaves `retrieved_chunks` and the citations
  (4.3.2, 4.5.2).
- Ingestion review: `check_repo_url` rejects a port; `check_fetch_url` also rejects the
  NAT64 range; zip junk (`__MACOSX`, `._*`) and non-UTF-8 markdown are skipped; web text joins
  inline tags without extra spaces, so Text Fragment anchors match the browser (4.6.3).
- The Q&A resource lookup uses the oldest row if two exist, and a re-sync keeps the old
  `chunk_count` until the new run replaces it (4.6.2, 4.6.4).
- Ingestion embedding batches wait 300 s instead of 120 s. On the VM CPU, gte-Qwen2 needs
  about 6 s per chunk, so a batch of 16 code chunks went over 120 s and the repository failed
  in the `embedding-alt` profile on 2026-10-22 (section 4 Infinity row).
- The default similarity threshold is 0.36 instead of the 0.65 placeholder, from the calibration run (section 4.10).
- The second threshold for the threshold axis is 0.54 instead of 0.45 (section 4.10), so the comparison changes `matched` for three questions.
- Query embedding waits 60 s instead of 20 s. On the VM CPU, gte-Qwen2 queries usually take about 1 s, but some took 10 to 13 s and one went over 20 s, so the harness stopped on a 503 (section 4.3.2). The worst case of 60 s + 150 s can pass the harness's 180 s.
- Production uvicorn runs with `--proxy-headers --forwarded-allow-ips='*'`, so the 5 per 15 minutes login limit is per client address, not shared by the whole site (section 4.8).
- Uploaded web pages also get Text Fragment anchors, on their original location URL (4.1.4). Before, only pages from a URL had them, so uploaded pages got no precise citation. If the original location page differs from the upload, the browser finds no match and opens the page at the top, as the plain link did.
