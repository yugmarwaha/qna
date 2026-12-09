---
name: write-spec
description: Turn an agreed design into a durable, self-contained design document that a zero-context reader can implement from (docs/design-rag.md for the RAG feature)
---

# Write Spec

Write the design down precisely enough that the cold-read test can succeed against it. Still
no code (see the `no-code-during-design` rule).

## Where it lives

- **RAG feature:** `docs/design-rag.md`.
- **Any other feature:** `docs/plans/<feature-slug>.md`, one file per feature, in kebab-case.

Never use one shared file that the next feature overwrites. Keep the history.

## Order of commits

Commit the design document before any implementation code. After the cold-read test, commit
the revision as its own commit, so the history shows a real change.

## Structure

For `docs/design-rag.md`, include all of these:

- **Problem**: what the feature solves, in a few sentences.
- **Technical Plan**: the agreed approach, including **every file that will be touched**.
- **Alternatives**: what else was considered, and why each option lost.
- **Detailed Implementation**: step-by-step details for each of the five points:
  1. The citation data model.
  2. How an AI answer fits the thread model.
  3. The service architecture (Ollama, Infinity, ChromaDB).
  4. The ingestion-time and query-time configuration split.
  5. The `/rag/compare` contract and the configuration behind it.

Other features can use the same four headings.

## The test to write against

The document must make sense on its own. A fresh session that has only this file must be able
to implement the feature correctly. If the text depends on something that only the design
session knows, write it down or remove it.

## Mechanics

Draft the content in conversation first. After the user approves the draft, write the file.
A spec is a doc, not source code, so the `no-code-during-design` rule allows it.

If implementation shows a flaw in the design, update the document first, then the code.
