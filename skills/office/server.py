#!/usr/bin/env python3
"""solo-team office: a local view of a project's sessions and agents, and a way to talk to them.

Serves index.html and /state (JSON) on 127.0.0.1. State is rebuilt from
.claude/office/events.jsonl (written by the plugin's hooks, for every session of the project,
worktrees included), the roster in .claude/agents/*.md, docs/TICKETS.md, docs/RESEARCH_MAP.md,
docs/research/neon/ and .claude/sessions/pending-messages.md. Standard library only.

POST /say (a message to a session) and /decide (Allow/Deny) take the user's input from the page and leave it in
.claude/office/inbox/ and .claude/office/decisions/ for the hooks to deliver. They need the
per-run token embedded in the page and a same-origin request, so no other website can use them.
The server writes only inside .claude/office/.

Usage: server.py --project DIR [--port 4777] [--port-file FILE]
Takes the first free port from --port (up to 20 tries) and writes it to --port-file.
"""
import argparse
import json
import os
import re
import secrets
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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


def tickets(root):
    """Ticket titles per section of docs/TICKETS.md: Now, Next, Blocked, Done (first 6 each), with their lane in brackets."""
    try:
        text = open(os.path.join(root, "docs", "TICKETS.md"), encoding="utf-8").read()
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
            lane = re.search(r"lane:\s*`?([a-z0-9][a-z0-9-]*)", line)
            out[cur].append(item + (f" ({lane.group(1)})" if lane else ""))
    return out


def research(root):
    """Stages and top open questions of docs/RESEARCH_MAP.md, if the project has one."""
    try:
        text = open(os.path.join(root, "docs", "RESEARCH_MAP.md"), encoding="utf-8").read()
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
    return {"sid": sid, "name": "", "lane": "", "dir": "", "branch": "", "start": ts, "last": ts, "ended": None,
            "state": "idle", "since": None, "action": "", "recent": [], "note": "", "runs": []}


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
        if s is None or (ev == "SessionStart" and s["ended"]):
            s = sessions[sid] = new_session(sid, ts)
        s["last"] = max(s["last"], ts)
        for k in ("dir", "branch", "lane"):
            if e.get(k):
                s[k] = e[k]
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
    shown, used = [], set()
    for s in sorted(sessions.values(), key=lambda s: s["start"]):
        if s["ended"] and not s["runs"] or not s["ended"] and now - s["last"] > SESSION_GONE_S and not s["runs"]:
            continue
        if s["state"] == "working" and now - s["last"] > PLANNER_IDLE_S and not s.get("rid"):
            s["state"], s["action"] = "idle", ""
        base = s["lane"] or ("lead" if s["dir"] in ("", main_dir) else s["dir"])
        name, n = base, 2
        while name in used:
            name, n = f"{base} {n}", n + 1
        used.add(name)
        s["name"], s["kind"] = name, "senior" if s["lane"] else "lead" if base == "lead" else "session"
        s["runs"].sort(key=lambda r: r["start"])
        shown.append(s)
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
        target = next((s for s in shown if s["name"] == m["to"] or s["lane"] == m["to"]), None)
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
    root = "."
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

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                page = f.read().replace(b"__OFFICE_TOKEN__", self.token.encode())
            return self._send(200, page, "text/html; charset=utf-8")
        if path == "/state":
            office = os.path.join(self.root, ".claude", "office")
            if os.path.isdir(office):             # heartbeat: tells the hooks the page is open
                with open(os.path.join(office, "viewer"), "w") as f:
                    f.write(str(time.time()))
            return self._send(200, json.dumps(build_state(self.root)).encode(), "application/json")
        if path == "/health":
            return self._send(200, json.dumps({"ok": True, "project": os.path.abspath(self.root)}).encode(), "application/json")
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
        office = os.path.join(self.root, ".claude", "office")
        if not os.path.isdir(office):
            return self._send(409, b'{"ok":false,"error":"not recording"}', "application/json")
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
    p.add_argument("--project", default=".")
    p.add_argument("--port", type=int, default=4777)
    p.add_argument("--port-file")
    a = p.parse_args()
    Handler.root = os.path.abspath(a.project)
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
    print(f"solo-team office: http://127.0.0.1:{port}/  ({Handler.root})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
