---
name: project-scope-only
description: Keep changes and audits inside this project; never touch user-level config without approval
---

# Project Scope Only

- **No user-level changes without approval.** Do not create, edit or delete anything under
  `~/.claude/` (rules, skills, settings, CLAUDE.md, memory) unless the user approves that
  specific change first. Put rules and skills in this project's `.claude/` by default.
- **Audit this project's rules and skills only.** When checking for overlap or conflict, compare
  only the files in this project's `.claude/`. Ignore user-level and plugin skills: they are not
  used here, so they are not part of the overlap.
