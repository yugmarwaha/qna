# UI screenshots (light and dark themes)

Screenshots of the same key screens in all three apps. They were taken in Chrome at 1280×800
(`before/` with the dev-login user `demo`, staff on both seeded courses). The `after-*` screens were
retaken after the October 2026 redesign with the admin account (which acts as staff) and the seeded
demo data, plus RAG demo rows (two profiles, a syllabus, a repository and two AI answers).

| Folder | What it shows |
|---|---|
| `before/` | The original UI, before the redesign. It had one dark appearance and hard-coded slate and indigo colors. |
| `after-light/` | The light theme of the redesigned UI (semantic color tokens, new fonts, motion, icons). |
| `after-dark/` | The dark theme of the redesigned UI. |
| `redesign-mockup.html` | The HTML mockup that the redesign followed. Open it in a browser. |

`before/` has 14 files. `after-light/` and `after-dark/` have 19 each: `<app>-<screen>.png` for the student, staff and admin apps.

| App | Screens |
|---|---|
| student | `login`, `questions`, `ask`, `question-detail`; RAG screen (after only): `question-detail-ai` |
| staff | `login`, `questions`, `ask`, `question-detail`, `categories`; RAG screens (after only): `resources`, `rag-settings`, `question-detail-ai`, `question-detail-retry` |
| admin | `login`, `courses`, `roster`, `users`, `user-detail` |

How the theme works is described in the "Styling" section of each app's README
(`frontend/student/README.md`, `frontend/staff/README.md`, `frontend/admin/README.md`).

The RAG screens (`*-resources`, `*-rag-settings`, `*-question-detail-ai`, `*-question-detail-retry`) have no
`before/` version because the original UI had no such pages. They use the same demo data plus three kinds of
RAG data: two ingestion profiles, a syllabus, a repository zip and the Q&A history. Their screenshots are
full-page captures at 1280 px wide, so they can be taller than 800 px. `staff-question-detail-ai` and
`student-question-detail-ai` show the AI-generated badge and the citation links. `staff-question-detail-retry`
shows the Retry AI answer button on an open thread with no AI post.
