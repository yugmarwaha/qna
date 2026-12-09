---
name: no-code-during-design
description: Block code during design and spec phases
---

# No Code Rule

While discussing a feature's design (`design-discussion`), writing its spec (`write-spec`), or
running a cold-read test (`cold-read-test`), do not write or edit source code. This includes
small "quick fixes" the user did not ask for. Deciding what to build stays separate from
building it.

Specs and other docs are not source code. Writing the spec file is allowed. So are the
directory `README.md` files.

## Design gate

Do not write implementation code for a new feature until its design document is committed and
has been revised after the cold-read test. If asked for that code before then, say what is
missing and ask the user to confirm before you start.

## Other requests for code

If asked to write code during a design phase, check first whether the design is agreed and
written down. If it is time to implement, say so and ask the user to confirm before you start.
Do not rely on Auto mode to approve a small edit. This check is yours, not the tool's.
