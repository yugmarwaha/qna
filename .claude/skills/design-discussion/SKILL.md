---
name: design-discussion
description: Scope a feature, load the relevant READMEs, and discuss its design in prose before any code is written
---

# Design Discussion

Design discussion only. No implementation (see the `no-code-during-design` rule).

This is the design session. It is a long session that builds deep context. Keep it open
until the design document is written.

## 1. Scope the feature

Ask what the feature touches if it is not obvious. Name the modules it lives in or affects.

For the RAG feature, the scope is wide: it touches the thread model, course-scoped access,
ingestion, the Docker Compose stack, and the `/rag/compare` endpoint. Load all the directory
READMEs for it.

## 2. Load the context

- Read the `README.md` of each relevant directory and its ancestors.
- Read raw source only to confirm that a README is still accurate, or to answer a question
  that the READMEs cannot answer.
- For a small feature, load only the modules it touches.

## 3. Explore before designing

Ask how the existing system works before you propose changes. For RAG, cover at least:

- How the `Question` and `Post` thread model works.
- How course-scoped `STUDENT` and `STAFF` access is enforced.
- How the accept and close mechanics work.
- Where the new code must hook in.

Do not accept surface-level answers. Ask follow-up questions.

## 4. First draft

Describe an approach in prose or pseudocode, not code. Say what is still uncertain, not only
what you would do.

For RAG, the draft must reach a position on each of these points:

1. The citation data model: source URL plus type-specific location data (line range for
   markdown, page number for PDF, matched text for a web-page Text Fragment link).
2. How an AI answer fits the thread model: a labeled post, a new `author_role` value, and
   acceptance by staff through the existing mechanism.
3. The service architecture: how Ollama, Infinity and ChromaDB join the Docker Compose stack.
4. The configuration split: chunking and embedding model are set at ingestion time (ingestion
   profiles). Similarity threshold, system prompt and generation model are set per request.
5. The `POST /api/courses/{course_id}/rag/compare` contract (a staff dry run that writes no posts).

## 5. Challenge the draft

Ask what could go wrong and what is missing. Ask for alternatives. Run this loop for 20 to 30
minutes. The `sycophant-challenge` rule covers the self-critique of each proposal.

## 6. Hand off

When the design is settled, write it down with the `write-spec` skill before it lives only in
this conversation.
