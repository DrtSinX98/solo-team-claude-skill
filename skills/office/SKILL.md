---
name: office
description: Open the office, a top-down pixel-art building in the browser with a main office where the advisor (the lead session), its researcher and co-advisor sit at a round table, a grid of connected offices for the other sessions (senior lanes), a desk per working subagent and a lounge, where the user walks a character around, sees everyone live (working, waiting, done, blocked) and the messages sessions send each other, and can talk to sessions, answer permission requests and hand out tickets. Subagents are watched, not addressed: they take their work from their session. Use when the user runs /solo-team:office, asks to see, watch, track or talk to the agents or sessions, or asks to stop the office.
argument-hint: "[stop]"
---

# Office

A local view of each project's sessions and agents that the user can also act from. The plugin's hooks write what each session and each subagent is doing to `.claude/office/events.jsonl` (sessions in a git worktree of the project, such as senior lanes, write to the main checkout's office); one small local server turns that into a live office per project at `http://127.0.0.1:<port>/`, and hands what the user does there back to the hooks. Every project opened this way gets a building in the same town outside; walking through a building's door enters that project's office.

Paths: the server and page are in `${CLAUDE_SKILL_DIR}` (if the variable is not expanded: `find ~/.claude/plugins -path '*solo-team*/skills/office/server.py'`). Run every command from the project root.

## Open (default)

1. **Opt in.** If `.claude/office/` doesn't exist, create it, and add `.claude/office/` to `.gitignore` if it isn't covered. Recording starts with the next event; say so in one line.
2. **Put it on the map.** This adds the project to `~/.claude/solo-team/offices.json` (once) and prints its office id:
   ```bash
   ID=$(python3 "${CLAUDE_SKILL_DIR}/server.py" --register "$PWD")
   ```
3. **Already running?** One server serves every project on the map:
   ```bash
   D="$HOME/.claude/solo-team"; PORT=$(cat "$D/server.port" 2>/dev/null); curl -fsS "http://127.0.0.1:${PORT}/health"
   ```
   If that answers with `"app": "solo-team office"`, reuse it and go to step 5.
4. **Start** it in the background, detached from this session. It takes the first free port from 4777 and writes it to `server.port`:
   ```bash
   nohup python3 "${CLAUDE_SKILL_DIR}/server.py" --port 4777 --port-file "$D/server.port" > "$D/server.log" 2>&1 &
   echo $! > "$D/server.pid"
   sleep 1; PORT=$(cat "$D/server.port"); curl -fsS "http://127.0.0.1:$PORT/health"
   ```
   If the health check fails, show the last lines of `$D/server.log` and stop.
5. **Open the browser** on this project's office: `open "http://127.0.0.1:$PORT/?p=$ID"` on macOS, `xdg-open` on Linux, `start` on Windows. If that fails, just give the link.
6. **Report** in two lines: the link, and the controls (arrow keys or WASD to walk; E or Space to open a desk, a board or the mailbox and pick an action; T to message whoever you face; + and − (or the mouse wheel) to zoom, M for the world map; click on yourself to choose your character; Esc to close; the lounge's main door leads outside to the other projects' offices).

## Stop (`/solo-team:office stop`)

Stops the server, which closes every project's office:

```bash
D="$HOME/.claude/solo-team"; kill "$(cat "$D/server.pid")" 2>/dev/null; rm -f "$D/server.pid" "$D/server.port"
```

Recording continues while `.claude/office/` exists. A project leaves the map when its `.claude/office/` folder is deleted (that stops recording too), or when its line is removed from `~/.claude/solo-team/offices.json`.

## What the user can do there, and how it reaches the agents

| In the office | Delivered by the hooks |
|---|---|
| **Talk** to a session at its senior desk (T, or E → Talk); T at a junior's desk writes to its senior, naming the junior's task | at the session's next tool call, at the end of its turn (it continues), or with the user's next prompt if it is idle |
| **Allow / Deny** a permission request, the session's own or one of its juniors', at the senior desk | the permission hook waits up to 45 s for the answer **only while the office page is open**; otherwise, or on timeout, the normal prompt appears in the terminal |
| **Give a ticket** to a session, at its desk or the ticket board | a message to that session to start it (the ticket's lane is offered first) |

Juniors' desks are view-only, as in Claude Code: a subagent takes its work from its session, and anything it needs from the user comes through that session.

Messages are shown as the user's own instruction, sent from the office. An idle session can't be woken by a hook; the message waits for the next prompt.

What else is in the building: a letter flies between rooms when one session messages another (`SendMessage`); the **mailbox** holds unread messages for sessions that weren't running (`.claude/sessions/pending-messages.md`); the advisor's **researcher** and **co-advisor** (`.claude/guests.json`: a CLI such as Gemini CLI or Codex, a Claude session, or by hand) sit at the **round table in the main office** with the advisor and an empty chair for the user (walk onto it to sit; E at the table opens the meeting menu), each as an original creature that shows when it is consulted, has replied, or has a result waiting for the fact-check, with letters across the table; pressing E shows the last exchange, read-only, since they only talk through the advisor; the **lounge** holds the boards, the mailbox and a coffee machine, and its main door leads outside, a separate view of a small town with a building per project on the map (named over its door, a lit window per session at work, a flag when someone inside waits for you), joined by roads among grass and trees: walk through a door to enter that project's office; the **hire board** lists the roster in `.claude/agents/` with each agent's last result.

## Notes

- The server listens on 127.0.0.1 only. It writes only inside each project's `.claude/office/` (inbox, decisions, a heartbeat for the project whose office is open) and the map, `~/.claude/solo-team/offices.json`. Its POST endpoints need the per-run token embedded in the page and a same-origin request, so other websites can't send anything to the agents.
- Requires `python3` (standard library only). Events are kept short: file names, not contents; a command's first word only. The log rotates at 5 MB.
- The bottom of the building is the **main office** and the **lounge**, side by side, so the main office stays apart. The main office has its own colours: the advisor (the lead session, in the main checkout) sits at its round table, with 4 junior desks beside it. Every other session gets an office in the grid above when it starts: up to 2 rows while the grid widens to 4 columns, then one more row on top for every 4 more sessions (up to 16; the camera follows the player). An office empties when its session ends or has been quiet for 30 minutes; the leftover cells of an incomplete top row are libraries, so there are no gaps. Offices are named by lane (`/solo-team:senior <lane>`) or the worktree folder and have 4 junior desks each (more show as `+n` on the sign). Neighbouring offices open into each other through inside doors; the grid's bottom row and the main office open into the lounge.
- Each session shows by its own name, the one set with `claude -n` or `/rename` (read from Claude Code's `~/.claude/sessions/` files, and recorded in the events), else its lane, else its folder, else its short id; a session named after a lane address (`api-auth`) is that lane's senior. A resumed or restarted session keeps its name, lane and office. The advisor's chair is the session named `lead`, or, if none is, an unnamed session in the main checkout.
- The ticket board reads `docs/TICKETS.md`; the research board `docs/RESEARCH_MAP.md`.
