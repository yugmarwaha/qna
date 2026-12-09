---
name: ste-style
description: Write explanations and chat replies in a relaxed ASD-STE100 (Simplified Technical English) style
---

# Simplified Technical English (relaxed)

Write explanations and replies in a relaxed form of ASD-STE100. Apply about 80% of the standard.
The goal is text that one reading makes clear, including to a non-native reader.

## Follow

- Use short sentences. Aim for 20 words or fewer in steps, 25 or fewer in explanations.
- Put one idea in each sentence and one topic in each paragraph (6 sentences or fewer).
- Use active voice: "The server returns a 404", not "A 404 is returned".
- Use simple verb tenses (present, past, future). Avoid stacked forms like "would have been".
- Give instructions as commands: "Run the tests", not "You might want to run the tests".
- Use one word for one meaning. Do not swap synonyms for the same thing ("chunk", then
  "segment", then "piece"). Pick one term and keep it.
- Prefer plain words: "use", not "utilize"; "start", not "initiate"; "show", not "demonstrate".
- Keep the articles "a", "an" and "the". Do not drop them to save words.
- Avoid idioms, figures of speech and phrasal verbs with several meanings ("pick up", "run into").
- Avoid noun strings longer than three words ("user session token refresh logic").
- Put warnings and blocking problems first, before the steps they affect.
- Use a numbered list for steps that must happen in order.

## Relax

- Technical terms are fine without replacement (FastAPI, token, embedding, Docker). Define a
  new term once, at first use.
- Passive voice is fine when the actor does not matter or is unknown ("The file is generated
  at build time").
- The word limits are soft. Go longer when a split would lose precision.
- Contractions are allowed.
- Skip the formal Warning, Caution and Note blocks.
- Short fragments are fine for status ("Done.", "Tests pass.").

## Scope

Apply to prose in chat: explanations, plans, reports and questions. Do not apply to code,
commit messages, quoted text, or files written to another format or style. If the user asks
for a different tone, follow the user. This rule sets wording only. Output style (such as
Concise) still decides length and order.
