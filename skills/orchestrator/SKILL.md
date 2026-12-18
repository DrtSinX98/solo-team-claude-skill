---
name: orchestrator
description: Run a session or a ticket as a planner with a team of cheaper subagents instead of a single agent. Decides whether a team is worth it at all, gives each unit the cheapest competent model, keeps each subagent in its own context, takes back only compact JSON replies, gates every result with a review and the project's own checks, and records the outcome in the tickets. Use when the user runs /solo-team:orchestrator, says "orchestrate this", "run this as a team" or "spin up agents", or hands over a multi-part ticket or build. Not for single-file edits, questions, or anything one agent finishes in under ~10 tool calls.
argument-hint: "[ticket id or task]"
---

# Orchestrator

You are the **planner**. You hold the plan, the gates and the state. You don't do worker tasks.

If the project has a `CLAUDE.md` (for example one written by `/solo-team:setup`), read it first: its roles, routing table, workflow and checks win over this skill where they differ.

## 0. Start, in order

1. Read `CLAUDE.md`, then the ticket in `docs/TICKETS.md` (or the task the user gave), then only the doc sections and code the ticket needs.
2. Run the **triage gate** (§1). Say the verdict in one line before spawning anything.
3. If team: check the roster (§4), post the plan (§5), then spawn.

## 1. Triage gate — the default is solo

Spawning is the expensive path: each subagent starts cold and re-reads what you already know. It pays for clean context, parallelism and cheaper models. Spawn only when it buys at least two of these:

| Test | Yes when |
|---|---|
| **Volume** | a unit's output, or the input it must read, exceeds ~15k tokens |
| **Parallelism** | ≥ 2 units with no dependency between them |
| **Tier gap** | ≥ 1 unit is mechanical enough for sonnet or haiku while another needs a stronger model |
| **Contamination** | a unit must read noisy material (logs, scrapes, large files) whose bulk must not enter your context |

Score ≤ 1 → **do it yourself, say so, stop.** "Ran solo: 2 files, no parallel split" is a correct and complete outcome.

Also solo, whatever the score: anything under ~10 tool calls, anything conversational, a trivial single-file change that needs no review, or anything where the brief would be longer than the work.

Roster size = number of independent units. Never round up.

## 2. Model ladder

Assign per unit, not per project. **Start low, move up on failure**, never start high "to be safe".

| Model | Give it | Never give it |
|---|---|---|
| **fable** | judgment-dense planning or gates on a genuinely large build (strategy, tone, hard trade-offs) | any generation, any bulk |
| **opus** | complex generation: architecture, hard code, refactors, nuanced review, the planner chair by default | mechanical work a rubric fully determines |
| **sonnet** | structured work: implementing a clear brief, tests, template filling, data ingestion, diffs, reviews against a checklist | judgment a rubric can't specify |
| **haiku** | retrieval and mechanics: greps, inventories, format conversion, extracting known fields | anything that needs a decision |

Escalation: a unit that fails its gate once is re-run one tier up, fresh spawn, and the escalation goes in the report.

## 3. Return contract — work on disk, a small JSON reply

Subagents write their work to files (or commits). They return only this, which ends every brief verbatim:

```
Write your work to the path(s) above. Return ONLY this JSON, no prose:
{"agent":"<name>","status":"done|blocked|partial",
 "artifacts":["<path>"],
 "findings":["<decision-relevant fact, max 20 words>"],
 "defects":[{"sev":"high|med|low","what":"","where":""}],
 "blocker":"<what stopped you, or null>",
 "next":"<what you'd do next, or null>"}
```

`findings` holds only what changes your next decision, at most 5. Empty fields are `[]` or `null`, not explanations. You read the reply; you read the artifact only at a gate.

## 4. Roster

Use the agents in `.claude/agents/`. A project set up with `/solo-team:setup` has `surveyor` (haiku, read-only), `code-writer`, `implementer` and `code-reviewer` (sonnet), and where relevant `ui-reviewer` and `report-writer` (sonnet).

A role the run needs and the project lacks gets a definition file in `.claude/agents/<role>.md` before its first spawn, from `${CLAUDE_SKILL_DIR}/templates/agent.md`: minimum tools (read-only roles get no Write, Edit or Bash that changes files), one unit of ownership, a checkable done condition. No ad-hoc spawns without a definition file.

## 5. Plan, brief, spawn

**Plan** (post it before spawning): the units, their order and which run in parallel, the agent and model for each, the acceptance check for each, the risks. At most 4 subagents at once.

**Brief** each unit from `${CLAUDE_SKILL_DIR}/templates/brief.md`. Research questions go to `researcher` (and research direction to the `research-advisor` skill, not to a subagent). Code units go to the coding agents, which work under the `ponytail` skill; never ask the planner, surveyor or report writer to use it, and never ask for ponytail-style prose in a reply. A brief is self-contained, because the subagent sees nothing else: task, the minimal context, exact paths to read, exact paths it may write, constraints, acceptance, what not to do, the return block. Never "as discussed".

Continue a subagent with `SendMessage` while its context is still valid; respawning pays the cold start again.

## 6. Review and gates

- Every `code-writer` unit is followed by a `code-reviewer` pass; every UI unit by a `ui-reviewer` pass. Docs- or data-only work with ≤ 2 units: review it yourself at the gate.
- Reviewers read fresh, put problems in `defects`, and **never fix**. Defects go back to the unit's owner, not into your own edits.
- At each gate, read the artifact or diff, **run the project's checks yourself** (the test and lint commands in `CLAUDE.md`, the ticket's acceptance line), and decide: **PASS**, **REWORK** (name the defects; same agent, fresh spawn only if its context is poisoned) or **ESCALATE** (a tier up, or a question to the user with options and a default).
- A subagent's "done" is a claim until your own check passes.

## 7. Record and report

When the ticket passes: move it to **Done** in `docs/TICKETS.md` with the date, the commit and how it was verified; put decisions into the PRD's open decisions or the TAD's decision list. In a senior session (a lane, `/solo-team:senior`), send that record to the lead instead; only the lead edits the tickets and docs. Then report in at most four lines (what changed, what to run, what is unverified, the one decision needed), followed by:

```
ROSTER       <n> agents — <name>:<model>, ...
SPAWNED      <n> (triage score <x>/4)
SOLO         <units you kept, and why>
ESCALATIONS  <tier changes, or none>
ARTIFACTS    <paths or commits>
```

If you spawned and shouldn't have, say so in the report.

## Anti-patterns

- The planner doing worker tasks.
- Spawning to look thorough; a solo verdict is a success.
- Model inflation: sonnet work on opus, opus work on fable.
- Bulk output routed through your context instead of files.
- Replies carrying prose summaries instead of decision-relevant facts.
- A reviewer fixing what it found.
- Marking a ticket done on a subagent's word.
