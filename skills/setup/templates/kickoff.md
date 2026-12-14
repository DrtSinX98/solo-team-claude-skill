<!-- note: fill and give to the user in a code block, to paste as the first message of the next Claude Code session started at the project root. -->
You are starting work on {{PROJECT_NAME}}: {{ONE_LINE_GOAL}}

Read, in this order and nothing else first: `CLAUDE.md` (the rules; they win), `docs/TICKETS.md` (start at **Now**), then only the sections of `docs/PRD.md`, `docs/TAD.md` and `docs/SECURITY.md` that the first tickets point to.

How we work: you are the planner. Run `/solo-team:orchestrator` for any ticket with more than one unit of work; for a trivial single-file change, do it yourself. Subagents are in `.claude/agents/`. Verify by running `{{TEST_COMMAND}}` and `{{LINT_COMMAND}}`, never on a subagent's word, and record each finished ticket in `docs/TICKETS.md`.

First session:
1. Confirm the environment: {{WHAT_TO_CHECK: language version, test command runs, tools the tickets need}}. Report anything that blocks a ticket before starting it.
2. {{FIRST_TICKETS: which Now tickets, in what order or in parallel, each with its review}}
3. Stop after those and give me the plan for the next tickets, with the open questions.

Open decisions I still owe you: {{TBD_LIST, or "none"}}.

Report after each ticket: commit, what to run, what is unverified, the one decision you need from me.
