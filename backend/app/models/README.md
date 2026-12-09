# `backend/app/models/`

SQLAlchemy ORM models — the database schema for the whole app. Every table the
backend reads or writes is defined here. Schema changes go through Alembic
(`alembic revision --autogenerate`), which diffs against these classes.

All models inherit from `Base` in `../database.py`. `__init__.py` re-exports
every model so other code can `from app.models import Question, Post, ...`.

## Files

| File | Models | Purpose |
|------|--------|---------|
| `user.py` | `User` | Accounts (students, staff, admins) |
| `course.py` | `Course`, `CourseRoster`, `UserCourseAccess` | Courses and who belongs to them |
| `qa.py` | `Category`, `Question`, `QuestionCategory`, `Post` | The Q&A threads themselves |
| `rag.py` | `IngestionProfile`, `Resource`, `ResourceIngestion`, `CourseRagSettings` | RAG profiles, ingested sources and per-course auto-answer settings |

## Entity overview

```
User ──< UserCourseAccess >── Course ──< CourseRoster
 │         (role: STUDENT|STAFF)  │
 │                                ├──< Category ──< QuestionCategory >──┐
 │                                └──< Question ────────────────────────┘
 │                                        │
 └── author of ──────────────────────────┴──< Post (ANSWER | FOLLOWUP)
```

## `user.py`

**`User`** (`users`)
- `id` is a UUID string (36 chars), generated in Python.
- `netid`, `email`, `username` are each unique and nullable — a user may be
  created from a roster (netid/email) or as a local account (username +
  `password_hash`).
- `role` is the *global* role: `ADMIN` or `USER`. This is **not** the course
  role — STUDENT/STAFF lives on `UserCourseAccess`.

## `course.py`

**`Course`** (`courses`) — `name` + `semester`. Deleting a course cascades to
its roster, access rows, categories, and questions.

**`CourseRoster`** (`course_rosters`) — the imported class list for a course,
keyed by `netid` (unique per course). This is enrollment *data*, not a login;
it records who is allowed in, with `is_active` for soft removal.

**`UserCourseAccess`** (`user_course_access`) — the join table that actually
grants a `User` access to a `Course`. Composite primary key
`(user_id, course_id)`, plus `role`: `STUDENT` or `STAFF`. This is the source
of truth for course-scoped permissions.

## `qa.py`

**`Category`** (`categories`) — staff-managed tags, unique by name within a
course.

**`Question`** (`questions`) — the root of a thread.
- `status` is `OPEN` or `CLOSED`. Threads stay open until staff close them;
  closing sets `closed_at` and `closed_by_user_id`.
- `posts` is ordered by `Post.created_at`, so loading a question gives the
  thread in chronological order.
- Indexed on `(course_id, status)` for the course question list.

**`QuestionCategory`** (`question_categories`) — many-to-many link; a question
can carry several categories.

**`Post`** (`posts`) — one entry in a thread.
- `kind`: `ANSWER` (tries to resolve the question; can be accepted) or
  `FOLLOWUP` (discussion; never accepted).
- `author_role`: `STUDENT` or `STAFF`, **snapshotted at posting time** so a
  "staff answer" badge doesn't change if the author's course role changes
  later. There is no value for a non-human author yet.
- `is_accepted`, `accepted_by_user_id`, `accepted_at`: staff acceptance. The
  model doesn't enforce "one accepted answer per question" — that rule lives in
  `services/qa_service.py`, which un-accepts any other post when one is
  accepted.

## `rag.py`

- **`IngestionProfile`:** a named, immutable chunking config and embedding model for one course.
  Each profile owns one ChromaDB collection, `c{course_id}-{name}`.
- **`Resource`:** a syllabus, schedule, repository or the course's Q&A history. `origin` is
  `URL`, `UPLOAD` or `BOARD`. An upload is stored under `UPLOAD_DIR/{id}/`.
- **`ResourceIngestion`:** one row per resource and profile (unique pair), overwritten on every
  sync: `status` (`PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`), `chunk_count`, `commit_sha` and
  `error`. Startup marks rows that a restart interrupted as `FAILED`.
- **`CourseRagSettings`:** one row per course: `enabled`, the active profile, threshold, system
  prompt and generation model. No row means RAG is off.

## Things to know before changing these

- Enums (`course_role`, `post_author_role`, `post_kind`, `question_status`,
  `user_role`) are database-level enums. Adding a value (e.g. a new
  `author_role`) needs an Alembic migration, not just a Python edit.
- `Post.author_user_id` is non-nullable and points at `users.id`, so every post
  must have a real `User` row as its author.
- Cascades are set on the ORM relationships and most foreign keys use
  `ondelete="CASCADE"`; deleting a course or question removes everything under
  it.
