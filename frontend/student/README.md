# Student App (`frontend/student/`)

## Purpose

The student-facing web app for the QnA board. A student signs in, picks a course, browses and
searches questions, asks a new question, and posts follow-ups or answers in a thread. It is a
single-page app built with React 18, TypeScript, Vite, React Router 6 and Tailwind CSS 3.

The app never grants staff powers. Every request made through `lib/api.ts` carries
`X-App-Surface: student`. On course-scoped endpoints, the backend then treats the caller as a
`STUDENT` even if the account is staff or admin (`require_course_member` in
`backend/app/common/dependencies.py`). The header can only restrict a role, never raise it.
The one request that skips `lib/api.ts` is the token exchange in `LoginPage.tsx` (see
[Authentication](#authentication)). Staff actions (accept an answer, close a thread, manage
categories) live in `frontend/staff/`.

## Contents

```
frontend/student/
├── index.html                  Page shell, no-flash theme script, title "QnA — Student", loads src/main.tsx
├── package.json                Dependencies and the dev/build/preview scripts
├── vite.config.ts              Dev server (port 5173), /api proxy, base path
├── tailwind.config.ts          Tailwind content paths, dark mode class, semantic color tokens
├── postcss.config.js           Tailwind and autoprefixer
├── tsconfig.json               Strict TypeScript for src/
├── tsconfig.node.json          TypeScript settings for the config files
└── src/
    ├── main.tsx                Mounts <App /> in StrictMode and loads index.css
    ├── App.tsx                 Router, RequireAuth guard, Layout (header, course picker, logout)
    ├── index.css               Tailwind layers, light and dark color tokens, focus ring
    ├── lib/
    │   ├── api.ts              fetch wrapper: base URL, auth header, surface header, errors
    │   ├── CourseContext.tsx   Context that holds the user's courses and the selected course
    │   ├── types.ts            TypeScript types that mirror the API responses
    │   ├── theme.ts            Read, apply and save the light or dark theme
    │   ├── copy.ts             Wording for the questions hero (the staff app has its own)
    │   └── utils.ts            cn() helper and timeAgo()
    ├── components/Brand.tsx        QnA logo mark with a label
    ├── components/AuthShell.tsx    Split-screen layout for the login pages
    ├── components/NavIcon.tsx      Header icon link; the current page also shows its name
    ├── components/Tip.tsx          Hover and focus label for icons
    ├── components/ThemeToggle.tsx  Sun and moon switch that changes the theme
    ├── components/PostCard.tsx     One answer or follow-up with avatar, badges and sources
    ├── components/Composer.tsx     Reply box: Answer or Follow-up switch, text, Post
    ├── components/Citations.tsx    AI-generated badge and the Sources list
    ├── components/ui/          Small styled building blocks
    │   ├── badge.tsx           Pill label: default, success, warning, ai, neutral, outline
    │   ├── button.tsx          Button: default, outline, ghost, destructive; sm, md, lg
    │   ├── card.tsx            Card, CardHeader, CardContent
    │   ├── input.tsx           Text input
    │   └── textarea.tsx        Multi-line input
    └── pages/
        ├── LoginPage.tsx           Password login and development-only netid login
        ├── QuestionsPage.tsx       Question list with search and filters
        ├── AskQuestionPage.tsx     New-question form
        └── QuestionDetailPage.tsx  One thread: question, posts, and a reply form
```

The files `vite.config.js`, `vite.config.d.ts`, `tailwind.config.js`, `tailwind.config.d.ts` and
`*.tsbuildinfo` are build output from `tsc -b`. Git ignores them. Edit the `.ts` files instead.
A stale `tailwind.config.js` takes priority over `tailwind.config.ts`, so color tokens stop working.
If the colors look missing, delete `tailwind.config.js` and restart the dev server.

## How it fits in

- It is one of three apps in `frontend/` (student, staff, admin). They are separate Vite
  projects that share no code. Each has its own `package.json` and `node_modules`.
- It talks only to the backend REST API under `/api` (see `backend/app/routers/`).
- In production Nginx serves the built files at `/student/` and forwards `/api` to the backend
  on port 8000.

## Routing and pages

The router uses `basename={import.meta.env.BASE_URL}`, which is `/` in dev and `/student/` in a
production build.

| Path | Page | Guard | What it does |
|---|---|---|---|
| `/login` | `LoginPage` | none | Sign in |
| `/questions` | `QuestionsPage` | `RequireAuth` | List, search and filter questions |
| `/questions/new` | `AskQuestionPage` | `RequireAuth` | Post a new question |
| `/questions/:questionId` | `QuestionDetailPage` | `RequireAuth` | Read a thread and reply |
| any other path | redirect | none | Goes to `/questions` |

`RequireAuth` redirects to `/login` when no token is in `localStorage`. The three guarded pages
render inside `Layout`, which shows one header row: the QnA mark, icon links (Questions, Ask a
question; the current page also shows its name), a course dropdown (a name chip when the user has
only one course), a Logout icon and the theme switch at the right.

## Authentication

- **Password login:** `LoginPage` posts `{ username, password }` to `POST /api/auth/login`. The
  response `access_token` goes into `localStorage` under the key `token`.
- **Development netid login:** the second card on the login page posts `{ netid }` to
  `POST /api/auth/login`. This works only when the backend runs with `APP_ENV=development`.
  The backend returns a `temp_token`. The page sends it to `POST /api/auth/exchange-temp` and
  stores the resulting `access_token`. The page labels this as a stand-in for campus SSO.
- **After login:** the page calls `refresh()` from `CourseContext`, then navigates to `/questions`.
- **Logout:** removes `token` from `localStorage`, calls `refresh()`, and navigates to `/login`.
  With no token, `refresh()` clears the course list in state and returns. It makes no request.
  The saved `course_id` stays in `localStorage`.
- **Requests through `api.ts`:** each one adds `Authorization: Bearer <token>` when a token
  exists, and always adds `X-App-Surface: student`.
- **Token exchange exception:** the netid flow calls `/api/auth/exchange-temp` with a plain
  `fetch`, not `api.ts`. That request sends only the `Authorization` header with the temp token.
  It has no `X-App-Surface` header. This does not weaken the student restriction: the backend
  reads the header only in `require_course_member`, which guards course-scoped endpoints (paths
  with a `course_id`). Auth endpoints and `GET /courses/mine` do not use it.

## Course selection

`CourseProvider` (in `lib/CourseContext.tsx`) wraps all routes.

1. `refresh()` runs on load, after login and after logout. If a token exists in `localStorage`,
   it calls `GET /api/courses/mine`. Each item has `id`, `name`, `semester` and `role`. If no
   token exists (for example, after logout), it sets the course list to empty and returns
   without a request.
2. The selected course id comes from `localStorage` key `course_id`. If that id is not in the
   fetched list, the provider selects the first course. If the list is empty, `courseId` is `null`.
3. `setCourseId` (used by the header dropdown) updates state and saves the id to `localStorage`.
4. Pages read `courseId` through `useCourse()` and re-fetch when it changes.

If the user has no courses, `QuestionsPage` shows "You aren't enrolled in any course yet."

## API calls

`lib/api.ts` exposes `api.get/post/put/patch/delete`. It prefixes paths with `/api`, sets
`Content-Type: application/json`, adds the `X-App-Surface: student` header, and throws an
`Error` with the response `message` (or `HTTP <status>`) on a non-2xx response.

| Call | Used by | Purpose |
|---|---|---|
| `POST /auth/login` | `LoginPage` | Password login, or netid login in development |
| `POST /auth/exchange-temp` | `LoginPage` | Swap the temp token for an access token (plain `fetch`) |
| `GET /courses/mine` | `CourseContext` | The user's courses |
| `GET /courses/{id}/categories` | `QuestionsPage`, `AskQuestionPage` | Category list |
| `GET /courses/{id}/questions?category_id&status&q` | `QuestionsPage` | Question summaries |
| `POST /courses/{id}/questions` | `AskQuestionPage` | Create a question: `title`, `body`, `category_ids` |
| `GET /courses/{id}/questions/{qid}` | `QuestionDetailPage` | One thread with its posts |
| `POST /courses/{id}/questions/{qid}/posts` | `QuestionDetailPage` | Add a post: `kind`, `body` |

## Main workflows

- **Browse and search (`QuestionsPage`):** a hero explains the app and has a quick ask box (the X
  hides it, then a slim ask bar stays; the choice is saved as `qna-intro-hidden`). A sidebar filters by
  topic and status. The page re-fetches questions when the course, topic, status or search text
  changes. Each row shows the title, the author, the reply count, the status, the topics and the best
  answer so far (verified, then AI, then staff). It fetches the thread of the first 12 rows to get that
  answer. A row links to the thread.
- **Ask (`AskQuestionPage`):** title, body and topic chips, with a "What happens next" panel and an
  "Already asked?" panel that searches the board while the title is typed (400 ms delay, 4 results). The form needs at least one
  category and shows an error if none is chosen. If the course has no categories, it shows a
  notice and disables the submit button. On success it opens the new thread.
- **Read and reply (`QuestionDetailPage`):** shows the question card (status, topics, author, time, body) and
  every post in order as a `PostCard`. A card shows an avatar, the author, a "Course staff" or "Student"
  badge, an "Answer" or "Follow-up" badge, the time, and "Verified by staff" when `is_accepted` is true. While the
  thread is `OPEN`, the `Composer` lets the student post as a "Follow-up" (the default) or an "Answer".
  When the thread is `CLOSED`, the form is replaced by a notice that staff closed it.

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

Run these from the repository root unless noted. The backend must be running on port 8000.

| Command | What it does |
|---|---|
| `npm run install:all` | Installs dependencies for all three apps |
| `npm run dev:student` | Starts this app at http://localhost:5173 and proxies `/api` to http://localhost:8000 |
| `npm run dev` | Starts all three apps |
| `npm run build --prefix frontend/student` | Runs `tsc -b`, then builds to `dist/` with base `/student/` |
| `npm run build` | Builds all three apps |
| `(cd frontend/student && npx tsc --noEmit)` | Type check only. CI runs this command |

After a build, the app is available through Nginx at http://localhost:8080/student/ when the
Docker stack runs.

## Gotchas

- **Expired tokens are not handled.** `RequireAuth` checks only that a token exists. A comment
  in `CourseContext.tsx` says `RequireAuth` redirects when a request fails, but no code does that.
  A bad token leaves the user on the page with an error or an empty view.
- **Load errors are partly silent.** `QuestionDetailPage.load()` and the category fetches have no
  error handling. A failed request can leave "Loading…" on screen.
- **Search sends a request on every keystroke.** There is no debounce.
- **AI posts.** A post with `author_role` `AI` shows an "AI-generated" badge and a Sources list
  (`components/Citations.tsx`). A citation is a link only when its URL starts with `http://` or
  `https://`.
- **Unused fields:** `accepted_by`, `accepted_at`, `closed_by` and `closed_at` are in the types
  but the UI does not show them.
- **Changing the course on a thread page** does not leave the thread. The page re-fetches the same
  question id under the new course.
- **Dev login is development only.** The backend rejects netid login outside `APP_ENV=development`.
