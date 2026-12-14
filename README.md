# solo-team

Set up any research or engineering project so Claude Code can work in it as a planner with a team of cheaper subagents, then run sessions that way.

## Skills

| Command | What it does |
|---|---|
| `/solo-team:setup [research \| engineering \| both] [ui]` | Looks at the project, asks one round of questions, then writes `CLAUDE.md`, `docs/PRD.md`, `docs/TAD.md`, `docs/SECURITY.md`, `docs/TICKETS.md`, `docs/FRONTEND_SPECS.md` (if there is a UI), the subagent roster in `.claude/agents/` and an optional secret-blocking `.githooks/pre-commit`. Existing files are never overwritten; changes to them are proposed as diffs. Ends with a kickoff prompt for the next session. |
| `/solo-team:orchestrator [ticket]` | Runs a ticket as a planner: decides whether a team is worth it, assigns each unit the cheapest competent model, briefs subagents, reviews their work, runs the project's checks itself and records the result in `docs/TICKETS.md`. |

## Roster written by setup

`surveyor` (haiku, read-only) · `code-writer` · `implementer` · `code-reviewer` (sonnet), plus `ui-reviewer` for projects with a UI and `report-writer` for research projects. Every subagent returns a compact JSON reply; reviewers report defects and never fix them.

## After setup

Run `git config core.hooksPath .githooks` once per clone if you kept the pre-commit hook, then paste the kickoff prompt into a new session.
