# Staff App (`frontend/staff/`)

## Purpose

The course-staff web app for the QnA board. Staff sign in, pick a course, browse and search
questions, ask and answer questions, mark answers as verified, close and reopen threads, and
manage the course's categories. It is a single-page app built with React 18, TypeScript, Vite,
React Router 6 and Tailwind CSS 3.

The app is a near copy of `frontend/student/`. This README describes the staff app on its own
terms and points out each difference. See `frontend/student/README.md` for the student side.

**Important:** the staff app does not check who the user is. It shows the staff controls to
anyone who can sign in. The backend decides what each request may do. See
[Frontend controls and backend enforcement](#frontend-controls-and-backend-enforcement).

## Contents

```
frontend/staff/
├── index.html                  Page shell, no-flash theme script, title "QnA — Staff", loads src/main.tsx
├── package.json                Dependencies and the dev/build/preview scripts
├── vite.config.ts              Dev server (port 5174), /api proxy, base path
├── tailwind.config.ts          Tailwind content paths, dark mode class, semantic color tokens
├── postcss.config.js           Tailwind and autoprefixer
├── tsconfig.json               Strict TypeScript for src/
├── tsconfig.node.json          TypeScript settings for the config files
└── src/
    ├── main.tsx                Mounts <App /> in StrictMode and loads index.css
    ├── App.tsx                 Router, RequireAuth guard, Layout (title, nav, course picker, logout)
    ├── index.css               Tailwind layers, light and dark color tokens, focus ring
    ├── lib/
    │   ├── api.ts              fetch wrapper: base URL, auth header, surface header, errors; `api.upload` for multipart
    │   ├── CourseContext.tsx   Context that holds the user's courses and the selected course
    │   ├── types.ts            TypeScript types that mirror the API responses
    │   ├── theme.ts            Read, apply and save the light or dark theme
    │   ├── copy.ts             Wording for the questions hero (the student app has its own)
    │   └── utils.ts            cn() helper and timeAgo()
    ├── components/Brand.tsx        QnA logo mark with a label
    ├── components/AuthShell.tsx    Split-screen layout for the login pages
    ├── components/NavIcon.tsx      Header icon link; the current page also shows its name
    ├── components/Tip.tsx          Hover and focus label for icons
    ├── components/ThemeToggle.tsx  Sun and moon switch that changes the theme
    ├── components/PostCard.tsx     One answer or follow-up; staff pass a verify button as `actions`
    ├── components/Composer.tsx     Reply box: Answer or Follow-up switch, text, Post
    ├── components/Citations.tsx    AI-generated badge and the Sources list (links only for http(s) URLs)
    ├── components/ui/          Small styled building blocks (badge, button, card, input, textarea)
    └── pages/
        ├── LoginPage.tsx           Password login and development-only netid login
        ├── QuestionsPage.tsx       Question list with search and filters
        ├── AskQuestionPage.tsx     New-question form
        ├── QuestionDetailPage.tsx  One thread, with verify, close/reopen and Retry AI answer controls
        ├── CategoriesPage.tsx      Create and delete categories
        ├── ResourcesPage.tsx       RAG resources: add by URL, upload, per-profile sync status, Q&A history sync
        └── RagSettingsPage.tsx     Ingestion profiles and the answering settings of the course
```

The files `vite.config.js`, `vite.config.d.ts`, `tailwind.config.js`, `tailwind.config.d.ts` and
`*.tsbuildinfo` are build output from `tsc -b`. Git ignores them. Edit the `.ts` files instead.
A stale `tailwind.config.js` takes priority over `tailwind.config.ts`, so color tokens stop working.
If the colors look missing, delete `tailwind.config.js` and restart the dev server.

### Differences from the student app

| File | Staff version |
|---|---|
| `lib/api.ts` | Sends `X-App-Surface: staff` instead of `student` |
| `lib/copy.ts` | Staff wording for the questions hero |
| `App.tsx` | Header says "QnA Staff" and has icon links for Questions, Categories, Resources and RAG settings; adds the `/categories`, `/resources` and `/rag-settings` routes |
| `pages/LoginPage.tsx` | Heading says "Staff Login" |
| `pages/AskQuestionPage.tsx` | The "no categories" notice tells the user to add one on the Categories page |
| `pages/QuestionDetailPage.tsx` | Adds the verify button, the close/reopen button, the Retry AI answer button, and an error line under the question; the post form defaults to "Answer" |
| `pages/CategoriesPage.tsx`, `pages/ResourcesPage.tsx`, `pages/RagSettingsPage.tsx` | Exist only in this app |
| `lib/types.ts` | Adds the `Profile`, `Resource`, `Ingestion`, `ChunkingConfig` and `RagSettings` types |

These files are identical to the student app: `lib/CourseContext.tsx`,
`lib/utils.ts`, `pages/QuestionsPage.tsx`, `components/ui/*`, `index.css` and `main.tsx`.

## How it fits in

- It is one of three apps in `frontend/` (student, staff, admin). They are separate Vite
  projects that share no code. Each has its own `package.json` and `node_modules`.
- It talks only to the backend REST API under `/api` (see `backend/app/routers/qa.py`).
- In production Nginx serves the built files at `/staff/` and forwards `/api` to the backend.

## Routing and pages

The router uses `basename={import.meta.env.BASE_URL}`, which is `/` in dev and `/staff/` in a
production build.

| Path | Page | Guard | What it does |
|---|---|---|---|
| `/login` | `LoginPage` | none | Sign in |
| `/questions` | `QuestionsPage` | `RequireAuth` | List, search and filter questions |
| `/questions/new` | `AskQuestionPage` | `RequireAuth` | Post a new question |
| `/questions/:questionId` | `QuestionDetailPage` | `RequireAuth` | Read a thread, reply, verify answers, close or reopen |
| `/categories` | `CategoriesPage` | `RequireAuth` | Create and delete categories |
| `/resources` | `ResourcesPage` | `RequireAuth` | Manage RAG resources and sync them into profiles |
| `/rag-settings` | `RagSettingsPage` | `RequireAuth` | Manage ingestion profiles and the answering settings |
| any other path | redirect | none | Goes to `/questions` |

`RequireAuth` redirects to `/login` when no token is in `localStorage`. It checks only that a
token exists. It does not check the user's role. The guarded pages render inside `Layout`, which
shows the QnA Staff mark, icon links (Questions, Categories, Resources, RAG settings; the current
page also shows its name), a course dropdown (a name chip when the user has only one course), a Logout
icon and the theme switch.

## Authentication

Login works the same way as in the student app.

- **Password login:** posts `{ username, password }` to `POST /api/auth/login` and stores the
  `access_token` in `localStorage` under `token`.
- **Development netid login:** posts `{ netid }` to `POST /api/auth/login`, then sends the
  returned `temp_token` to `POST /api/auth/exchange-temp` and stores the `access_token`. The
  backend allows this only when `APP_ENV=development`.
- **After login:** the page calls `refresh()` from `CourseContext`, then goes to `/questions`.
- **Logout:** removes `token`, calls `refresh()`, and goes to `/login`. With no token,
  `refresh()` clears the course list in state and makes no request. The saved `course_id` stays.
- **Requests through `api.ts`:** each one always adds `X-App-Surface: staff`. It adds
  `Authorization: Bearer <token>` only when a token exists in `localStorage`.
- **Token exchange exception:** the netid flow calls `/api/auth/exchange-temp` with a plain
  `fetch`. That request has no `X-App-Surface` header. The backend reads the header only on
  course-scoped endpoints, so the exchange is not affected.
- **No role check at login.** The page does not check that the account is staff. A student
  account can sign in here. See the enforcement section below.

## Course selection

`CourseProvider` (in `lib/CourseContext.tsx`, same as the student app) wraps all routes.

1. `refresh()` runs on load, after login and after logout. If a token exists, it calls
   `GET /api/courses/mine`. Each item has `id`, `name`, `semester` and `role`. With no token it
   clears the list and makes no request.
2. The selected course id comes from `localStorage` key `course_id`. If that id is not in the
   fetched list, the provider selects the first course.
3. `setCourseId` (the header dropdown) saves the new id to `localStorage`.
4. Pages read `courseId` through `useCourse()` and re-fetch when it changes.

`GET /courses/mine` returns every course the user has access to, with the user's `role` in each
(`STUDENT` or `STAFF`). The backend returns every course as `STAFF` for a global `ADMIN`. The
staff app does not read `role`, so the dropdown lists courses where the user is only a student.

## API calls

`lib/api.ts` prefixes paths with `/api`, sets `Content-Type: application/json`, adds the auth
and surface headers, and throws an `Error` with the response `message` (or `HTTP <status>`) on a
non-2xx response.

| Call | Used by | Purpose |
|---|---|---|
| `POST /auth/login` | `LoginPage` | Password login, or netid login in development |
| `POST /auth/exchange-temp` | `LoginPage` | Swap the temp token for an access token (plain `fetch`) |
| `GET /courses/mine` | `CourseContext` | The user's courses and roles |
| `GET /courses/{id}/categories` | `QuestionsPage`, `AskQuestionPage`, `CategoriesPage` | Category list |
| `POST /courses/{id}/categories` | `CategoriesPage` | Create a category: `name`, `description` |
| `DELETE /courses/{id}/categories/{cid}` | `CategoriesPage` | Delete a category |
| `GET /courses/{id}/questions?category_id&status&q` | `QuestionsPage` | Question summaries |
| `POST /courses/{id}/questions` | `AskQuestionPage` | Create a question: `title`, `body`, `category_ids` |
| `GET /courses/{id}/questions/{qid}` | `QuestionDetailPage` | One thread with its posts |
| `POST /courses/{id}/questions/{qid}/posts` | `QuestionDetailPage` | Add a post: `kind`, `body` |
| `PATCH /courses/{id}/questions/{qid}/posts/{pid}/accept` | `QuestionDetailPage` | Verify or unverify an answer: `{ is_accepted }` |
| `POST /courses/{id}/questions/{qid}/close` | `QuestionDetailPage` | Close a thread |
| `POST /courses/{id}/questions/{qid}/reopen` | `QuestionDetailPage` | Reopen a thread |

The backend also has `PATCH /courses/{id}/categories/{cid}` (rename or edit a description). The
staff app does not call it.

## Main workflows

- **Browse and search (`QuestionsPage`):** same as the student app (hero with quick ask, topic and status sidebar, best answer under each question). It loads categories per
  course and re-fetches questions when the course, category, status or search text changes.
- **Ask (`AskQuestionPage`):** same as the student app, including the "Already asked?" search. A question needs at least one category.
  If the course has none, the page tells the user to create one on the Categories page.
- **Read and reply (`QuestionDetailPage`):** shows the question and every post. A post shows the
  author, a "Course Staff" or "Student" badge, and an "Answer" or "Follow-up" badge. While the
  thread is `OPEN`, a form lets the user post an "Answer" (the default here) or a "Follow-up".
  The backend sets the post's `author_role` from the caller's effective course role, not from
  anything the page sends. Posts from this app are therefore labeled "Course Staff" for staff.

### Verifying an answer (accepting)

- Each post with `kind` `ANSWER` has a button. It reads "Mark verified" when the post is not
  accepted and "Verified" when it is. Follow-ups have no button.
- A click sends `PATCH .../posts/{pid}/accept` with `{ is_accepted: !current }`. The page
  replaces the whole question with the response. An accepted post gets a green border.
- Clicking "Verified" again removes the acceptance.
- The student app shows an accepted post as "Verified by staff". The staff app shows the button
  instead.
- Backend rules (in `qa_service.set_post_accepted`): only `ANSWER` posts can be accepted (else
  409), and a question has at most one accepted post. Accepting a second answer clears the first.
  The backend records who accepted and when. The staff UI does not show that.
- The service does not check the thread status. I found no rule that blocks accepting an answer
  on a closed thread.

### Closing and reopening a thread

- The question card has a button next to the status badge. It reads "Close thread" when the
  status is `OPEN` and "Reopen" when it is `CLOSED`.
- A click sends `POST .../close` or `POST .../reopen` with no body and shows the returned thread.
- Backend rules: closing an already closed thread, or reopening an open one, returns 409.
  A closed thread rejects new posts with 409. The page also hides the reply form on a closed
  thread and shows "This thread is closed. Reopen it above to add more posts."
- Closing is explicit. Threads do not close on their own.

### RAG management (`ResourcesPage`, `RagSettingsPage`)

- **Resources:** add a syllabus, schedule or repository by URL, or upload an `.html` or `.zip` file
  with its original location (used for citation links). Adding does not start a sync. Tick one or
  more profiles on a resource and click Sync. "Sync Q&A history" does the same for the board's
  accepted and staff-answered threads. The page polls every 3 s while any row is `PENDING` or
  `RUNNING`. Delete is disabled while a sync runs.
- **RAG settings:** create a profile (name, embedding model, query prefix, and chunking for web,
  markdown and PDF), delete a profile, and save the answering settings (enabled, active profile,
  threshold, generation model, system prompt). Creating a profile ingests nothing: sync resources
  afterward.
- **Retry AI answer (`QuestionDetailPage`):** shown on an open thread with no AI post. It calls
  `POST /ai-answer` and polls the thread every 3 s for up to 180 s.

### Category management (`CategoriesPage`)

- **List:** shows every category in the selected course with its name and description.
- **Create:** a form with a name (required) and a description (optional). On success the page
  clears the form and reloads the list. A duplicate name in the same course returns 409 and the
  page shows the message under the form.
- **Delete:** a trash button on each row. There is no confirmation. The page reloads the list.
  Deleting a category removes its links to questions (database cascade on `question_categories`).
  The questions stay, without that category.
- **Not in the UI:** renaming a category, even though the backend supports it.

## Frontend controls and backend enforcement

The staff app is a convenience layer. It hides or shows nothing based on the user's role, so
every staff control appears for every signed-in user. The backend enforces permissions on each
request through dependencies in `backend/app/common/dependencies.py`.

| Action | What the frontend does | What the backend enforces |
|---|---|---|
| Open the app, see staff pages | No role check; any user with a token passes `RequireAuth` | Nothing at page load |
| Choose a course | Lists every course returned by `GET /courses/mine` | A non-admin user gets only courses with an access grant |
| View categories and questions | Always allowed in the UI | `require_course_member`: the user needs access to the course (404 if not) |
| Ask a question | Always allowed in the UI | `require_course_member`: any member of the course. Starts a new thread, so no thread state applies. Needs at least one category, and every category must belong to the course (404 otherwise) |
| Post a reply | Form shown only while the thread is `OPEN` | `require_course_member`: any member of the course. The thread must already exist and be open (409 if closed) |
| Create or delete a category | Create form and delete buttons always visible | `require_course_staff`: the effective course role must be `STAFF` (403) |
| Verify or unverify an answer | Button on every `ANSWER` post | `require_course_staff` (403); only `ANSWER` posts (409) |
| Close or reopen a thread | Button always visible | `require_course_staff` (403); wrong current state gives 409 |

The backend also has a staff-only endpoint to edit a category (`PATCH .../categories/{cid}`).
The staff app has no control for it, so it is not in this table.

How the backend resolves the role (`require_course_member`):

1. A global `ADMIN` user counts as `STAFF` in every course.
2. Any other user needs a `UserCourseAccess` row for the course, and that row gives the role.
3. If the request has `X-App-Surface: student`, the role becomes `STUDENT`.
4. `require_course_staff` then accepts only `STAFF`.

The staff app sends `X-App-Surface: staff`. That value changes nothing. The header can only
lower a role, never raise it. A student account that uses the staff app still has the `STUDENT`
role and gets 403 on staff-only actions.

When a staff-only request fails, the page behaves like this:

- **Verify and close/reopen:** the page shows the error text in red under the question card.
- **Create category:** the page shows the error text under the form.
- **Delete category:** there is no error handling. A 403 or other failure leaves the list
  unchanged and shows no message.

## Styling

- Tailwind CSS 3 with a **semantic color-token layer**. `src/index.css` defines each token as a
  CSS variable holding an "R G B" triplet. `:root` holds the light values. `:root.dark` holds the
  dark values. `tailwind.config.ts` maps the variables to color names and replaces the default
  Tailwind palette, so only tokens exist as colors.
- Token names: `surface` (`raised`, `field`, `hover`), `border` (`strong`), `fg` (`secondary`,
  `muted`), `accent` (`hover`, `subtle`, `text`), `on-accent`, `success`, `warning`, `danger`
  (each with `subtle` and `text` or `hover` variants) and `ring`. Components use classes such as
  `bg-surface-raised`, `text-fg-muted` and `border-border`. Do not write raw colors or palette
  classes such as `bg-slate-800`.
- Theme switching: `lib/theme.ts` and `components/ThemeToggle.tsx`. A first visit follows the
  OS setting (`prefers-color-scheme`). A click on the toggle saves `light` or `dark` in
  `localStorage` under the key `theme`. A small script in `index.html` sets the `dark` class on
  `<html>` before the first paint, so the page does not flash. All three apps use the same key.
- Keyboard focus: `index.css` draws a visible ring on every focusable element. The shared
  `Button`, `Input` and `Textarea` add their own ring.
- To change a color, edit the variable in `index.css`. Check the contrast: body text needs
  4.5:1 and borders and focus rings need 3:1 (WCAG 2.1 AA).
- `components/ui/` holds the shared styles. `cn()` merges class names.
- Icons come from `lucide-react`.
- The header nav marks the active link with the `accent-text` color.

### Look and feel (2026-10 redesign)

- **Fonts:** Bricolage Grotesque for headings (`font-display`), DM Sans for body text, and Caveat
  (`font-hand`) only for short notes such as empty-state captions and the "Verified" stamp. They load
  from Google Fonts in `index.html`. If the fonts cannot load, the system sans-serif is used.
- **Tokens added:** `ai` (`subtle`, `text`) marks everything written by the AI assistant. Status colors
  are chosen so red-green color blindness still tells them apart, and error, note and success
  messages start with a word or a mark (see the end of `index.css`), so color is never the only cue.
  Form controls use `border-strong`, which meets the 3:1 rule for control edges.
- **Motion:** `index.css` has `stagger` (children rise one after another), `anim-screen` (page fade),
  `shimmer` (loading placeholder) and `anim-check`. All run in 300 ms or less and stop when the user
  asks for reduced motion.
- **Hover labels:** `components/Tip.tsx` shows a label next to an icon on hover or keyboard focus. Use
  `align="end"` for icons at the right edge, so the page does not scroll sideways.
- **Gradient panels:** `.auth-art` in `index.css` is a dark gradient in both themes. The login panel and
  the questions hero use it, and `.hero-input` keeps the hero input light.
- **Reference:** `docs/ui/redesign-mockup.html` is the design mockup. `docs/ui/after-light/` and
  `docs/ui/after-dark/` show the built screens.

## Run and build

Run these from the repository root unless noted. The backend must run on port 8000.

| Command | What it does |
|---|---|
| `npm run install:all` | Installs dependencies for all three apps |
| `npm run dev:staff` | Starts this app at http://localhost:5174 and proxies `/api` to http://localhost:8000 |
| `npm run dev` | Starts all three apps |
| `npm run build --prefix frontend/staff` | Runs `tsc -b`, then builds to `dist/` with base `/staff/` |
| `npm run build` | Builds all three apps |
| `(cd frontend/staff && npx tsc --noEmit)` | Type check only. CI runs this command |

After a build, the app is available through Nginx at http://localhost:8080/staff/ when the
Docker stack runs.

## Gotchas

- **No role gate in the UI.** Staff controls show for every user. Do not treat a visible button
  as proof that the action will work.
- **Category delete fails silently.** `handleDelete` in `CategoriesPage.tsx` has no `try/catch`
  and no confirmation. A failed delete shows nothing.
- **Expired tokens are not handled.** `RequireAuth` checks only that a token exists. A comment in
  `CourseContext.tsx` says it redirects when a request fails, but no code does that.
- **Load errors are partly silent.** `QuestionDetailPage.load()` and the category fetches have no
  error handling. A failed request can leave "Loading…" on screen.
- **Search sends a request on every keystroke.** There is no debounce.
- **AI posts.** A post with `author_role` `AI` shows an "AI-generated" badge and a Sources list
  (`components/Citations.tsx`). A citation is a link only when its URL starts with `http://` or
  `https://`. The verify button works for AI answers like any other answer.
- **Unused fields:** `accepted_by`, `accepted_at`, `closed_by` and `closed_at` are in the types but
  the UI does not show them.
- **Changing the course on a thread page** does not leave the thread. The page re-fetches the
  same question id under the new course.
- **Shared code is copied.** Files marked identical above exist in both apps. A fix in one app
  must be repeated in the other.
