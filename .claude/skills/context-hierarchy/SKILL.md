---
name: context-hierarchy
description: Build, refresh and keep in sync a leaves-to-root hierarchy of README.md files, one per source directory, so Claude Code can load the right context per directory
---

# Context Hierarchy

Recursive summarization, leaves to root, as nested `README.md` files. Each directory's
`README.md` is short context that you can hand to any future AI session.

The hierarchy covers source directories only. It does not replace the repo root `README.md`,
which holds the human setup guide. Do not edit that file as part of the hierarchy.

## Where to write

Add a `README.md` to each of these directories:

- `backend/app/models/`, `schemas/`, `common/`, `services/`, `routers/`
- `frontend/student/`, `frontend/staff/`, `frontend/admin/`

Write extra READMEs in deeper directories when they hold real structure. Do not add a README
to a directory with one trivial file.

## Build

1. Start at the deepest directories. For each one, write a `README.md` with:
   - **Purpose**: one or two sentences.
   - **Contents**: one line per file, saying what it does.
   - **How it fits in**: its role relative to the parent directory.
   - **Gotchas**: anything incomplete, a TODO, or an invariant not to assume away.
2. Confirm each file with the user before moving up. The user verifies the text against the
   code. This is a real check, not a rubber stamp.
3. One level up, write that directory's `README.md` from the child files just written. Do not
   re-read their source. Re-deriving from source at every level defeats the compression.
4. Repeat up to the root of the source tree.

## Keep in sync

After any change to a file in a directory that has a `README.md`, check whether the README
still describes the directory. If it does not, say so and offer to update it. Do not wait to
be asked.

A parent README needs a revisit only when the change affects what a reader is told from the
top down, such as a new module or a changed responsibility. Line-level edits do not need one.

## Refresh

- Do not regenerate the whole tree.
- Read the existing README first. Edit only what is stale.
- Update an ancestor only if the change affects the parent's summary.

## Deliberate and automatic loads

Claude Code does not load a `README.md` on its own. When another skill needs scoped context
(a design discussion, a cold-read test), read the relevant READMEs directly. Choose what to
load on purpose.
