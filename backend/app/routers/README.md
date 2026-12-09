# `backend/app/routers/`

The HTTP layer: every API endpoint the backend exposes. A router parses the
request (using `../schemas/`), checks who may call it (using the dependencies in
`../common/dependencies.py`), calls into `../services/` for the real work, and
commits the transaction.

All five routers are mounted in `../main.py` under the `/api` prefix.
`__init__.py` is empty.

## Files

| File | Prefix | Who can call it |
|------|--------|-----------------|
| `health.py` | `/api` | Anyone |
| `auth.py` | `/api/auth` | Anyone (login, token exchange) |
| `admin.py` | `/api/admin` | Global `ADMIN` only (`require_admin`) |
| `qa.py` | `/api` | Course members / course staff |
| `rag.py` | `/api` | Course staff (RAG: AI answer retry, compare, and the ingestion endpoints below) |

## Patterns

- **Permissions are declared as dependencies**, not checked inside the body:
  `Depends(require_course_member)`, `Depends(require_course_staff)`, or
  `Depends(require_admin)`. A dependency that isn't otherwise used is named
  `_`.
- **Commits:** most write endpoints call `await db.commit()` before building
  the response. A few (e.g. update/delete category, update user, course-access
  grant/revoke) rely on `get_db()` in `../database.py` committing after the
  endpoint returns. Either way, an exception rolls everything back.
- **Q&A responses** go through `qa_service.serialize_*` before returning,
  since `QuestionDetail` / `QuestionSummary` are built from dicts.
- Errors are raised as `QnaError` subclasses and turned into JSON by the
  handlers in `common/exceptions.py`.

## `health.py`

`GET /api/health` → `{"status": "ok"}`.

## `auth.py` — login and tokens

| Endpoint | What it does |
|----------|--------------|
| `POST /auth/login` | Username + password → `access_token` in the body and a `refresh_token` cookie. Dev-only: `{netid}` → a `temp_token`. Rate limit: 5 per 15 min. |
| `GET /auth/oauth2-callback` | Campus SSO return path. Trusts the `X-Auth-Request-User` / `-Email` headers **only** if `X-Proxy-Shared-Secret` matches the configured secret (constant-time compare; fails closed). Creates/updates the user, then returns a small HTML page that redirects to the frontend's `/student\|staff\|admin/login` with a `temp_token`. |
| `POST /auth/exchange-temp` | Bearer `temp` token → full access token + refresh cookie. Rate limit: 10/min. |
| `POST /auth/refresh` | `refresh_token` cookie → new access token; also rotates the refresh cookie. |
| `POST /auth/logout` | Clears the refresh cookie. |

The refresh cookie is `httponly`, `samesite=lax`, `secure` outside
development, scoped to `/api/auth`, and lasts 7 days.

## `admin.py` — admin console (all `require_admin`)

- **Courses:** `GET/POST /admin/courses`, `GET/PUT /admin/courses/{id}`.
- **Student roster:** `GET /admin/courses/{id}/roster`;
  `POST .../roster` (Canvas CSV upload, 2 MB cap);
  `POST .../roster/import` (pre-mapped JSON rows);
  `PATCH .../roster/{roster_id}` (edit or deactivate one entry).
- **Staff:** `GET /admin/courses/{id}/staff`; `POST .../staff` (CSV upload —
  creates accounts and grants STAFF immediately).
- **Users:** `GET/POST /admin/users`, `GET/PUT/DELETE /admin/users/{id}`.
  Usernames must be unique (409); admin accounts can't be deleted (409).
- **Course access:** `POST /admin/users/{id}/course-access` grants a
  `STUDENT`/`STAFF` role (or changes the existing one);
  `DELETE /admin/users/{id}/course-access/{course_id}` revokes it.

## `qa.py` — the Q&A board

| Endpoint | Permission | Notes |
|----------|------------|-------|
| `GET /courses/mine` | logged in | Course picker. Admins get every course as `STAFF`; others get their `UserCourseAccess` rows. |
| `GET /courses/{c}/categories` | member | |
| `POST /courses/{c}/categories` | staff | 409 on duplicate name |
| `PATCH` / `DELETE /courses/{c}/categories/{id}` | staff | |
| `GET /courses/{c}/questions` | member | Filters: `category_id`, `status` (`OPEN`/`CLOSED`), `q` (≤200 chars) |
| `POST /courses/{c}/questions` | member | Returns the new `QuestionDetail` |
| `GET /courses/{c}/questions/{q}` | member | Full thread |
| `POST /courses/{c}/questions/{q}/posts` | member | Answer or follow-up; `author_role` = caller's **effective** course role |
| `PATCH /courses/{c}/questions/{q}/posts/{p}/accept` | staff | Body `{is_accepted}`; at most one accepted answer |
| `POST /courses/{c}/questions/{q}/close` | staff | |
| `POST /courses/{c}/questions/{q}/reopen` | staff | |

"Member" and "staff" use the effective role from `require_course_member`, so
the Student app's `X-App-Surface: student` header makes even staff act as
students here.

## Things to know before changing these

- New endpoints should follow the same shape: schema in, permission
  dependency, service call, commit, serialized response.
- Course-scoped routes take `course_id` from the path, which is what
  `require_course_member` checks — keep new course features under
  `/courses/{course_id}/...` so they get the same access control.
- A new router module must be added to `main.py` with
  `app.include_router(..., prefix="/api")` or it won't be served.
- There is no endpoint that creates a post on someone else's behalf; every
  post's author is the authenticated caller.

## `rag.py` — RAG ingestion (all `require_course_staff`)

Under `/courses/{course_id}/rag`: `embedding-models`; `profiles` (GET, POST, DELETE `/{id}`);
`resources` (GET, POST, `upload`, DELETE `/{id}`, `POST /{id}/sync`); `qa-history/sync`;
`settings` (GET, PUT); `compare`. Plus `POST /courses/{course_id}/questions/{question_id}/ai-answer`.
An ID from another course gets 404. Sync endpoints only set rows to `PENDING` and schedule
`ingestion_service.ingest_task`; the task does the work. URL checks live in `services/url_safety.py`.
