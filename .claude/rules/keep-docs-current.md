# Keep Docs Current

When a change finishes, update the docs that it makes false. Do this in the same working step,
before you report the work as done. Do not wait for the user to ask.

- `docs/design-rag.md`: if the code or the plan differs from the document, update the document
  first, then the code. Add the change to section 7.
- Directory `README.md` files: update them when the files in that directory change.
- The root `README.md`: update it when setup steps, commands or the layout change.

Check the docs against the code or the real state. Do not describe a result from memory. If you
could not verify a result, say so, for example "not run yet".

Do not put secrets in docs.

Commits follow `short-commits.md`: ask the user first.
