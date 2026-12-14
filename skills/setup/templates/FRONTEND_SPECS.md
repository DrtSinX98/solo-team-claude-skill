# FRONTEND_SPECS — {{PROJECT_NAME}} ({{UI_STACK}})

Status: draft v0.1, {{DATE}}. Requirements: `docs/PRD.md`. Architecture: `docs/TAD.md`.

## 1. Shape of the app

{{NAVIGATION: views or pages, how the user moves between them, what is always visible.}}

## 2. Views

<!-- note: one subsection per view: purpose, layout, the primary action, its states (empty, loading, error, filled). -->
### {{VIEW}}

Purpose: {{ONE_LINE}}. Primary action: `{{ACTION}}`. States: empty — {{TEXT}}; loading — {{WHAT}}; error — {{WHERE AND HOW}}.

## 3. Interaction rules

- Nothing blocks the interface; every long action shows a busy state on the acting control and can be cancelled.
- One primary action per view, filled; everything else secondary.
- Destructive or costly actions confirm once, saying the exact effect in one sentence.
- Empty states: one line with the action inline.
- Errors: inline, next to the control, with the underlying message verbatim; no stack traces in the UI.
- Keyboard: {{SHORTCUTS}}; every action reachable without a mouse.
- State remembered between sessions: {{WHAT}}.

## 4. Visual system

{{STYLE_IN_ONE_LINE; the anti-reference, if any}}.
- Tokens live in {{FILE}}; no raw colours or sizes outside it.
- Colours: {{NEUTRALS, ACCENT, STATUS COLOURS}}; status colours are never reused for data series.
- Type: {{FONT, SIZES}}. Spacing: {{GRID, e.g. 4 px}}. Radii: {{CARDS / BUTTONS / INPUTS}}. Icons: {{SET}}.
- Light and dark from the start; every interactive element styled for default, hover, pressed, focus and disabled.

## 5. Accessibility and copy

Text contrast ≥ 4.5:1 in both themes; focus always visible; nothing conveyed by colour alone; labels on every input. Copy: {{TONE; units and number formats}}.

## 6. Performance budgets

Start-up < {{N}} s; {{KEY_INTERACTION}} < {{N}} ms; {{LARGEST_DATA_LOAD}} < {{N}} s.

## 7. Review checklist (ui-reviewer)

Layout matches §1–2; interaction rules §3; visual system §4 in both themes; accessibility and copy §5; budgets §6 where measurable; screenshots attached to the review.
