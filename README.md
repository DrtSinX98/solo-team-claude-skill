# solo-team

Set up any research or engineering project so Claude Code can work in it as a planner with a team of cheaper subagents, then run sessions that way.

![The office in motion: in one project's office a senior asks for permission and the user walks over and allows it, then steps out of the lounge door into the town, walks the road to another project's building flagged as waiting, goes in and answers its senior too](docs/office.gif)

## Install

In Claude Code:

```
/plugin marketplace add DrtSinX98/solo-team-claude-skill
/plugin install solo-team@solo-team
```

Update with `/plugin marketplace update solo-team`, then restart. Needs `git` and `python3` (the office and its hooks use the standard library only). Optional: the [ponytail](https://github.com/DietrichGebert/ponytail) plugin for the coding agents, and Gemini CLI or Codex for the research advisor's researcher and co-advisor.

## Skills

| Command | What it does |
|---|---|
| `/solo-team:setup [research \| engineering \| both] [ui]` | Looks at the project, asks one round of questions, then writes `CLAUDE.md`, `docs/PRD.md`, `docs/TAD.md`, `docs/SECURITY.md`, `docs/TICKETS.md`, `docs/FRONTEND_SPECS.md` (if there is a UI), the subagent roster in `.claude/agents/` and an optional secret-blocking `.githooks/pre-commit`. Existing files are never overwritten; changes to them are proposed as diffs. Ends with a kickoff prompt for the next session. |
| `/solo-team:research-advisor [goal or question]` | Works as a critical research advisor when the goal is vague: maps the path to the goal (stages with exit and kill criteria, open questions, decisions, evidence, parking lot) in `docs/RESEARCH_MAP.md`, researches open questions with the `researcher` subagent, a **researcher** for deep sweeps and a **co-advisor** for blind second opinions, then gives options for you to decide; it fact-checks every claim. The two roles are optional and set in `.claude/guests.json`: a CLI with your own login (Gemini CLI and Codex by default, any model, run once and read-only per message), a Claude Code session, or by hand (a manual Neon hand-off, `claude -p`). Only the advisor talks to them, and every message needs your yes (a `permissions.ask` rule makes each send prompt you). Guards against scope creep and confirmation bias. |
| `/solo-team:senior [<lane> \| add <lane> \| add <sub> --under <lane>]` | Runs several Claude Code sessions on one project: a lead plus senior sessions that each own a lane (paths, branch, git worktree, notes) and run their own subagents. `add` registers a lane (a "Sessions and lanes" section in `CLAUDE.md`, the worktree, the notes file); `<lane>` starts a session as that lane's senior. A lane can split off sub-lanes one level deep (`<lane>/<sub>`): each has its own senior, which you can talk to directly, works on a branch cut from its parent's, and reports to the parent's senior, which lands it. In a workspace (a folder of several repos, `Mode: workspace` in `CLAUDE.md` §Git), every session starts at the root and each lane gets a folder of clones on its branches instead of a worktree, cloned from and landed into the one canonical checkout of each repo that `CLAUDE.md` names (`repos.py` lists the repos up to 4 levels down, a manifest's projects first, and which checkouts are the same repo); lanes can own a release line instead of paths, and resources (a test device, a signing machine) that only they may use. Lanes can stay dormant: the list shows which have tickets or mail. Sessions message each other by name with Claude Code's `SendMessage`; messages for a session that isn't running wait in `.claude/sessions/pending-messages.md`. Every message says whether it carries the owner's decision or the sender's own finding. |
| `/solo-team:office [stop]` | Opens a live office in the browser (127.0.0.1): a top-down pixel-art building: a main office beside the lounge where the advisor, its researcher and co-advisor sit at a round table with a chair for you, a compact grid of connected offices above for the senior sessions (up to 2 rows while it widens to 4 columns, then more rows; the leftover cells of an incomplete row are libraries), a desk per working subagent, and a lounge with the boards, a mailbox and a coffee machine. Every set-up project gets a building in one town outside (the lounge's main door leads there); walk into a building for that project's office. Zoom in and out (+/−, the mouse wheel, or the buttons in the corner), click on yourself to choose your character (guy, girl, dragon, cyborg, pirate, ninja, Santa or God, kept in your browser), or open the world map (M) from anywhere: the whole town, every project's building with its sessions, a flag where someone waits for you, and where you are. Walk a character around and see everyone working, waiting for you, done or blocked; letters fly between rooms and across the table when sessions message each other or the advisor consults its researcher or co-advisor. Sessions beyond the 16th office are listed on the ticket board ("+n more"), where you can answer them too. Talk to a session (T), answer its permission requests and its juniors', or give it a ticket; juniors are watched, not addressed, since they take their work from their session. The plugin's hooks record activity and deliver your actions, in projects with a `.claude/office/` folder. |
| `/solo-team:orchestrator [ticket]` | Runs a ticket as a planner: decides whether a team is worth it, assigns each unit the cheapest competent model, briefs subagents, reviews their work, runs the project's checks itself and records the result in `docs/TICKETS.md`. |

## Roster written by setup

`surveyor` (haiku, read-only) · `code-writer` · `implementer` · `code-reviewer` (sonnet), plus `ui-reviewer` for projects with a UI, and `researcher` and `report-writer` for research projects. Every subagent returns a compact JSON reply; reviewers report defects and never fix them.

Coding agents (`code-writer`, `implementer`, `code-reviewer`) use the [ponytail](https://github.com/DietrichGebert/ponytail) skills for lean, tested code; the planner, research and reports stay in normal prose (the generated `.claude/settings.json` keeps ponytail off for the session and scoped to those agents). The coding and review agents and the `surveyor` also keep their own text terse (a Voice section in each agent file); you never read it, and the `researcher`, `report-writer`, briefs, messages and files stay in normal prose.

## After setup

Install ponytail once (`/plugin marketplace add DietrichGebert/ponytail`, `/plugin install ponytail@ponytail`). Run `git config core.hooksPath .githooks` once per clone if you kept the pre-commit hook, then paste the kickoff prompt into a new session.
