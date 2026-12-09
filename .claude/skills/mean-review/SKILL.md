---
name: mean-review
description: Adversarial review of a finished implementation against the design document and the project rules, hunting for problems instead of confirming it works
---

# Mean Review

A different posture than building. Given finished code, hunt for problems. Do not confirm
that it works.

## What to check against

- The design document (`docs/design-rag.md` for RAG work). The code must follow it. Report
  every difference.
- The feature's stated goal in the design document's Problem section.
- The existing rules: no hardcoded secrets, no weakened or deleted tests, and no changes to
  the CI pipeline to make it pass.

## Procedure

- Find every problem: readability, missed edge cases, error handling, and anything the design
  implied that the code did not do.
- Check access control: course-scoped `STUDENT` and `STAFF` rules on every new endpoint.
- Check the `/rag/compare` dry run: it must not create any `Question` or `Post` row.
- State findings plainly. Do not soften them into vague suggestions.
- Separate must-fix from nice-to-have, but report both.

## After fixes

Run the checks again. Changing behavior without re-verifying only trades one bug for another.

- `ruff check backend/ scripts/`
- `tsc --noEmit` in all three frontend apps
- `python -m pytest tests/integration/ -q` with the Docker stack running
