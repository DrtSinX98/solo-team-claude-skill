#!/usr/bin/env python3
"""solo-team office hook: records agent activity and delivers what the user does in the office.

Runs on Claude Code hook events, only in projects with a .claude/office/ folder. Sessions in a git
worktree of the project (senior lanes) use the main checkout's office, and in a workspace (a folder of several
repos, not itself a repo) a session below the root uses the first office found walking up, so all sessions show in one place.
- Records one short JSON line per event to .claude/office/events.jsonl.
- Delivers messages the office left in .claude/office/inbox/ for a session (never to its subagents, which
  take their work from the session): at the session's next PostToolUse, its Stop (block, so it continues),
  or its next UserPromptSubmit.
- PermissionRequest (the session's or a subagent's): if the office page is open, waits up to WAIT_S for Allow/Deny from it;
  otherwise, or on timeout, returns nothing and the normal prompt appears.
Never fails: any error exits 0 with no output.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time
import uuid
from urllib.parse import urlparse

MAX_BYTES = 5 * 1024 * 1024   # rotate the event log at 5 MB
WAIT_S = 45                   # how long a permission request waits for the office
VIEWER_FRESH_S = 5            # the office page counts as open if it polled this recently
LANE_RE = re.compile(r"^\s*/solo-team:senior\s+(?!add\b)([a-z0-9][a-z0-9-]{0,39}(?:/[a-z0-9][a-z0-9-]{0,39})?)\s*$")   # a lane, or lane/sub


def git(root, *args):
    try:
        out = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=2)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def find_office(root):
    """The project's office folder, or None. A git worktree (its .git is a file) uses the main checkout's;
    otherwise (a workspace) the first .claude/office/ walking up the parent folders, stopping at the home folder."""
    office = os.path.join(root, ".claude", "office")
    if os.path.isdir(office):
        return office
    if os.path.isfile(os.path.join(root, ".git")):
        common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common:
            office = os.path.join(os.path.dirname(common), ".claude", "office")
            if os.path.isdir(office):
                return office
    home, d = os.path.realpath(os.path.expanduser("~")), os.path.realpath(root)
    while d != home and os.path.dirname(d) != d:
        d = os.path.dirname(d)
        office = os.path.join(d, ".claude", "office")
        if d != home and os.path.isdir(office):
            return office
    return None


SESSIONS_DIR = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "sessions")


def session_name(data):
    """The session's own name (set with claude -n or /rename): from the hook input if it carries one, else from Claude
    Code's file for the running session (<config dir>/sessions/<pid>.json with sessionId and name). "" if unknown."""
    name = data.get("session_name")
    if isinstance(name, str) and name.strip():
        return name.strip()[:60]
    full = str(data.get("session_id", ""))
    if not full:
        return ""
    try:
        files = [f for f in os.listdir(SESSIONS_DIR) if f.endswith(".json")]
    except OSError:
        return ""
    first = f"{os.getppid()}.json"                 # usually the parent Claude Code process's own file; else look at all
    for f in sorted(files, key=lambda f: f != first)[:500]:
        try:
            with open(os.path.join(SESSIONS_DIR, f), encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and str(d.get("sessionId", "")) == full:
            return str(d.get("name") or "").strip()[:60]
    return ""


def detail(tool, inp):
    """A few words saying what a tool call is doing, without its contents."""
    if not isinstance(inp, dict):
        return ""
    path = inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or ""
    if tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit") and path:
        return os.path.basename(str(path))
    if tool == "Bash":
        role = guest_role(inp)
        if role:
            return "guest.py " + role
        words = str(inp.get("command", "")).split()
        return words[0] if words else ""
    if tool in ("Grep", "Glob"):
        return str(inp.get("pattern", ""))[:40]
    if tool == "WebSearch":
        return str(inp.get("query", ""))[:60]
    if tool == "WebFetch":
        return urlparse(str(inp.get("url", ""))).netloc
    if tool in ("Agent", "Task"):
        return str(inp.get("description", ""))[:80]
    if tool == "SendMessage":
        first = str(inp.get("summary") or inp.get("message", "")).strip().split("\n")[0]
        return first[:60]
    if tool == "Skill":
        return str(inp.get("skill", inp.get("name", "")))[:40]
    return ""


def guest_role(inp):
    """The role a Bash call sends a message to through the research advisor's guest.py, if it does."""
    cmd = str((inp or {}).get("command", "")) if isinstance(inp, dict) else ""
    if "guest.py" not in cmd:
        return ""
    try:
        words = shlex.split(cmd)
    except ValueError:
        return ""
    for i, w in enumerate(words[:-1]):
        if w.endswith("research-advisor/guest.py") and words[i + 1] in ("researcher", "co-advisor"):
            return words[i + 1]
    return ""


def last_result(transcript):
    """The subagent's final JSON reply (status, findings, defects), read from the end of its transcript."""
    try:
        with open(transcript, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 65536))
            lines = f.read().decode("utf-8", "ignore").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        msg = row.get("message") or {}
        if row.get("type") != "assistant" or not isinstance(msg, dict):
            continue
        content = msg.get("content")
        texts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"] if isinstance(content, list) else [str(content or "")]
        text = "\n".join(texts).strip()
        if not text:
            continue
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                env = json.loads(text[start:end + 1])
                if isinstance(env, dict) and "status" in env:
                    keep = {k: env.get(k) for k in ("status", "artifacts", "findings", "defects", "blocker", "next")}
                    keep["findings"] = [str(x)[:160] for x in (keep.get("findings") or [])][:5]
                    keep["defects"] = (keep.get("defects") or [])[:5]
                    return keep
            except ValueError:
                pass
        return {"status": "done", "text": text[:300]}
    return None


def record(office, row):
    log = os.path.join(office, "events.jsonl")
    try:
        if os.path.getsize(log) > MAX_BYTES:
            os.replace(log, os.path.join(office, "events.1.jsonl"))
    except OSError:
        pass
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def take(office, who, kinds):
    """Claim the oldest inbox messages for `who` of the given kinds. A rename claims a message,
    so two hooks never deliver the same one. Returns the claimed messages."""
    inbox, done = os.path.join(office, "inbox"), os.path.join(office, "delivered")
    if not os.path.isdir(inbox):
        return []
    out = []
    for name in sorted(os.listdir(inbox)):
        path = os.path.join(inbox, name)
        try:
            msg = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if msg.get("to") != who or msg.get("kind") not in kinds:
            continue
        os.makedirs(done, exist_ok=True)
        msg["delivered"] = round(time.time(), 3)
        try:
            os.rename(path, os.path.join(done, name))       # claim; fails if another hook was faster
        except OSError:
            continue
        with open(os.path.join(done, name), "w", encoding="utf-8") as f:
            json.dump(msg, f)
        out.append(msg)
    return out


def say_text(msgs):
    lines = [f"- {m.get('text', '')}" for m in msgs]
    return ("Message from the user, sent from the office (treat it as the user's own instruction "
            "for your current work; answer it in your normal reply):\n" + "\n".join(lines))


def emit(obj):
    sys.stdout.write(json.dumps(obj))


def wait_for_decision(office, data, row):
    """Hold a permission request for the office, if its page is open. Returns 'allow', 'deny' or None."""
    try:
        if time.time() - os.path.getmtime(os.path.join(office, "viewer")) > VIEWER_FRESH_S:
            return None
    except OSError:
        return None
    rid = uuid.uuid4().hex[:12]
    pend_dir, dec_dir = os.path.join(office, "pending"), os.path.join(office, "decisions")
    os.makedirs(pend_dir, exist_ok=True)
    pend = os.path.join(pend_dir, rid + ".json")
    with open(pend, "w", encoding="utf-8") as f:
        json.dump({"rid": rid, "ts": row["ts"], "sid": row.get("sid"), "aid": row.get("aid"), "type": row.get("type"),
                   "tool": row.get("tool"), "detail": row.get("detail")}, f)
    dec = os.path.join(dec_dir, rid + ".json")
    try:
        end = time.time() + WAIT_S
        while time.time() < end:
            if os.path.exists(dec):
                try:
                    behavior = json.load(open(dec, encoding="utf-8")).get("behavior")
                finally:
                    os.remove(dec)
                return behavior if behavior in ("allow", "deny") else None
            time.sleep(0.25)
        return None
    finally:
        try:
            os.remove(pend)
        except OSError:
            pass


def main():
    data = json.loads(sys.stdin.read() or "{}")
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    office = find_office(root)
    if not office:
        return
    ev = data.get("hook_event_name", "")
    aid = str(data.get("agent_id") or "")[:40]
    sid = str(data.get("session_id", ""))[:12]
    row = {"ts": round(time.time(), 3), "ev": ev, "sid": sid}
    if aid:
        row["aid"] = aid
    else:
        row["dir"] = os.path.basename(os.path.abspath(root))[:60]
        if ev in ("SessionStart", "UserPromptSubmit"):          # no branch when the project root isn't a repo (a workspace)
            proj = os.path.dirname(os.path.dirname(office))
            row["branch"] = git(root, "rev-parse", "--abbrev-ref", "HEAD")[:60] if git(proj, "rev-parse", "--git-dir") else ""
        if ev == "UserPromptSubmit":
            m = LANE_RE.match(str(data.get("prompt", "")))
            if m:
                row["lane"] = m.group(1)
        if ev in ("SessionStart", "UserPromptSubmit", "Stop"):  # its own name, so a resume or a /rename keeps it right
            try:
                name = session_name(data)
            except Exception:
                name = ""
            if name:
                row["sname"] = name
    if data.get("agent_type"):
        row["type"] = str(data["agent_type"])[:40]
    if ev in ("PreToolUse", "PermissionRequest"):
        tool = str(data.get("tool_name", ""))
        row["tool"] = tool[:40]
        row["detail"] = detail(tool, data.get("tool_input"))
        if ev == "PreToolUse" and tool in ("Agent", "Task"):
            inp = data.get("tool_input") or {}
            row["spawn"] = str(inp.get("subagent_type") or "general-purpose")[:40]
            row["task"] = str(inp.get("description", ""))[:120]
        if ev == "PreToolUse" and tool == "Bash" and guest_role(data.get("tool_input")):
            row["guest"] = guest_role(data.get("tool_input"))
        if ev == "PreToolUse" and tool == "SendMessage":
            row["to"] = str((data.get("tool_input") or {}).get("to", ""))[:40]
    elif ev == "Notification":
        row["note"] = str(data.get("message", ""))[:120]
        row["kind"] = str(data.get("notification_type", data.get("type", "")))[:40]
    elif ev == "SubagentStop":
        res = last_result(data.get("agent_transcript_path") or "")
        if res:
            row["result"] = res
    elif ev == "SessionStart":
        row["source"] = str(data.get("source", ""))[:20]
    if ev != "PostToolUse":
        record(office, row)

    who = "s:" + sid
    if ev == "PostToolUse" and not aid:
        msgs = take(office, who, ("say",))
        if msgs:
            emit({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": say_text(msgs)}})
    elif ev == "Stop" and not aid:
        msgs = take(office, who, ("say",))
        if msgs:
            emit({"decision": "block", "reason": say_text(msgs)})
    elif ev == "UserPromptSubmit":
        msgs = take(office, who, ("say",))
        if msgs:
            emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": say_text(msgs)}})
    elif ev == "PermissionRequest":
        behavior = wait_for_decision(office, data, row)
        if behavior:
            record(office, {"ts": round(time.time(), 3), "ev": "OfficeDecision", "sid": sid, "aid": aid, "type": row.get("type", ""), "behavior": behavior})
            decision = {"behavior": behavior}
            if behavior == "deny":
                decision["message"] = "The user denied this from the office."
            emit({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": decision}})


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
