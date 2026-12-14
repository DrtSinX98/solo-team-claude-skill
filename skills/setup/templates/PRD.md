# PRD — {{PROJECT_NAME}}

Status: draft v0.1, {{DATE}}. Owner: {{OWNER}}. How this document is used: `CLAUDE.md`.

## 1. What it is

{{TWO_OR_THREE_SENTENCES: what the project produces and for whom.}}

<!-- if research -->
## 2. Research question

{{THE_QUESTION, in one sentence.}}

Hypotheses:
- H1 {{HYPOTHESIS}}

Why it matters: {{ONE_OR_TWO_SENTENCES}}.

## 3. Prior work and gap

- {{REFERENCE — what it shows, what it leaves open}}

The gap this project fills: {{ONE_SENTENCE}}.

## 4. Scope

In: {{WHAT_IS_STUDIED: systems, data, methods}}.
Out: {{WHAT_IS_EXPLICITLY_NOT_STUDIED}}.

## 5. Data and methods

| Data | Source | Size / format | Status |
|---|---|---|---|
| {{DATASET}} | {{SOURCE}} | {{SIZE}} | {{have / to collect}} |

Methods: {{MODELS, EXPERIMENTS, BASELINES}}.

## 6. Risks

- {{RISK — what would make the question unanswerable, and the fallback}}

## 7. Deliverables

- {{PAPER, DATASET, CODE RELEASE, THESIS CHAPTER, TALK}}
<!-- end -->
<!-- if engineering -->
## 2. Who it is for

| User | Needs |
|---|---|
| {{USER}} | {{NEEDS}} |

## 3. Problem

{{WHAT_IS_PAINFUL_TODAY, in two or three sentences.}}

## 4. Goals ({{FIRST_RELEASE}})

- G1 {{GOAL}}

## 5. Non-goals ({{FIRST_RELEASE}})

- {{NON_GOAL}}

## 6. Functional requirements

F1 {{REQUIREMENT}}

## 7. Non-functional requirements

- {{PERFORMANCE, PLATFORMS, OFFLINE, ACCESSIBILITY, FORMATS}}
<!-- end -->

## 8. Success criteria

<!-- note: checkable statements. Research: what result answers the question, at what significance or accuracy. Engineering: what a user can do end to end. -->
- {{CRITERION}}

## 9. Open decisions (defaults in bold)

| # | Decision | Options | Default |
|---|---|---|---|
| D1 | {{DECISION}} | **{{DEFAULT_OPTION}}**, {{OTHER_OPTION}} | {{DEFAULT_OPTION}} |

## 10. Milestones

M0 {{MILESTONE}} → M1 {{MILESTONE}}. `docs/TICKETS.md` holds the tickets per milestone.
