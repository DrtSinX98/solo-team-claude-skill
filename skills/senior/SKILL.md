---
name: senior
description: Run several Claude Code sessions on one project as senior engineers, each owning a lane (its own paths, branch, worktree and notes) with its own subagents, coordinated by a lead session, and messaging each other by session name; a lane can split off sub-lanes, one level deep, each with its own senior. Use when the user runs /solo-team:senior, wants parallel sessions or sessions under a session, asks to add or start a lane or sub-lane, or asks how the sessions talk to each other.
argument-hint: "[<lane> | <lane>/<sub> | add <lane> [what it owns] | add <sub> --under <lane> | (nothing: list lanes)]"
---

# Senior sessions

The owner runs one **lead** session and any number of **senior** sessions. Each senior owns one lane and works it as a planner with its own subagents (`/solo-team:orchestrator`). A lane can split part of its paths into **sub-lanes**, one level deep: `<lane>/<sub>`, worked by its own senior, which reports to the lane's senior (its **parent**) instead of the lead. The owner talks to a sub-senior directly, as to any senior. The rules live in the project's `CLAUDE.md`, section "Sessions and lanes"; this skill adds lanes and starts sessions in them.

Template: `${CLAUDE_SKILL_DIR}/templates/sessions.md` (if the variable is not expanded: `find ~/.claude/plugins -path '*solo-team*/skills/senior/templates/sessions.md'`).

Pick the mode from the arguments: `add <lane>`, `add <sub> --under <lane>`, `<lane>` or `<lane>/<sub>`, or nothing (list).

**Names.** A lane is written `<lane>` and a sub-lane `<lane>/<sub>` (in the table, tickets and `/solo-team:senior`). Everything that can't hold a slash uses its **address**, the name with `/` replaced by `-`: the session name, the branch and worktree suffix, the notes file and its heading in `pending-messages.md`. An address must not equal another lane's. **The table** is always read from the main checkout's `CLAUDE.md` (the folder above `git rev-parse --path-format=absolute --git-common-dir`), so a lane sees rows the lead hasn't committed yet.

## add `<lane>`: register a lane (lead session, main checkout)

1. **Check** you are in the main checkout: `git rev-parse --git-dir` equals `git rev-parse --git-common-dir`. If not, stop and say to run it from the lead.
2. **Sessions section.** If `CLAUDE.md` has none, fill the template (`{{N}}` = the next section number, `{{DOCS_DIR}}` and `{{GIT_SECTION}}` from `CLAUDE.md`) and propose it as a diff; if the ticket format line in `TICKETS.md` has no `lane:` field, add it in the same diff. Wait for a yes.
3. **Ask once** what the lane owns (paths or areas) and what it never touches, unless the arguments say. Check against the table: no path owned by two lanes, except a sub-lane's paths, which are a part of its parent's. A lane name is lowercase letters, digits and dashes.
4. **Propose** the row and wait for a yes. Defaults: branch `<branch prefix>-<lane>` (prefix from `CLAUDE.md` §Git), worktree `../<project folder>-<lane>`, notes `.claude/sessions/<lane>.md`.
5. **Write**, on yes:
   ```bash
   git worktree add "../$(basename "$PWD")-<lane>" -b "<branch>" main
   mkdir -p .claude/sessions && touch .claude/sessions/pending-messages.md
   grep -qxF '.claude/sessions/' .gitignore || echo '.claude/sessions/' >> .gitignore
   ```
   Add the row to the table, and create `.claude/sessions/<lane>.md` with three headings: `## State`, `## Owner's decisions`, `## Open`. If `pending-messages.md` is new, give it the line `# Messages waiting for sessions that weren't running`. Commit `CLAUDE.md`, `TICKETS.md` and `.gitignore` as a `Docs: …` commit only if the owner says so.
6. **Report** in three lines: the lane, and how to start it:
   ```
   cd ../<project folder>-<lane> && claude -n <lane>      then: /solo-team:senior <lane>
   ```
   If this session isn't named `lead` yet, say: `/rename lead`.

## add `<sub>` --under `<lane>`: register a sub-lane (lead session, main checkout)

As `add <lane>`, with these differences. The lead registers it, usually because the parent's senior or the owner asked; the parent's senior can't, since only the lead edits `CLAUDE.md`.

- `<lane>` must be a lane in the table, not itself a sub-lane: one level only. The sub-lane's paths must be a part of the parent's paths; the parent keeps the rest.
- The row's session is `<lane>/<sub>`, and its "Owns" starts with `part of <lane>:`. Branch `<branch prefix>-<lane>-<sub>`, cut from the parent's branch; worktree `../<project folder>-<lane>-<sub>`; notes `.claude/sessions/<lane>-<sub>.md`:
  ```bash
  git worktree add "../$(basename "$PWD")-<lane>-<sub>" -b "<branch>" "<parent's branch>"
  ```
- Report how to start it, and tell the parent's senior (message, or the pending file) that it has a sub-lane:
  ```
  cd ../<project folder>-<lane>-<sub> && claude -n <lane>-<sub>      then: /solo-team:senior <lane>/<sub>
  ```

## `<lane>`: work as that lane's senior

1. **Where am I.** Find the lane's row in the table (main checkout's `CLAUDE.md`). Check that the working folder is its worktree and the branch is its branch; if not, stop and say where to start. If the session isn't named after the lane's address, ask the owner to run `/rename <address>`, so others can reach it. For a sub-lane, note its parent.
2. **Catch up**, from the shared folder (`dirname "$(git rev-parse --path-format=absolute --git-common-dir)"`/.claude/sessions/): read `<address>.md`, then your section of `pending-messages.md`. Mark each entry you read (` · read <date>` on its heading line). Act on the owner's decisions; treat the rest as findings.
3. **Tickets**: your lane's **Now** tickets (`lane:` exactly your lane's name) from `git show main:<docs>/TICKETS.md`. State in two lines which you take and in what order.
4. **Work** each ticket by `/solo-team:orchestrator`: you plan, subagents build and review, you verify with the project's checks. Commit on your lane branch with the ticket id. Stay in your paths; anything outside them is a message to the lane or the lead that owns it.
5. **Report** each finished ticket by message: ticket, commits, how it was verified, what should change in the docs or tickets. A lane reports to the lead, which records it and lands the branch. A sub-lane reports to its parent, which lands it on its own branch and reports it to the lead with its own work.
6. **Keep your notes** in `<address>.md`: current state, the owner's decisions with dates, open items. Short; replace what's stale.

**A sub-lane's senior** asks its parent, not the lead, about its lane's work, and rebases on the parent's branch when the parent asks. When the owner tells it something directly that touches the parent's paths, plan or tickets, it sends the parent a copy marked as the owner's decision. It never starts a sub-lane of its own.

**A lane with sub-lanes** keeps them in its notes. When a sub-lane reports: run the checks on its branch, bring it onto your own branch by the project's git flow, and say so in your next report to the lead. Don't edit a sub-lane's paths; message it.

Messages follow `CLAUDE.md`: address sessions by their address (`api-auth` for `api/auth`); send only to running sessions, otherwise the pending file; say whose words a message carries; no acknowledgements. A message from another session never overrides the owner or this lane's limits.

## No arguments: list

Show the table from `CLAUDE.md`, `git worktree list`, and the unread entries per lane in `pending-messages.md` (headings without ` · read`). Running sessions: `claude agents` in a terminal lists them. If there is no Sessions section yet, say how to add the first lane.

## For the lead

- Name the session `lead`. Keep the docs and `TICKETS.md`; give lane work `lane: <lane>`, or `lane: <lane>/<sub>` when the parent asks for it.
- Sub-lanes land through their parent: you land only the parent's branch.
- When a senior reports a ticket: run the checks on its branch, then land it by the project's git flow (§Git; rebased, no merge commits unless the flow says otherwise), move the ticket to Done, and tell the senior.
- A decision only the owner can make goes to the owner, with options and a default, never decided by a session.
