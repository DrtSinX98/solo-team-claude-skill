#!/usr/bin/env python3
"""solo-team office: a local view of each project's sessions and agents, and a way to talk to them.

One server for all projects on the map: the projects listed in the registry
(~/.claude/solo-team/offices.json) that still have a .claude/office/ folder. Serves index.html,
/campus (the buildings outside) and /state?p=<id> (one project's office) on 127.0.0.1. State is rebuilt from
.claude/office/events.jsonl (written by the plugin's hooks, for every session of the project,
worktrees included), the roster in .claude/agents/*.md, TICKETS.md and RESEARCH_MAP.md (in docs/, else at the root),
docs/research/neon/ and .claude/sessions/pending-messages.md. Standard library only.

POST /say (a message to a session) and /decide (Allow/Deny) take the user's input from the page and leave it in
.claude/office/inbox/ and .claude/office/decisions/ for the hooks to deliver. They need the
per-run token embedded in the page and a same-origin request, so no other website can use them.
The server writes only inside the projects' .claude/office/ folders and the registry.

Usage: server.py --register DIR                 add a project to the map, print its id, exit
       server.py [--project DIR] [--port 4777] [--port-file FILE]
Takes the first free port from --port (up to 20 tries) and writes it to --port-file.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import time
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
DONE_SHOW_S = 20          # a finished agent stays at its desk this long
PLANNER_IDLE_S = 90       # a session counts as idle after this long without events
SESSION_GONE_S = 1800     # a session with no events this long leaves the building
MAIL_SHOW_S = 60          # messages between sessions are animated for this long after they're sent
STALE_S = 600             # a subagent with no events this long is gone (e.g. its session crashed)
TAIL_LINES = 4000         # events read per refresh
MAX_TEXT = 1000           # longest message the office accepts
KEEP_DELIVERED = 50       # delivered messages kept for the page
ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
REGISTRY = os.path.join(os.path.expanduser("~"), ".claude", "solo-team", "offices.json")


def office_id(root):
    return hashlib.sha1(root.encode()).hexdigest()[:10]


def registered(path):
    try:
        ps = json.load(open(path, encoding="utf-8")).get("projects", [])
    except (OSError, ValueError, AttributeError):
        return []
    return [p for p in ps if isinstance(p, str)]


def register(path, root):
    root = os.path.abspath(root)
    ps = registered(path)
    if root not in ps:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"projects": ps + [root]}, f, indent=1)
        os.replace(tmp, path)
    return office_id(root)


def offices(path):
    """The projects on the map: registered, and still recording (a .claude/office/ folder)."""
    out = [{"id": office_id(r), "root": r, "name": os.path.basename(r) or r}
           for r in registered(path) if os.path.isdir(os.path.join(r, ".claude", "office"))]
    dup = Counter(o["name"] for o in out)
    for o in out:                       # two projects with the same folder name: add the parent's
        if dup[o["name"]] > 1:
            o["name"] = f"{o['name']} ({os.path.basename(os.path.dirname(o['root']))})"
    return out


def frontmatter(path):
    """name, model and description from an agent file's YAML frontmatter (simple key: value lines)."""
    out = {}
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return out
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    if not m:
        return out
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        if k.strip() in ("name", "model", "description"):
            out[k.strip()] = v.strip().strip('"')
    return out


def roster(root):
    d = os.path.join(root, ".claude", "agents")
    agents = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith(".md"):
            fm = frontmatter(os.path.join(d, f))
            name = fm.get("name") or f[:-3]
            agents.append({"name": name, "model": fm.get("model", ""), "description": fm.get("description", "")[:200]})
    return agents


def doc_path(root, name):
    """A project doc: docs/<name>, else <name> at the root (a workspace may keep them there)."""
    p = os.path.join(root, "docs", name)
    return p if os.path.isfile(p) else os.path.join(root, name)


def tickets(root):
    """Ticket titles per section of TICKETS.md: Now, Next, Blocked, Done (first 6 each), with their lane in brackets."""
    try:
        text = open(doc_path(root, "TICKETS.md"), encoding="utf-8").read()
    except OSError:
        return None
    out, cur = {}, None
    for line in text.splitlines():
        h = re.match(r"^##\s+(Now|Next|Blocked|Done)\b", line)
        if h:
            cur = h.group(1)
            out[cur] = []
            continue
        if line.startswith("## "):
            cur = None
        if cur and line.lstrip().startswith("- ") and len(out[cur]) < 6:
            t = re.search(r"\*\*(.+?)\*\*", line)
            item = re.sub(r"\s+", " ", (t.group(1) if t else line.lstrip()[2:]).strip())[:80]
            lane = re.search(r"lane:\s*`?([a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)?)", line)
            out[cur].append(item + (f" ({lane.group(1)})" if lane else ""))
    return out


def research(root):
    """Stages and top open questions of RESEARCH_MAP.md, if the project has one."""
    try:
        text = open(doc_path(root, "RESEARCH_MAP.md"), encoding="utf-8").read()
    except OSError:
        return None
    stages = [re.sub(r"\s+", " ", m.group(1))[:90] for m in re.finditer(r"^###\s+(S\d+.*)$", text, re.M)]
    q = re.search(r"^## Open questions\n(.*?)(^## |\Z)", text, re.M | re.S)
    questions = [re.sub(r"\s+", " ", l.split("·")[0].lstrip("0123456789. ")).strip()[:90]
                 for l in (q.group(1).splitlines() if q else []) if re.match(r"^\d+\.", l)][:3]
    return {"stages": stages[:6], "questions": questions}


def messages(office):
    """The latest messages the user sent from the office, newest first, with their delivery status."""
    out = []
    for sub, status in (("inbox", "pending"), ("delivered", "delivered")):
        d = os.path.join(office, sub)
        for f in os.listdir(d) if os.path.isdir(d) else []:
            try:
                m = json.load(open(os.path.join(d, f), encoding="utf-8"))
            except (OSError, ValueError):
                continue
            m["status"] = status
            out.append(m)
    out.sort(key=lambda m: m.get("ts", 0), reverse=True)
    return out[:10]


def read_events(root):
    log = os.path.join(root, ".claude", "office", "events.jsonl")
    rows = deque(maxlen=TAIL_LINES)
    try:
        with open(log, encoding="utf-8") as f:
            for line in f:
                rows.append(line)
    except OSError:
        return []
    out = []
    for line in rows:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def action_text(e):
    tool, det = e.get("tool", ""), e.get("detail", "")
    verbs = {"Read": "Reading", "Edit": "Editing", "MultiEdit": "Editing", "Write": "Writing", "NotebookEdit": "Editing",
             "Bash": "Running", "Grep": "Searching", "Glob": "Finding", "WebSearch": "Web search:", "WebFetch": "Reading",
             "Agent": "Briefing", "Task": "Briefing", "Skill": "Loading skill", "TodoWrite": "Updating todos"}
    if tool == "SendMessage":
        return f"Messaging {e.get('to', '')}".strip()
    if tool == "Bash" and det.startswith("guest.py "):
        return f"Consulting the {det[9:]}"
    v = verbs.get(tool, tool)
    return (v + " " + det).strip() if det else v


def shared_dir(root):
    return os.path.join(root, ".claude", "sessions")


def pending_mail(root):
    """Messages waiting for sessions that weren't running: per lane, the entries not yet marked read."""
    try:
        text = open(os.path.join(shared_dir(root), "pending-messages.md"), encoding="utf-8").read()
    except OSError:
        return {}
    out, lane, entry = {}, None, None
    for line in text.splitlines():
        h2 = re.match(r"^##\s+(\S+)", line)
        h3 = re.match(r"^###\s+(.*)$", line)
        if h2 and not line.startswith("###"):
            lane, entry = h2.group(1).strip("`").lower()[:40], None
        elif h3 and lane:
            head = h3.group(1).strip()
            entry = {"head": re.sub(r"\s*·\s*read\b.*$", "", head)[:80], "read": bool(re.search(r"·\s*read\b", head)), "text": ""}
            out.setdefault(lane, []).append(entry)
        elif entry is not None and len(entry["text"]) < 400:
            entry["text"] = (entry["text"] + " " + line.strip()).strip()[:400]
    return {k: [e for e in v if not e["read"]][:6] for k, v in out.items() if any(not e["read"] for e in v)}


def neon(root):
    """Neon hand-offs of the research advisor: a prompt waiting for the owner to run it, or a result waiting to be checked."""
    d = os.path.join(root, "docs", "research", "neon")
    try:
        files = os.listdir(d)
    except OSError:
        return []
    items = {}
    for f in files:
        m = re.match(r"^(.+)-(prompt|result|check)\.md$", f)
        if m:
            items.setdefault(m.group(1), set()).add(m.group(2))
    out = []
    for slug, kinds in sorted(items.items(), reverse=True):
        stage = "checked" if "check" in kinds else "result" if "result" in kinds else "prompt"
        out.append({"slug": slug[:60], "stage": stage})
    return out[:6]


def guest_roles(root):
    """Who fills the advisor's researcher and co-advisor roles (.claude/guests.json): a CLI, a session, or by hand."""
    try:
        cfg = json.load(open(os.path.join(root, ".claude", "guests.json"), encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    out = {}
    for role in ("researcher", "co-advisor"):
        c = cfg.get(role) if isinstance(cfg, dict) else None
        if isinstance(c, dict) and c.get("cli"):
            who = {"kind": "cli", "cli": str(c["cli"])[:20], "model": str(c.get("model", ""))[:40]}
        elif isinstance(c, dict) and c.get("session"):
            who = {"kind": "session", "name": str(c["session"])[:40]}
        else:
            who = {"kind": "manual"}
        out[role] = dict(who, state="idle", last=None)
    return out


def new_session(sid, ts):
    return {"sid": sid, "name": "", "rname": "", "lane": "", "dir": "", "branch": "", "start": ts, "last": ts, "ended": None,
            "state": "idle", "since": None, "action": "", "recent": [], "note": "", "runs": []}


SESSIONS_DIR = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "sessions")
_live = {}                       # file -> (mtime, session id, name)


def live_names():
    """Running Claude Code sessions' own names (set with -n or /rename), keyed like the events' sid (first 12 chars),
    from Claude Code's session files (<config dir>/sessions/<pid>.json: sessionId, name). Read-only; {} if unreadable."""
    out, seen = {}, set()
    try:
        files = [f for f in os.listdir(SESSIONS_DIR) if f.endswith(".json")][:500]
    except OSError:
        return out
    for f in files:
        path = os.path.join(SESSIONS_DIR, f)
        seen.add(path)
        try:
            mt = os.path.getmtime(path)
            if path not in _live or _live[path][0] != mt:
                d = json.load(open(path, encoding="utf-8"))
                _live[path] = (mt, str(d.get("sessionId", ""))[:12], str(d.get("name") or "").strip()[:60])
        except (OSError, ValueError, AttributeError):
            continue
        _, sid, name = _live[path]
        if sid and name:
            out[sid] = name
    for gone in set(_live) - seen:
        _live.pop(gone, None)
    return out


LANE_ROW = re.compile(r"^\|\s*`([a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)?)`\s*\|")


def lane_addresses(root):
    """Lane address -> lane, from the "Sessions and lanes" table in the project's CLAUDE.md (api-auth -> api/auth).
    An address that two lanes share maps to None: ambiguous, so never guessed."""
    out = {}
    try:
        text = open(os.path.join(root, "CLAUDE.md"), encoding="utf-8").read()
    except OSError:
        return out
    m = re.search(r"^##[^\n]*Sessions and lanes[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    for line in (m.group(1) if m else "").splitlines():
        r = LANE_ROW.match(line)
        if r and r.group(1) != "lead":
            addr = r.group(1).replace("/", "-")
            out[addr] = None if addr in out and out[addr] != r.group(1) else r.group(1)
    return out


def build_state(root):
    now = time.time()
    events = read_events(root)
    agents = roster(root)
    main_dir = os.path.basename(os.path.abspath(root))
    sessions = {}                  # session id -> session
    runs = {}                      # agent_id -> run
    pending = {}                   # (session, agent type) -> deque of task descriptions from Agent calls
    mail = []
    guests = guest_roles(root)
    lanes = lane_addresses(root)
    caller = {}                    # role -> session id that last consulted it
    for e in events:
        ev, aid, sid = e.get("ev"), e.get("aid"), e.get("sid", "")
        ts = e.get("ts", now)
        if ev in ("GuestStart", "GuestEnd") and e.get("role") in guests:
            g = guests[e["role"]]
            if ev == "GuestStart":
                g["state"], g["last"] = "working", {"ts": ts, "about": e.get("about", ""), "in": e.get("in", ""), "out": "", "ok": None}
            else:
                g["state"] = "idle"
                g["last"] = dict(g["last"] or {"about": "", "in": ""}, ts=ts, out=e.get("out", ""), ok=e.get("ok"), error=e.get("error", ""))
                if e.get("ok") and caller.get(e["role"]):
                    mail.append({"id": f"{e['role']}-{ts}", "ts": ts, "sid": "", "from_spot": e["role"], "to_sid": caller[e["role"]], "aid": "", "to": "", "about": "reply"})
            continue
        if not sid:
            continue
        if ev == "PreToolUse" and not aid and e.get("guest") in guests:
            caller[e["guest"]] = sid
            mail.append({"id": f"{sid}-{ts}-g", "ts": ts, "sid": sid, "to_spot": e["guest"], "aid": "", "to": e["guest"], "about": ""})
        s = sessions.get(sid)
        if s is None:                  # a resume or restart (SessionStart again under the same id) keeps who it is
            s = sessions[sid] = new_session(sid, ts)
        s["last"] = max(s["last"], ts)
        for k in ("dir", "branch", "lane"):
            if e.get(k):
                s[k] = e[k]
        if e.get("sname"):             # its own name, as the hook last saw it (a /rename shows up here)
            s["rname"] = e["sname"]
            if not s["lane"] and lanes.get(s["rname"]):   # named after a lane (api-auth): that lane, kept after a rename
                s["lane"] = lanes[s["rname"]]
        if ev == "PreToolUse" and not aid and e.get("tool") in ("Agent", "Task"):
            pending.setdefault((sid, e.get("spawn", "general-purpose")), deque()).append(e.get("task", ""))
        if ev == "PreToolUse" and e.get("tool") == "SendMessage" and e.get("to"):
            mail.append({"id": f"{sid}-{ts}", "ts": ts, "sid": sid, "aid": aid or "", "to": e["to"], "about": e.get("detail", "")})
        if aid:
            r = runs.get(aid)
            if ev == "SubagentStart" or r is None:
                typ = e.get("type", "agent")
                q = pending.get((sid, typ))
                r = runs[aid] = {"id": aid, "sid": sid, "type": typ, "start": ts, "end": None, "state": "working",
                                 "task": q.popleft() if q else "", "recent": [], "result": None, "action": "Starting", "last": ts}
            r["last"] = ts
            if ev == "PreToolUse":
                a = action_text(e)
                r["action"] = a
                r["recent"] = (r["recent"] + [a])[-5:]
                r["state"] = "working"
            elif ev == "Notification":
                r["state"], r["action"] = "waiting", e.get("note", "Needs you")
            elif ev == "OfficeDecision":
                r["state"], r["action"] = "working", "Allowed by you" if e.get("behavior") == "allow" else "Denied by you"
            elif ev == "SubagentStop":
                r["end"] = ts
                res = e.get("result") or {}
                r["result"] = res or None
                st = res.get("status", "done")
                r["state"] = "blocked" if st == "blocked" else ("partial" if st == "partial" else "done")
                r["action"] = {"blocked": "Blocked", "partial": "Partly done"}.get(st, "Done")
        elif ev in ("SessionStart", "UserPromptSubmit", "PreToolUse"):
            s["state"] = "working"
            s["since"] = s["since"] or ts
            s["ended"] = None
            if ev == "PreToolUse":
                a = action_text(e)
                s["action"] = a
                s["recent"] = (s["recent"] + [a])[-5:]
            elif ev == "UserPromptSubmit":
                s["action"], s["since"] = "Thinking", ts
        elif ev == "Notification":
            s["state"], s["note"], s["action"] = "waiting", e.get("note", "Needs you"), "Waiting for you"
        elif ev == "Stop":
            s["state"], s["action"], s["since"] = "idle", "Done for now", None
        elif ev == "SessionEnd":
            s["state"], s["action"], s["since"], s["ended"] = "idle", "", None, ts
    office = os.path.join(root, ".claude", "office")
    asks = []
    pdir = os.path.join(office, "pending")
    for f in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
        try:
            asks.append(json.load(open(os.path.join(pdir, f), encoding="utf-8")))
        except (OSError, ValueError):
            pass
    for p in asks:                      # an open permission request means "waiting for you"
        det = p.get("detail", "")
        what = f"Asks to send to the {det[9:]}" if det.startswith("guest.py ") else f"Asks to use {p.get('tool', '')} {det}".strip()
        if p.get("aid") and p["aid"] in runs and runs[p["aid"]]["end"] is None:
            r = runs[p["aid"]]
            r["state"], r["action"], r["rid"] = "waiting", what, p["rid"]
        elif not p.get("aid") and p.get("sid") in sessions:
            s = sessions[p["sid"]]
            s["state"], s["action"], s["rid"], s["last"] = "waiting", what, p["rid"], now
    history = []
    for r in runs.values():
        live = r["end"] is None and now - r["last"] <= STALE_S or r["end"] is not None and now - r["end"] < DONE_SHOW_S
        if live and r["sid"] in sessions:
            sessions[r["sid"]]["runs"].append(r)
        if r["end"] is not None:
            history.append(r)
    history.sort(key=lambda r: r["end"], reverse=True)
    last_by_type = {}
    for r in history:
        last_by_type.setdefault(r["type"], r)
    live = live_names()
    shown = []
    for s in sorted(sessions.values(), key=lambda s: s["start"]):
        if s["ended"] and not s["runs"] or not s["ended"] and now - s["last"] > SESSION_GONE_S and not s["runs"]:
            continue
        if s["state"] == "working" and now - s["last"] > PLANNER_IDLE_S and not s.get("rid"):
            s["state"], s["action"] = "idle", ""
        s["rname"] = live.get(s["sid"]) or s["rname"]          # its real name: the running session's, else the last one recorded
        if not s["lane"] and lanes.get(s["rname"]):           # named after a lane (api-auth): that lane, if unambiguous
            s["lane"] = lanes[s["rname"]]
        s["parent"] = s["lane"].split("/")[0] if "/" in s["lane"] else ""
        shown.append(s)
    # names: the real name, then the lane's address, then the folder, then the short id. Only two live sessions
    # with the same real name get " 2"; a fallback that is taken moves on to the next one, so nobody shares a name.
    used = {s["rname"] for s in shown if s["rname"]}
    seen_real = Counter()
    for s in shown:
        if s["rname"]:
            seen_real[s["rname"]] += 1
            k = seen_real[s["rname"]]
            name = s["rname"] if k == 1 else f"{s['rname']} {k}"
        else:
            name = next((c for c in (s["lane"].replace("/", "-"), s["dir"] or main_dir) if c and c not in used), s["sid"][:8])
        used.add(name)
        unnamed_main = not s["rname"] and not s["lane"] and s["dir"] in ("", main_dir) and "lead" not in used
        s["name"], s["kind"] = name, "senior" if s["lane"] else "lead" if s["rname"] == "lead" or unnamed_main else "session"
        s["runs"].sort(key=lambda r: r["start"])
    kids = {}                                   # sub-lanes go right after their parent, so their offices adjoin
    for s in shown:
        if s["parent"] and any(p["lane"] == s["parent"] for p in shown):
            kids.setdefault(s["parent"], []).append(s)
    nested = {s["sid"] for ks in kids.values() for s in ks}
    shown = [x for s in shown if s["sid"] not in nested for x in [s, *kids.get(s["lane"] or "\0", [])]]
    names = {s["sid"]: s["name"] for s in shown}
    recent_mail = []
    for m in mail[-40:]:
        if now - m["ts"] > MAIL_SHOW_S:
            continue
        if m.get("to_spot") or m.get("from_spot"):          # to or from the researcher / co-advisor
            m["from"] = m.get("from_spot") or names.get(m["sid"], "")
            m["to"] = m.get("to_spot") or names.get(m.get("to_sid"), "")
            if m["from"] and m["to"]:
                recent_mail.append(m)
            continue
        m["from"] = names.get(m["sid"], "")
        target = next((s for s in shown if m["to"] in (s["name"], s["rname"], s["lane"], s["lane"].replace("/", "-")) and m["to"]), None)
        if m["aid"] or not target or target["sid"] == m["sid"]:
            continue                       # a subagent message, or one to a session not on screen
        m["to_sid"] = target["sid"]
        recent_mail.append(m)
    known = {a["name"] for a in agents}
    for s in shown:
        for r in s["runs"]:
            if r["type"] not in known:            # an agent type outside the roster still goes on the hire board
                agents.append({"name": r["type"], "model": "", "description": ""})
                known.add(r["type"])
    return {
        "project": main_dir,
        "now": now,
        "sessions": shown,
        "agents": agents,
        "last": last_by_type,
        "tickets": tickets(root),
        "research": research(root),
        "neon": neon(root),
        "guests": guests,
        "mail": recent_mail[-10:],
        "pending_mail": pending_mail(root),
        "recording": os.path.isdir(office),
        "messages": messages(office),
        "events": len(events),
    }


class Handler(BaseHTTPRequestHandler):
    registry = REGISTRY
    token = ""
    port = 0

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _office(self, oid):
        return next((o for o in offices(self.registry) if o["id"] == oid), None)

    def do_GET(self):
        u = urlsplit(self.path)
        path = u.path
        if path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                page = f.read().replace(b"__OFFICE_TOKEN__", self.token.encode())
            return self._send(200, page, "text/html; charset=utf-8")
        if path == "/state":
            o = self._office((parse_qs(u.query).get("p") or [""])[0])
            if not o:
                return self._send(404, b'{"ok":false,"error":"no such office"}', "application/json")
            office = os.path.join(o["root"], ".claude", "office")
            with open(os.path.join(office, "viewer"), "w") as f:   # heartbeat: tells this project's hooks the page is open on it
                f.write(str(time.time()))
            st = build_state(o["root"])
            st["id"], st["project"] = o["id"], o["name"]
            return self._send(200, json.dumps(st).encode(), "application/json")
        if path == "/campus":                     # the buildings outside: one per project, no heartbeat
            out = []
            for o in offices(self.registry):
                st = build_state(o["root"])
                waiting = sum(s["state"] == "waiting" for s in st["sessions"]) + \
                    sum(r["state"] == "waiting" for s in st["sessions"] for r in s["runs"])
                out.append({"id": o["id"], "name": o["name"], "sessions": len(st["sessions"]),
                            "rooms": sum(s["kind"] != "lead" for s in st["sessions"]), "waiting": waiting})
            return self._send(200, json.dumps({"offices": out}).encode(), "application/json")
        if path == "/health":
            return self._send(200, json.dumps({"ok": True, "app": "solo-team office", "offices": len(offices(self.registry))}).encode(), "application/json")
        self._send(404, b"{}", "application/json")

    def _allowed(self):
        """Same-origin, local, with this run's token: nothing else may post."""
        hosts = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        if self.headers.get("Host", "") not in hosts:
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin not in {f"http://{h}" for h in hosts}:
            return False
        return secrets.compare_digest(self.headers.get("X-Office-Token", ""), self.token)

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self._allowed():
            return self._send(403, b'{"ok":false}', "application/json")
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(min(n, 8192)) or b"{}")
        except ValueError:
            return self._send(400, b'{"ok":false}', "application/json")
        o = self._office(str(body.get("p", "")))
        if not o:
            return self._send(409, b'{"ok":false,"error":"not recording"}', "application/json")
        office = os.path.join(o["root"], ".claude", "office")
        if path == "/say":
            to, text = str(body.get("to", "")), str(body.get("text", "")).strip()
            if not ID_RE.match(to) or not to.startswith("s:") or not text:    # only sessions take messages
                return self._send(400, b'{"ok":false}', "application/json")
            msg = {"id": secrets.token_hex(6), "ts": round(time.time(), 3), "to": to, "kind": "say",
                   "text": text[:MAX_TEXT], "label": str(body.get("label", ""))[:64]}
            inbox = os.path.join(office, "inbox")
            os.makedirs(inbox, exist_ok=True)
            tmp = os.path.join(inbox, f".{msg['id']}.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(msg, f)
            os.replace(tmp, os.path.join(inbox, f"{int(msg['ts'] * 1000)}-{msg['id']}.json"))
            prune(os.path.join(office, "delivered"), KEEP_DELIVERED)
            return self._send(200, json.dumps({"ok": True, "id": msg["id"]}).encode(), "application/json")
        if path == "/decide":
            rid, behavior = str(body.get("rid", "")), body.get("behavior")
            if not ID_RE.match(rid) or behavior not in ("allow", "deny"):
                return self._send(400, b'{"ok":false}', "application/json")
            if not os.path.exists(os.path.join(office, "pending", rid + ".json")):
                return self._send(410, b'{"ok":false,"error":"no longer waiting"}', "application/json")
            d = os.path.join(office, "decisions")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, rid + ".json"), "w", encoding="utf-8") as f:
                json.dump({"behavior": behavior, "ts": time.time()}, f)
            return self._send(200, b'{"ok":true}', "application/json")
        self._send(404, b"{}", "application/json")


def prune(d, keep):
    try:
        files = sorted(os.listdir(d))
    except OSError:
        return
    for f in files[:-keep] if len(files) > keep else []:
        try:
            os.remove(os.path.join(d, f))
        except OSError:
            pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--register", metavar="DIR", help="add a project to the map, print its id and exit")
    p.add_argument("--project", metavar="DIR", help="add a project to the map, then serve")
    p.add_argument("--registry", default=REGISTRY)
    p.add_argument("--port", type=int, default=4777)
    p.add_argument("--port-file")
    a = p.parse_args()
    Handler.registry = a.registry
    if a.register:
        print(register(a.registry, a.register))
        return
    if a.project:
        register(a.registry, a.project)
    srv = None
    for port in range(a.port, a.port + 20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit(f"no free port in {a.port}-{a.port + 19}")
    Handler.port, Handler.token = port, secrets.token_urlsafe(24)
    if a.port_file:
        with open(a.port_file, "w") as f:
            f.write(str(port))
    print(f"solo-team office: http://127.0.0.1:{port}/  ({len(offices(a.registry))} on the map)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
