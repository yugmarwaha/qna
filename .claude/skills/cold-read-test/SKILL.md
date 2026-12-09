---
name: cold-read-test
description: Test a design document for zero-context comprehension in a brand-new session
---

# Cold-Read Test

This test works only in a brand-new session with no memory of the discussion that produced the
design. If this session already has that context, say so. Tell the user to start a fresh
session. Do not fake the test.

## What to load

Load only the design document under test (for RAG, `docs/design-rag.md`).

Do not load the design session, the directory READMEs, or raw source. The project rule
is that the cold reader gets the design document alone. A document that makes sense only with
other context is not ready.

## The three checks

1. **Comprehension**: explain the feature back. Does it match what was agreed?
2. **Critic**: find the holes. Look for ambiguous cases, unstated assumptions and gaps.
3. **Readiness**: could implementation start now, with no follow-up questions?

For RAG, also check that the document covers all five key points: the citation data
model, the thread model, the service architecture, the ingestion-time and query-time
configuration split, and the `/rag/compare` contract. Check that it lists every file to be
touched.

## After the test

Stay read-only during the test. Report each gap to the user. The user then revises the
document in the design session. Revisions must be real changes, not cosmetic edits, and
they go in a separate commit. Implementation starts only after the revision.
