#!/usr/bin/env python3
"""solo-team office: a local view of a project's agents, and a way to talk to them.

Serves index.html and /state (JSON) on 127.0.0.1. State is rebuilt from
.claude/office/events.jsonl (written by the plugin's hooks), the roster in
.claude/agents/*.md, docs/TICKETS.md and docs/RESEARCH_MAP.md. Standard library only.

POST /say and /decide take the user's input from the page and leave it in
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
PLANNER_IDLE_S = 90       # planner counts as idle after this long without events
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
    """Ticket titles per section of docs/TICKETS.md: Now, Next, Blocked, Done (first 6 each)."""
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
            item = (t.group(1) if t else line.lstrip()[2:]).strip()
            out[cur].append(re.sub(r"\s+", " ", item)[:90])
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
    v = verbs.get(tool, tool)
    return (v + " " + det).strip() if det else v


def build_state(root):
    now = time.time()
    events = read_events(root)
    agents = roster(root)
    runs = {}                      # agent_id -> run
    pending = {}                   # agent type -> deque of task descriptions from Agent calls
    planner = {"state": "idle", "since": None, "action": "", "recent": [], "note": ""}
    last_main = 0
    for e in events:
        ev, aid = e.get("ev"), e.get("aid")
        ts = e.get("ts", now)
        if ev == "PreToolUse" and not aid and e.get("tool") in ("Agent", "Task"):
            pending.setdefault(e.get("spawn", "general-purpose"), deque()).append(e.get("task", ""))
        if aid:
            r = runs.get(aid)
            if ev == "SubagentStart" or r is None:
                typ = e.get("type", "agent")
                q = pending.get(typ)
                r = runs[aid] = {"id": aid, "type": typ, "start": ts, "end": None, "state": "working",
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
            elif ev == "OfficeStop":
                r["action"] = "Stopping (sent home)"
            elif ev == "SubagentStop":
                r["end"] = ts
                res = e.get("result") or {}
                r["result"] = res or None
                st = res.get("status", "done")
                r["state"] = "blocked" if st == "blocked" else ("partial" if st == "partial" else "done")
                r["action"] = {"blocked": "Blocked", "partial": "Partly done"}.get(st, "Done")
        else:
            if ev in ("SessionStart", "UserPromptSubmit", "PreToolUse"):
                last_main = ts
                planner["state"] = "working"
                planner["since"] = planner["since"] or ts
                if ev == "PreToolUse":
                    a = action_text(e)
                    planner["action"] = a
                    planner["recent"] = (planner["recent"] + [a])[-5:]
                elif ev == "UserPromptSubmit":
                    planner["action"], planner["since"] = "Thinking", ts
            elif ev == "Notification":
                planner["state"], planner["note"] = "waiting", e.get("note", "Needs you")
                planner["action"] = "Waiting for you"
                last_main = ts
            elif ev in ("Stop", "SessionEnd"):
                planner["state"], planner["action"], planner["since"] = "idle", "Done for now", None
                last_main = ts
    if planner["state"] == "working" and now - last_main > PLANNER_IDLE_S:
        planner["state"], planner["action"] = "idle", ""
    live, history = [], []
    for r in runs.values():
        if r["end"] is None and now - r["last"] > STALE_S:
            continue
        if r["end"] is None or now - r["end"] < DONE_SHOW_S:
            live.append(r)
        if r["end"] is not None:
            history.append(r)
    history.sort(key=lambda r: r["end"], reverse=True)
    last_by_type = {}
    for r in history:
        last_by_type.setdefault(r["type"], r)
    office = os.path.join(root, ".claude", "office")
    pending = []
    pdir = os.path.join(office, "pending")
    for f in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
        try:
            pending.append(json.load(open(os.path.join(pdir, f), encoding="utf-8")))
        except (OSError, ValueError):
            pass
    for p in pending:                      # an open permission request means "waiting for you"
        if p.get("aid") and p["aid"] in runs and runs[p["aid"]]["end"] is None:
            r = runs[p["aid"]]
            r["state"], r["action"], r["rid"] = "waiting", f"Asks to use {p.get('tool', '')} {p.get('detail', '')}".strip(), p["rid"]
        elif not p.get("aid"):
            planner["state"], planner["action"], planner["rid"] = "waiting", f"Asks to use {p.get('tool', '')} {p.get('detail', '')}".strip(), p["rid"]
    known = {a["name"] for a in agents}
    for r in live:
        if r["type"] not in known:            # an agent type outside the roster still gets a desk
            agents.append({"name": r["type"], "model": "", "description": ""})
            known.add(r["type"])
    return {
        "project": os.path.basename(os.path.abspath(root)),
        "now": now,
        "planner": planner,
        "agents": agents,
        "live": sorted(live, key=lambda r: r["start"]),
        "last": last_by_type,
        "tickets": tickets(root),
        "research": research(root),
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
            to, kind, text = str(body.get("to", "")), str(body.get("kind", "say")), str(body.get("text", "")).strip()
            if not ID_RE.match(to) or kind not in ("say", "stop") or (kind == "say" and not text):
                return self._send(400, b'{"ok":false}', "application/json")
            msg = {"id": secrets.token_hex(6), "ts": round(time.time(), 3), "to": to, "kind": kind,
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
