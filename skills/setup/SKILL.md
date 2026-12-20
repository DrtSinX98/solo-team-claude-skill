---
name: setup
description: Set up a research or engineering project for agent work. Writes CLAUDE.md, docs/PRD.md, docs/TAD.md, docs/SECURITY.md, docs/TICKETS.md, optionally docs/FRONTEND_SPECS.md and docs/RESEARCH_MAP.md, a subagent roster in .claude/agents/ and an optional secret-blocking pre-commit hook, then hands over a kickoff prompt. Use when the user runs /solo-team:setup, or asks to set up, bootstrap or onboard a project (new or existing) for Claude Code, agents or orchestration.
argument-hint: "[research | engineering | both] [ui]"
---

# Project setup for agent work

This skill turns a project folder into one that agents can work in: the rules they follow, the context files they read, the roles they can be given, and a first set of tickets. The `orchestrator` skill of this plugin then runs the sessions.

Templates are in `${CLAUDE_SKILL_DIR}/templates/`. If the variable is not expanded, find them with `find ~/.claude/plugins -path '*solo-team*/skills/setup/templates' -type d`.

## Ground rules

- **Never overwrite.** For an existing file, propose the change as a diff and wait for a yes.
- **Never invent facts.** Anything the user hasn't said and the repo doesn't show is written as `TBD (owner)` and listed in the final report.
- **Terse.** Every generated doc says what and why in as few words as possible. Delete template sections that don't apply instead of filling them with filler.
- **Keep scope.** Write the files below and nothing else: no code, no dependencies, no CI, no README changes unless asked.
- **No personal data** in the generated files beyond what the user types for this project (owner name, contact). No secrets, ever.

## 1. Look before asking

Read what exists, without changing anything:

- `README*`, the package and build files (`pyproject.toml`, `package.json`, `Cargo.toml`, `Makefile`, …), the top-level tree (two levels), `.gitignore`, the git remote and branches.
- Any existing `CLAUDE.md`, `AGENTS.md`, `.claude/agents/`, `.claude/skills/`, `docs/` and ticket or spec files.
- The test and lint commands, if the repo shows them.

An empty folder is a new project; anything else is an existing one.

**A workspace** is a folder of several git repos rather than one repo: `git rev-parse --git-dir` fails at the folder, but repos sit in it. List them with `python3 "${CLAUDE_SKILL_DIR}/../senior/repos.py" .`: repos up to 4 levels down (it skips the lanes folder, build output, caches and hidden folders), a repo-tool or manifest repo's project list first, each with its branch and remote, and which checkouts are the same repo. In a workspace, `CLAUDE.md`, the docs and `.claude/` go at the root, every session starts there, and every git step is per repo.

## 2. Ask once

Ask everything you can't infer in **one** round, with a recommended default for each. Use `AskUserQuestion` when it's available (at most 4 questions), otherwise one plain message. Skip what the arguments or the repo already answer.

1. **Type**: research (a question to answer, experiments, data, papers) / engineering (a product or tool to ship) / both.
2. **Interface**: does it have a UI? If yes, add `FRONTEND_SPECS.md` and the `ui-reviewer` agent.
3. **Git flow**: one repo (branch → review → main) / staging and production repos (work and verify in staging, then promote the verified commits). In a workspace, ask instead, per group of repos that share a flow: the integration branch of each repo (or of each release line, if the project keeps several lines across repos), who pushes, and the private and public remotes if any. Each repo also needs its **canonical path**: with one checkout, propose that path; with several (old lane folders, per-release copies), ask which one, and write `TBD (owner)` until the owner says. Never pick one yourself.
4. **Sensitive parts** (multi-select): secrets or API keys / personal or confidential data / remote compute (HPC, cloud) / none.

Then, in plain text if not yet known: the one-line goal, the stack, the test and lint commands, and who the owner is (name or role, as they want it written).

## 3. Plan, then write

For an **existing project**, list the files you will create and the diffs you will propose, and wait for a go-ahead. For a **new project**, state the list in two lines and write.

| File | Template | When |
|---|---|---|
| `CLAUDE.md` | `CLAUDE.md` | always |
| `docs/PRD.md` | `PRD.md` | always |
| `docs/TAD.md` | `TAD.md` | always |
| `docs/SECURITY.md` | `SECURITY.md` | always |
| `docs/TICKETS.md` | `TICKETS.md` | always |
| `docs/FRONTEND_SPECS.md` | `FRONTEND_SPECS.md` | the project has a UI |
| `docs/RESEARCH_MAP.md` | `RESEARCH_MAP.md` | research or both (fill Goal from the PRD; leave the rest for `/solo-team:research-advisor`) |
| `.claude/agents/surveyor.md`, `code-writer.md`, `implementer.md`, `code-reviewer.md` | `agents/` | always |
| `.claude/agents/ui-reviewer.md` | `agents/ui-reviewer.md` | the project has a UI |
| `.claude/agents/researcher.md`, `report-writer.md` | `agents/researcher.md`, `agents/report-writer.md` | research or both |
| `.claude/settings.json` | `settings.json` | always (if the file exists, merge the two `env` keys and the `permissions.ask` rule into it as a proposed diff) |
| `.claude/office/` (empty folder) and a `.claude/office/` line in `.gitignore` | — | always: opts the project into the office's activity recording (`/solo-team:office`), and puts it on the office map: `python3 "${CLAUDE_SKILL_DIR}/../office/server.py" --register "$PWD"`. In a workspace, no `.gitignore` line: the root isn't a repo |
| `.githooks/pre-commit` | `pre-commit` | the user wants it (default yes when secrets are involved); in a workspace, in each repo the user names |

If the project keeps docs elsewhere (an existing `docs/` layout, a sub-package with its own docs), use that location and change every path in `CLAUDE.md` and the agent files to match. A workspace that already keeps `TICKETS.md` or notes at the root keeps them there, the same way; say so in the report.

**How to fill a template:**
- `{{PLACEHOLDER}}` → the project's value, or `TBD (owner)`.
- Defaults when the user gives none: `{{DOCS_DIR}}` = `docs`; `{{TICKET_PREFIX}}` = 3–4 capital letters from the project name; `{{BRANCH_PREFIX}}` = the ticket prefix in lower case; `{{DATE}}` = today.
- Blocks between `<!-- if research -->` … `<!-- end -->`, `<!-- if engineering -->` … `<!-- end -->`, `<!-- if ui -->` … `<!-- end -->`, `<!-- if repo -->` … `<!-- end -->` and `<!-- if workspace -->` … `<!-- end -->`: keep the block when it applies (both research and engineering blocks for "both"), delete it otherwise, and always delete the markers themselves (a marker on its own line goes with its line, so tables stay unbroken).
- `<!-- note: … -->` lines are instructions to you: follow them, then delete them.
- Numbered sections stay numbered after deletions (renumber), because `CLAUDE.md` and tickets refer to sections by number.

**Seed `TICKETS.md`** with a first milestone of 3–6 tickets from the PRD's goals. Each ticket has scope, a checkable acceptance line and routing (which agent). Put the first two or three in **Now**. If the goals are still TBD, the first ticket is "Fill in PRD §… with the owner".

**Ponytail:** the coding agents (`code-writer`, `implementer`, `code-reviewer`) load the `ponytail` plugin's skills for code; everything else stays in normal prose. `settings.json` sets `PONYTAIL_DEFAULT_MODE` to `off` (so the planner's replies, plans and research aren't affected) and `PONYTAIL_SUBAGENT_MATCHER` to those three agents (so ponytail's hook can't reach the others even if someone turns it on). If the project renames or adds coding agents, update the matcher to match.

**Pre-commit hook:** copy it, make it executable (`chmod +x`), list the project's never-commit files in its `BLOCKED` line, and tell the user to run `git config core.hooksPath .githooks` once per clone (don't run it for them in an existing repo without asking).

## 4. Check

Before reporting, run these and fix what they find:

```bash
grep -rn '{{' CLAUDE.md docs/ .claude/agents/ .githooks/ 2>/dev/null        # leftover placeholders
python3 -m json.tool .claude/settings.json >/dev/null                       # settings still valid JSON
grep -rn '<!-- \(if\|end\|note\)' CLAUDE.md docs/ .claude/agents/ 2>/dev/null # leftover markers
head -6 .claude/agents/*.md                                                  # frontmatter: name, description, model, tools
```

Also check by reading: every path named in `CLAUDE.md` exists or is created by this setup; the routing table in `CLAUDE.md` lists exactly the agents in `.claude/agents/`; each **Now** ticket has an acceptance line.

## 5. Report

Keep it short:

1. **Files written**, and diffs proposed and still waiting for a yes. For a workspace, say so, and where the docs went if not `docs/`.
2. **Open items**: every `TBD (owner)` with its file and section.
3. **One-time steps** for the user: the `git config core.hooksPath` line; installing ponytail if it isn't (`/plugin marketplace add DietrichGebert/ponytail`, then `/plugin install ponytail@ponytail`); installing a UI skill if the `ui-reviewer` needs one.
4. **Watching the agents**: `/solo-team:office` opens the live office in the browser. **Parallel sessions**: `/solo-team:senior add <lane>` gives a senior session its own lane.
5. **Kickoff prompt**: fill `templates/kickoff.md` and give it in a code block, ready to paste as the first message of the next session.
