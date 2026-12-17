---
name: office
description: Open the office, a small top-down pixel-art office in the browser where the user walks a character between desks and sees each agent of the project live (working, waiting for the user, done, blocked), its task, recent actions and result. Use when the user runs /solo-team:office, asks to see, watch or track the agents, or asks to stop the office.
argument-hint: "[stop]"
---

# Office

A local, watch-only view of this project's agents. The plugin's hooks write what the planner and each subagent are doing to `.claude/office/events.jsonl`; a small local server turns that into a live office at `http://127.0.0.1:<port>/`.

Paths: the server and page are in `${CLAUDE_SKILL_DIR}` (if the variable is not expanded: `find ~/.claude/plugins -path '*solo-team*/skills/office/server.py'`). Run every command from the project root.

## Open (default)

1. **Opt in.** If `.claude/office/` doesn't exist, create it, and add `.claude/office/` to `.gitignore` if it isn't covered. Recording starts with the next event; say so in one line.
2. **Already running?** If `.claude/office/server.pid` exists, check it:
   ```bash
   PORT=$(cat .claude/office/server.port 2>/dev/null); curl -fsS "http://127.0.0.1:${PORT}/health"
   ```
   If that answers with this project's path, reuse it and go to step 4.
3. **Start** it in the background, detached from this session. The server takes the first free port from 4777 and writes it to `server.port`:
   ```bash
   nohup python3 "${CLAUDE_SKILL_DIR}/server.py" --project "$PWD" --port 4777 --port-file .claude/office/server.port > .claude/office/server.log 2>&1 &
   echo $! > .claude/office/server.pid
   sleep 1; PORT=$(cat .claude/office/server.port); curl -fsS "http://127.0.0.1:$PORT/health"
   ```
   If the health check fails, show the last lines of `.claude/office/server.log` and stop.
4. **Open the browser**: `open "http://127.0.0.1:$PORT/"` on macOS, `xdg-open` on Linux, `start` on Windows. If that fails, just give the link.
5. **Report** in two lines: the link, and the controls (arrow keys or WASD to walk, E or Space to talk to an agent or read a board, Esc to close).

## Stop (`/solo-team:office stop`)

```bash
kill "$(cat .claude/office/server.pid)" 2>/dev/null; rm -f .claude/office/server.pid .claude/office/server.port
```

Recording continues while `.claude/office/` exists; to stop recording too, the user can delete that folder.

## Notes

- The server listens on 127.0.0.1 only and never writes to the project. The page only reads.
- Requires `python3` (standard library only). Events are kept short: file names, not contents; a command's first word only. The log rotates at 5 MB.
- Desks come from `.claude/agents/*.md` (up to 12); the ticket board from `docs/TICKETS.md`; the research board from `docs/RESEARCH_MAP.md`.
