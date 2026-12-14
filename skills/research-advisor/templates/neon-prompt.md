<!-- note: fill and save to docs/research/neon/<YYYY-MM-DD>-<slug>-prompt.md. State the question neutrally: never reveal the answer the project hopes for. Delete this line. -->
# Deep research request

## Question

{{THE_QUESTION, neutral, one or two sentences}}

## Context

{{WHAT_THE_RESEARCH_IS_ABOUT, 3–5 sentences: field, system, what is already known. No favoured hypothesis.}}

## Scope

In scope: {{WHAT_TO_COVER: fields, years, kinds of sources}}.
Out of scope: {{WHAT_TO_IGNORE}}.

## What I need

- The main approaches, results and open problems on this question.
- Evidence **for and against** each main position. If you find little against a position, say so explicitly and say where you looked.
- What is still unknown or contested.

## Rules

- **Every claim has a source.** No source, no claim. Use the full reference (authors, title, venue, year) and a URL or DOI.
- **Every claim has a confidence level**: high, medium or low, with a short reason (e.g. "replicated in 3 studies", "single preprint", "my inference from X and Y").
- Quote or give the page/section that supports each claim.
- Separate what the sources state from your own inference, and label inferences as such.
- Prefer peer-reviewed sources; mark preprints, blogs and documentation as such.
- Don't invent references. If you can't find a source, write "no source found".

## Output

Return a single Markdown file named `{{SLUG}}-result.md` with exactly these sections:

1. **Summary**: five bullets at most, each pointing to claim ids.
2. **Claims**: a table with columns `id | claim | source (reference + URL/DOI) | quote or page | confidence (high/med/low) | reason for confidence | source type (peer-reviewed / preprint / other)`.
3. **Contested**: points where sources disagree, with claim ids on each side.
4. **Unknowns**: what no source answers.
5. **Sources**: the full list of references used.
