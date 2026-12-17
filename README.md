# solo-team

Set up any research or engineering project so Claude Code can work in it as a planner with a team of cheaper subagents, then run sessions that way.

![The office: the planner and its agents at their desks, live](docs/office.png)

## Skills

| Command | What it does |
|---|---|
| `/solo-team:setup [research \| engineering \| both] [ui]` | Looks at the project, asks one round of questions, then writes `CLAUDE.md`, `docs/PRD.md`, `docs/TAD.md`, `docs/SECURITY.md`, `docs/TICKETS.md`, `docs/FRONTEND_SPECS.md` (if there is a UI), the subagent roster in `.claude/agents/` and an optional secret-blocking `.githooks/pre-commit`. Existing files are never overwritten; changes to them are proposed as diffs. Ends with a kickoff prompt for the next session. |
| `/solo-team:research-advisor [goal or question]` | Works as a critical research advisor when the goal is vague: maps the path to the goal (stages with exit and kill criteria, open questions, decisions, evidence, parking lot) in `docs/RESEARCH_MAP.md`, researches open questions with the `researcher` subagent, a Gemini Neon hand-off for deep sweeps (it writes the prompt, you run it, it fact-checks every claim) and a blind second Claude opinion, then gives options for you to decide. Guards against scope creep and confirmation bias. |
| `/solo-team:office [stop]` | Opens a live office in the browser (127.0.0.1): a top-down pixel-art office where you walk a character between desks and see each agent working, waiting for you, done or blocked, with its task, recent actions and JSON result. Talk to agents (T), approve or deny their permission requests, send one home, or assign a ticket to the planner from the board. The plugin's hooks record activity and deliver your actions, in projects with a `.claude/office/` folder. |
| `/solo-team:orchestrator [ticket]` | Runs a ticket as a planner: decides whether a team is worth it, assigns each unit the cheapest competent model, briefs subagents, reviews their work, runs the project's checks itself and records the result in `docs/TICKETS.md`. |

## Roster written by setup

`surveyor` (haiku, read-only) · `code-writer` · `implementer` · `code-reviewer` (sonnet), plus `ui-reviewer` for projects with a UI, and `researcher` and `report-writer` for research projects. Every subagent returns a compact JSON reply; reviewers report defects and never fix them.

Coding agents (`code-writer`, `implementer`, `code-reviewer`) use the [ponytail](https://github.com/DietrichGebert/ponytail) skills for lean, tested code; the planner, research and reports stay in normal prose (the generated `.claude/settings.json` keeps ponytail off for the session and scoped to those agents).

## After setup

Install ponytail once (`/plugin marketplace add DietrichGebert/ponytail`, `/plugin install ponytail@ponytail`). Run `git config core.hooksPath .githooks` once per clone if you kept the pre-commit hook, then paste the kickoff prompt into a new session.
