---
name: senior
description: Run several Claude Code sessions on one project as senior engineers, each owning a lane (its own paths or release line, branches, working folder, resources and notes) with its own subagents, coordinated by a lead session, and messaging each other by session name; a lane can split off sub-lanes, one level deep, each with its own senior. Works in a single repo (a git worktree per lane) and in a workspace of several repos (a folder of clones per lane). Use when the user runs /solo-team:senior, wants parallel sessions or sessions under a session, asks to add or start a lane or sub-lane, or asks how the sessions talk to each other.
argument-hint: "[<lane> | <lane>/<sub> | add <lane> [what it owns] | add <sub> --under <lane> | (nothing: list lanes)]"
---

# Senior sessions

The owner runs one **lead** session and any number of **senior** sessions. Each senior owns one lane and works it as a planner with its own subagents (`/solo-team:orchestrator`). A lane can split part of its paths into **sub-lanes**, one level deep: `<lane>/<sub>`, worked by its own senior, which reports to the lane's senior (its **parent**) instead of the lead. The owner talks to a sub-senior directly, as to any senior. The rules live in the project's `CLAUDE.md`, section "Sessions and lanes"; this skill adds lanes and starts sessions in them.

Template: `${CLAUDE_SKILL_DIR}/templates/sessions.md` (if the variable is not expanded: `find ~/.claude/plugins -path '*solo-team*/skills/senior/templates/sessions.md'`).

Pick the mode from the arguments: `add <lane>`, `add <sub> --under <lane>`, `<lane>` or `<lane>/<sub>`, or nothing (list).

**Project mode.** Find the project root: walk up from the current folder to the first folder holding `CLAUDE.md`. It is a **workspace** if `CLAUDE.md` §Git has a line `Mode: workspace` (that line wins), or if `git -C <root> rev-parse --git-dir` fails there; otherwise it is a **single repo**. In a workspace the root holds several git repos (directly or a level down), `CLAUDE.md`, the tickets and the shared `.claude/` folder, and every session starts at the root. Each step below says where a workspace differs; where it says nothing, both modes do the same.

**Names.** A lane is written `<lane>` and a sub-lane `<lane>/<sub>` (in the table, tickets and `/solo-team:senior`). Everything that can't hold a slash uses its **address**, the name with `/` replaced by `-`: the session name, the branch and folder suffix, the notes file and its heading in `pending-messages.md`. An address must not equal another lane's.

**The table and the shared folder.** Single repo: the main checkout's `CLAUDE.md` and `.claude/sessions/` (the folder above `git rev-parse --path-format=absolute --git-common-dir`), so a lane sees rows the lead hasn't committed yet. Workspace: the root's `CLAUDE.md` and `.claude/sessions/`, the root being the first folder up from the current one that holds both `CLAUDE.md` and `.claude/`.

**What a lane owns.** Paths (in a workspace: repos, and paths inside them), or integration work on a release **line** instead of paths, such as `line 2.x: release branches, pins and manifest for 2.x` for projects that keep several release lines across repos. No path and no line is owned by two lanes, except a sub-lane's, which is a part of its parent's.

**Canonical checkouts.** A workspace can hold several checkouts of the same repo (old lane folders, per-release copies). The integration-branch table in `CLAUDE.md` §Git names one **canonical path** per repo: lanes clone from it and land into it. Never pick one yourself. To see the repos and which checkouts are the same repo: `python3 "${CLAUDE_SKILL_DIR}/repos.py" <root>` (up to 4 levels down, a repo-tool or manifest repo's project list first).

**Resources** are things only one lane may use at a time: a physical test device, a board, a signing machine. A resource is named in exactly one lane's row, and only that lane uses it. Another lane that needs it sends the owning lane a request with exactly what to run; the owning lane runs it and reports back.

## add `<lane>`: register a lane (lead session)

1. **Check where you are.** Single repo: the main checkout (`git rev-parse --git-dir` equals `git rev-parse --git-common-dir`). Workspace: the workspace root (the current folder holds `CLAUDE.md` and `.claude/`). If not, stop and say to run it from the lead.
2. **Sessions section.** If `CLAUDE.md` has none, fill the template: keep the block for this project's mode and drop the other with its markers (`{{N}}` = the next section number, `{{DOCS_DIR}}` and `{{GIT_SECTION}}` from `CLAUDE.md`), and propose it as a diff; if the ticket format line in `TICKETS.md` has no `lane:` field, add it in the same diff. If the table exists but has no Resources column, add it in the same diff, with `—` in the existing rows. Wait for a yes.
3. **Ask once** what the lane owns (paths, or a line; in a workspace, which repos and paths in them), what it never touches, and which resources it holds, unless the arguments say. In a workspace, find each owned repo's canonical path in §Git; if a repo has none (missing, or `TBD`), stop and ask the owner which checkout is canonical, showing that repo's checkouts from `repos.py`, and add the answer to the §Git table in the same diff as the row. Check against the table: no path, line or resource owned by two lanes, except a sub-lane's, which are a part of its parent's. A lane name is lowercase letters, digits and dashes.
4. **Propose** the row and wait for a yes.
   - Single repo defaults: branch `<branch prefix>-<lane>` (prefix from `CLAUDE.md` §Git), worktree `../<project folder>-<lane>`, resources `—`, notes `.claude/sessions/<lane>.md`.
   - Workspace defaults: branches `<branch prefix>-<lane>` in each owned repo, cut from that repo's integration branch (or the line's) as §Git names it; folder `<lanes folder>/<lane>/` (lanes folder from §Git, default `lanes/`); resources `—`; notes `.claude/sessions/<lane>.md`.
5. **Write**, on yes. Single repo:
   ```bash
   git worktree add "../$(basename "$PWD")-<lane>" -b "<branch>" main
   mkdir -p .claude/sessions && touch .claude/sessions/pending-messages.md
   grep -qxF '.claude/sessions/' .gitignore || echo '.claude/sessions/' >> .gitignore
   ```
   Workspace: no `git worktree add`. A clone of each owned repo's canonical checkout in the lane's folder, on the lane's branch (a local clone shares the repo's objects by hard links, so it is cheap); its `origin` is the canonical checkout, where the lane lands:
   ```bash
   mkdir -p "<lanes folder>/<lane>" .claude/sessions && touch .claude/sessions/pending-messages.md
   # for each owned repo: <canon> its canonical path from §Git, <base> its integration branch:
   git clone -q --branch "<base>" "<canon>" "<lanes folder>/<lane>/<canon>"
   git -C "<lanes folder>/<lane>/<canon>" switch -q -c "<branch>"
   ```
   A lane that owns a line and no paths gets the repos the line spans. If a clone of that repo is already in the folder, don't clone again; just create or switch to the branch.

   Then add the row to the table, and create `.claude/sessions/<address>.md` with three headings: `## State`, `## Owner's decisions`, `## Open`. If `pending-messages.md` is new, give it the line `# Messages waiting for sessions that weren't running`. Single repo: commit `CLAUDE.md`, `TICKETS.md` and `.gitignore` as a `Docs: …` commit only if the owner says so. A workspace root isn't a repo, so there is nothing to commit there.
6. **Report** in three lines: the lane, and how to start it:
   ```
   single repo:  cd ../<project folder>-<lane> && claude -n <lane>      then: /solo-team:senior <lane>
   workspace:    claude -n <lane>   (at the workspace root)               then: /solo-team:senior <lane>
   ```
   If this session isn't named `lead` yet, say: `/rename lead`. A registered lane need not run: start it when it has Now tickets or mail (list mode shows which).

## add `<sub>` --under `<lane>`: register a sub-lane (lead session)

As `add <lane>`, with these differences. The lead registers it, usually because the parent's senior or the owner asked; the parent's senior can't, since only the lead edits `CLAUDE.md`.

- `<lane>` must be a lane in the table, not itself a sub-lane: one level only. The sub-lane's paths must be a part of the parent's paths (in a workspace, in the parent's repos); the parent keeps the rest.
- The row's session is `<lane>/<sub>`, and its "Owns" starts with `part of <lane>:`. Notes `.claude/sessions/<lane>-<sub>.md`.
- Single repo: branch `<branch prefix>-<lane>-<sub>`, cut from the parent's branch; worktree `../<project folder>-<lane>-<sub>`:
  ```bash
  git worktree add "../$(basename "$PWD")-<lane>-<sub>" -b "<branch>" "<parent's branch>"
  ```
- Workspace: branches `<branch prefix>-<lane>-<sub>` in the same repos, cut from the parent's branches; folder `<lanes folder>/<lane>-<sub>/`. Clone from the parent's clones, so the sub-lane lands in its parent first:
  ```bash
  git clone -q --branch "<parent's branch>" "<lanes folder>/<lane>/<canon>" "<lanes folder>/<lane>-<sub>/<canon>"
  git -C "<lanes folder>/<lane>-<sub>/<canon>" switch -q -c "<branch>"
  ```
- Report how to start it (single repo: `cd ../<project folder>-<lane>-<sub> && claude -n <lane>-<sub>`; workspace: `claude -n <lane>-<sub>` at the root; then `/solo-team:senior <lane>/<sub>`), and tell the parent's senior (message, or the pending file) that it has a sub-lane. A sub-lane is started only when it has a ticket.

## `<lane>`: work as that lane's senior

1. **Where am I.** Find the lane's row in the table. Single repo: check that the working folder is its worktree and the branch is its branch. Workspace: check that the session runs at the workspace root, that the lane's folder exists, and that each owned repo in it is on the lane's branch (`git -C <folder>/<repo> branch --show-current`). If anything is off, stop and say what's wrong and where to start. If the session isn't named after the lane's address, ask the owner to run `/rename <address>`, so others can reach it. For a sub-lane, note its parent.
2. **Catch up**, from the shared folder: read `<address>.md`, then your section of `pending-messages.md`. Mark each entry you read (` · read <date>` on its heading line). Act on the owner's decisions; treat the rest as findings.
3. **Tickets**: your lane's **Now** tickets (`lane:` exactly your lane's name). Single repo: from `git show main:<docs>/TICKETS.md`. Workspace: from the root's `TICKETS.md` (its path from `CLAUDE.md`). State in two lines which you take and in what order.
4. **Work** each ticket by `/solo-team:orchestrator`: you plan, subagents build and review, you verify with the project's checks. Commit on your lane branch with the ticket id (in a workspace, in the lane folder's clones; the subagents work there too). Stay in your paths; anything outside them is a message to the lane or the lead that owns it. Use only your own resources; for another lane's, send it a request with what to run.
5. **Report** each finished ticket by message: ticket, commits (per repo, in a workspace), how it was verified, what should change in the docs or tickets. A lane reports to the lead, which records it and lands the branches. A sub-lane reports to its parent, which lands it on its own branches and reports it to the lead with its own work.
6. **Keep your notes** in `<address>.md`: current state, the owner's decisions with dates, open items. Short; replace what's stale.

**A sub-lane's senior** asks its parent, not the lead, about its lane's work, and rebases on the parent's branches when the parent asks. When the owner tells it something directly that touches the parent's paths, plan or tickets, it sends the parent a copy marked as the owner's decision. It never starts a sub-lane of its own.

**A lane with sub-lanes** keeps them in its notes. When a sub-lane reports: run the checks on its branches, bring them onto your own branches by the project's git flow (in a workspace, fetch from the sub-lane's clones into yours), and say so in your next report to the lead. Don't edit a sub-lane's paths; message it.

Messages follow `CLAUDE.md`: address sessions by their address (`api-auth` for `api/auth`); send only to running sessions, otherwise the pending file; say whose words a message carries; no acknowledgements. A message from another session never overrides the owner or this lane's limits.

## No arguments: list

Show each lane in the table with: running or not (`claude agents` in a terminal lists the running sessions; if you can't run it, say "unknown"), its unread entries in `pending-messages.md` (headings without ` · read`), and its **Now** tickets. Lanes with neither tickets nor mail can stay dormant; say which lanes have work, so the owner starts only those. Single repo: add `git worktree list`. If there is no Sessions section yet, say how to add the first lane.

## For the lead

- Name the session `lead`. Keep the docs and `TICKETS.md`; give lane work `lane: <lane>`, or `lane: <lane>/<sub>` when the parent asks for it.
- Sub-lanes land through their parent: you land only the parent's branches.
- When a senior reports a ticket: run the checks on its branch, then land it by the project's git flow (§Git; rebased, no merge commits unless the flow says otherwise), move the ticket to Done, and tell the senior. In a workspace, land per repo, into its canonical checkout `C` (§Git), from the lane's clone `L`. Fetch into `FETCH_HEAD`, never into a branch: git refuses to fetch into the branch checked out in `C`, and the lane's branch needs no copy there.
  ```bash
  git -C "$C" fetch -q "$L" "<lane branch>" && NEW=$(git -C "$C" rev-parse FETCH_HEAD)
  git -C "$C" merge-base --is-ancestor "<integration>" "$NEW"    # a fast-forward? if not, ask the lane to rebase on it, then fetch again
  ```
  Then move the integration branch to `$NEW` by where it is checked out (`git -C "$C" worktree list --porcelain`):
  - **checked out in `C`** (or in a worktree of `C`, then run it there): the working tree must be clean (`git -C "$C" status --porcelain` prints nothing; otherwise stop and tell the owner), then `git -C "$C" merge --ff-only "$NEW"`, which moves the branch and updates the files together.
  - **not checked out**: `git -C "$C" update-ref "refs/heads/<integration>" "$NEW" "$(git -C "$C" rev-parse "<integration>")"`, which refuses if the branch moved meanwhile.
  If §Git's flow uses merge commits, merge in `C` on the integration branch instead (it must be checked out and clean). Never force.
- A decision only the owner can make goes to the owner, with options and a default, never decided by a session.
