# Admin App (`frontend/admin/`)

## Purpose

The administration web app for the QnA board. An admin creates and edits courses, uploads a
student roster and a staff list for each course, creates local user accounts, and grants or
revokes each user's access to a course. It is a single-page app built with React 18,
TypeScript, Vite, React Router 6 and Tailwind CSS 3.

Unlike the student and staff apps, the admin app has no questions, threads or categories. It
manages who can use the board and in which role. It has no `CourseContext` and no `types.ts`.
Each page declares the shapes it needs.

**Important:** the admin app does not check who the user is. It shows every page and control to
anyone who can sign in. The backend decides what each request may do. See
[Frontend controls and backend enforcement](#frontend-controls-and-backend-enforcement).

## Contents

```
frontend/admin/
├── index.html                  Page shell, no-flash theme script, title "QnA — Admin", loads src/main.tsx
├── package.json                Dependencies and the dev/build/preview scripts
├── vite.config.ts              Dev server (port 5175), /api proxy, base path
├── tailwind.config.ts          Tailwind content paths, dark mode class, semantic color tokens
├── postcss.config.js           Tailwind and autoprefixer
├── tsconfig.json               Strict TypeScript for src/
├── tsconfig.node.json          TypeScript settings for the config files
└── src/
    ├── main.tsx                Mounts <App /> in StrictMode and loads index.css
    ├── App.tsx                 Router, RequireAdmin guard, AdminLayout (sidebar and logout)
    ├── index.css               Tailwind layers, light and dark color tokens, focus ring
    ├── lib/
    │   ├── api.ts              fetch wrapper: base URL, auth header, errors, multipart upload
    │   ├── theme.ts            Read, apply and save the light or dark theme
    │   └── utils.ts            cn() helper (clsx + tailwind-merge)
    ├── components/
    │   ├── Brand.tsx           QnA logo mark with a label
    │   ├── AuthShell.tsx       Split-screen layout for the login page
    │   ├── PageHeader.tsx      Title, subtitle and action buttons at the top of each page
    │   ├── Tip.tsx             Hover and focus label for icons
    │   └── ThemeToggle.tsx     Sun and moon switch that changes the theme
    ├── components/ui/          Small styled building blocks (badge, button, card, input, textarea)
    └── pages/
        ├── LoginPage.tsx           Password login only
        ├── CoursesPage.tsx         List, create and edit courses; link to each roster page
        ├── RosterPage.tsx          Student roster and staff CSV uploads for one course
        ├── UsersPage.tsx           List users; create local accounts
        └── UserDetailPage.tsx      One user: grant and revoke course access
```

The files `vite.config.js`, `vite.config.d.ts`, `tailwind.config.js`, `tailwind.config.d.ts` and
`*.tsbuildinfo` are build output from `tsc -b`. Git ignores them. Edit the `.ts` files instead.
A stale `tailwind.config.js` takes priority over `tailwind.config.ts`, so color tokens stop working.
If the colors look missing, delete `tailwind.config.js` and restart the dev server.

### Differences from the student and staff apps

| Area | Admin version |
|---|---|
| `lib/api.ts` | No `X-App-Surface` header. Adds `api.postForm` for multipart uploads |
| `lib/` | No `CourseContext.tsx` and no `types.ts` |
| Layout | A dark left sidebar (Courses, Users, Logout) and a thin top strip with the theme switch. No course picker |
| `LoginPage` | Password login only. There is no development netid login |
| Guard | `RequireAdmin` in `App.tsx` (it checks only that a token exists) |

The files `lib/utils.ts`, `components/ui/*`, `index.css` and `main.tsx` are identical to the
student app.

## How it fits in

- It is one of three apps in `frontend/` (student, staff, admin). They are separate Vite
  projects that share no code. Each has its own `package.json` and `node_modules`.
- It talks only to the `/api/admin/...` routes (`backend/app/routers/admin.py`) and to
  `POST /api/auth/login`.
- In production Nginx serves the built files at `/admin/` and forwards `/api` to the backend.
- The roster and staff upload logic lives in `backend/app/services/roster_service.py` and
  `staff_service.py`.

## Routing and pages

The router uses `basename={import.meta.env.BASE_URL}`, which is `/` in dev and `/admin/` in a
production build.

| Path | Page | Guard | What it does |
|---|---|---|---|
| `/login` | `LoginPage` | none | Sign in |
| `/courses` | `CoursesPage` | `RequireAdmin` | List, create and edit courses |
| `/courses/:courseId/roster` | `RosterPage` | `RequireAdmin` | Upload and review the roster and the staff list |
| `/users` | `UsersPage` | `RequireAdmin` | List users; create a local account |
| `/users/:userId` | `UserDetailPage` | `RequireAdmin` | Grant and revoke course access |
| any other path | redirect | none | Goes to `/courses` |

`RequireAdmin` redirects to `/login` when no token is in `localStorage`. Despite its name, it
does not check the user's role. The guarded pages render inside `AdminLayout`, which has a
sidebar with the links Courses and Users and a Logout button.

## Authentication

- **Login:** `LoginPage` posts `{ username, password }` to `POST /api/auth/login` and stores the
  `access_token` in `localStorage` under `token`. Then it goes to `/courses`.
- **No SSO or netid login here.** The page has only the password form.
- **Logout:** removes `token` and goes to `/login`.
- **Requests:** `api.ts` adds `Authorization: Bearer <token>` only when a token exists. It sends
  `Content-Type: application/json` on JSON requests. It sends no `X-App-Surface` header.
  `api.postForm` sends the multipart upload with `Authorization` only. The browser sets the
  content type.
- **Errors:** both paths throw an `Error` with the response `message`, or `HTTP <status>` if
  there is none.
- **Login does not require `ADMIN`.** `POST /api/auth/login` needs only valid credentials. It
  checks a local username and password (`authenticate_local`), so the form accepts any account
  that has a password, such as a local account made on the Users page. An account with only a
  netid and no password cannot use this form. The `ADMIN` role is required by the
  `/api/admin/...` routes, not by login. A non-admin can therefore sign in, but the admin pages
  then fail to load.

## API calls

All calls except login are under `/api/admin` and are guarded by `require_admin` in the backend.

| Call | Used by | Purpose |
|---|---|---|
| `POST /auth/login` | `LoginPage` | Password login |
| `GET /admin/courses` | `CoursesPage`, `UserDetailPage` | List courses |
| `POST /admin/courses` | `CoursesPage` | Create a course: `name`, `semester` |
| `PUT /admin/courses/{id}` | `CoursesPage` | Edit a course: `name`, `semester` |
| `GET /admin/courses/{id}/roster` | `RosterPage` | List roster entries |
| `POST /admin/courses/{id}/roster` | `RosterPage` | Upload the Canvas gradebook CSV (multipart field `file`) |
| `PATCH /admin/courses/{id}/roster/{rid}` | `RosterPage` | Set `is_active` on one entry |
| `GET /admin/courses/{id}/staff` | `RosterPage` | List the course's staff |
| `POST /admin/courses/{id}/staff` | `RosterPage` | Upload the staff CSV (multipart field `file`) |
| `GET /admin/users` | `UsersPage` | List users |
| `POST /admin/users` | `UsersPage` | Create a local account |
| `GET /admin/users/{id}` | `UserDetailPage` | One user with `course_access` |
| `POST /admin/users/{id}/course-access` | `UserDetailPage` | Grant access: `course_id`, `role` |
| `DELETE /admin/users/{id}/course-access/{cid}` | `UserDetailPage` | Revoke access |

The backend has more admin routes that the app does not call: `GET /admin/courses/{id}`,
`POST /admin/courses/{id}/roster/import`, `PUT /admin/users/{id}` and `DELETE /admin/users/{id}`.

## Main workflows

### Course management (`CoursesPage`)

- **List:** loads all courses with name and semester. A load error shows in red at the top.
- **Create:** the "New Course" button opens a form with a name and a semester (both required).
  On success the form closes and the list reloads.
- **Edit:** the pencil button on a row opens an edit form with the current name and semester.
  Save sends `PUT`; the list reloads. Opening the create form closes the edit form, and the
  reverse.
- **Roster link:** the "Roster" button opens `/courses/{id}/roster`.
- **Not in the UI:** deleting a course. The backend has no delete route for courses either.

### Roster and staff uploads (`RosterPage`)

The page has two sections. Each has a file chooser that accepts `.csv` and uploads as soon as the
user selects a file. After the upload, the chooser resets and the lists reload.

**Student roster**
- Expected file: a Canvas gradebook export with a "Student" column and a "SIS Login ID" column.
- The result line shows how many entries were imported, updated and deactivated. Row errors show
  as an amber list.
- Re-uploading syncs the roster. A netid in the file becomes active again. A netid missing from
  the file becomes inactive, but only if the upload processed at least one valid netid. An empty
  file, a file with no header row, a file missing a required column, and a file where every row is
  invalid change nothing and deactivate nobody. The result line then shows 0 deactivated and
  the error text.
- A roster upload only creates roster entries. It creates no account and grants no access.
  `STUDENT` access is granted when a listed, active netid logs in through the netid or SSO path
  (`get_or_create_user_by_netid`). The sync only adds a grant for a course where the user has none.
  It never changes or removes an existing grant.
- Each roster row has an "Active" or "Inactive" button that flips `is_active` for that entry. This
  changes only the roster entry. It does not revoke a course-access grant the user already has.
  To remove access, revoke the grant on the user's detail page (see below).

**Course staff**
- Expected file: columns `netid`, `full_name` and `email`.
- The upload takes effect at once. It creates an account for each netid that has none, and
  grants `STAFF` access to this course. It upgrades an existing `STUDENT` grant to `STAFF`.
- The result line shows accounts created, staff grants added and rows already staff. Row errors
  show as an amber list.
- The page then lists the course's staff (name, username or netid, email). The list is read-only.

**Backend limits (the page shows only the error text):**
- Either upload may be at most 2 MB (`common/uploads.py`). A larger file gets 413.
- A roster upload processes at most 1000 rows, and a staff upload at most 200 rows. Extra rows
  are reported in the `errors` list.
- Missing required columns return a result with an error message, not a failure.

### User management (`UsersPage`)

- **List:** shows every user with the display name (or username, or netid), the username or
  netid, and the global role (`USER` or `ADMIN`). A click opens the user's detail page.
- **Create local account:** the "New Local Account" button opens a form with username, display
  name, optional email and password. The backend requires a username of 3 to 50 letters, digits,
  `_` or `-`, and a password of 8 to 72 characters. It rejects a username that is taken (409).
  The new account gets the global role `USER`.
- **Not in the UI:** editing or deleting a user, and creating an admin.

### Course-access grants and revocation (`UserDetailPage`)

- The page loads the user (with `course_access`) and the course list together.
- **Grant:** choose a course and a role (Student or Staff), then click Grant. The backend adds the
  grant, or changes the role if a grant already exists for that course. The page then reloads.
- **Revoke:** the trash button on a row removes that course grant. There is no confirmation.
  The backend returns 404 if no grant exists.
- The access list shows the course name and the role. If the course is not in the loaded list,
  it shows `Course <id>`.
- A global `ADMIN` account needs no grants. The backend treats an admin as `STAFF` in every
  course.

## Frontend controls and backend enforcement

Every page and button in the admin app is visible to any signed-in user. The backend enforces
permission on each request: every route in `routers/admin.py` depends on `require_admin`
(`backend/app/common/dependencies.py`), which returns 403 "Admin access required" unless the
account's global role is `ADMIN`.

| Action | What the frontend does | What the backend enforces |
|---|---|---|
| Open any admin page | Passes if a token exists | Nothing at page load |
| List or create or edit courses | Always shown | `require_admin` (403). Unknown course returns 404 on edit |
| Upload a roster or staff CSV | Always shown. Accepts `.csv` in the file chooser only | `require_admin`; course must exist (404); size cap 2 MB (413); row caps; column checks |
| Toggle a roster entry | Button on each row | `require_admin`; entry must belong to the course (404) |
| Create a local account | Always shown | `require_admin`; field rules (422); duplicate username (409) |
| Grant course access | Course and role pickers | `require_admin`; user and course must exist (404); role must be `STUDENT` or `STAFF` (422) |
| Revoke course access | Trash button | `require_admin`; the grant must exist (404) |

The roles in play:
- **Global role** (`User.role`): `USER` or `ADMIN`. Only `ADMIN` passes `require_admin`.
- **Course role** (`UserCourseAccess.role`): `STUDENT` or `STAFF`. Admin grants and staff uploads
  set it. It decides what a user can do inside a course in the student and staff apps. It does
  not give any admin power.

The admin app sends no `X-App-Surface` header. The backend reads that header only in
`require_course_member`, which the admin routes do not use.

How errors show:
- **Course list, create, edit:** the error text shows in red at the top of `CoursesPage`.
- **Create user and grant access:** the error text shows in the form.
- **Uploads:** the error text shows under the chooser.
- **Load failures on `UsersPage`, `UserDetailPage` and `RosterPage`:** the loads have no error
  handling, so a 403 leaves an empty list or "Loading…". No message appears.
- **Roster active toggle and access revoke:** no error handling. A failure shows nothing.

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
- The layout is a fixed dark 16rem sidebar (`.admin-side` in `index.css`, dark in both themes) with the active link in the accent color, and a scrolling main area under a top strip that holds the theme switch.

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
| `npm run dev:admin` | Starts this app at http://localhost:5175 and proxies `/api` to http://localhost:8000 |
| `npm run dev` | Starts all three apps |
| `npm run build --prefix frontend/admin` | Runs `tsc -b`, then builds to `dist/` with base `/admin/` |
| `npm run build` | Builds all three apps |
| `(cd frontend/admin && npx tsc --noEmit)` | Type check only. CI runs this command |

After a build, the app is available through Nginx at http://localhost:8080/admin/ when the Docker
stack runs. Sign in with the admin account from `ADMIN_USERNAME` and `ADMIN_PASSWORD` in `.env`.

## Gotchas

- **No role gate in the UI.** `RequireAdmin` checks only that a token exists. Do not treat a
  visible control as proof that the action will work.
- **Silent failures.** Several loads and actions have no error handling: the user list, the user
  detail load, the roster and staff loads, the roster active toggle and access revoke.
- **Expired tokens are not handled.** There is no redirect on a 401.
- **Revoke has no confirmation.** One click removes the grant.
- **Roster re-upload deactivates people, with one guard.** When the upload processes at least one
  valid netid, every netid missing from that set becomes inactive. This includes a student whose
  own row was invalid or fell past the 1000-row limit, because that netid was never processed.
  When no valid netid is processed (an empty file, bad headers, or all rows invalid), nobody is
  deactivated. Upload the full, correct class list every time and read the error list.
- **Deactivating does not revoke access.** A roster entry set to inactive keeps any existing
  course-access grant. Revocation is a separate action on the user's detail page.
- **Roster rows do not create accounts.** Students get access only after they log in with a netid
  (SSO or the development netid login). Staff uploads create accounts at once.
- **Upload limits are enforced only by the backend.** The page does not check size or row count.
- **No pagination or search** on the users list or the roster list.
- **Dates are not shown.** `created_at`, `last_login` and `imported_at` are in the API data but
  the pages do not display them.
- **Courses are a table.** `CoursesPage` lists courses in a filterable table with icon buttons (Edit, Open roster) that show hover labels.
- **Shared code is copied.** `utils.ts`, `components/ui/*` and the base styles exist in all three
  apps. A fix in one app must be repeated in the others.
