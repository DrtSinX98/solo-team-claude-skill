#!/usr/bin/env python3
"""Records one Claude Code hook event for the solo-team office.

Writes a single short JSON line to <project>/.claude/office/events.jsonl, only when that
folder exists (the project opted in). Never prints, never fails: any error exits 0.
Details are kept short on purpose: file names, not contents; a command's first word only.
"""
import json
import os
import sys
import time
from urllib.parse import urlparse

MAX_BYTES = 5 * 1024 * 1024  # rotate the log at 5 MB


def detail(tool, inp):
    """A few words saying what a tool call is doing, without its contents."""
    if not isinstance(inp, dict):
        return ""
    path = inp.get("file_path") or inp.get("notebook_path") or inp.get("path") or ""
    if tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit") and path:
        return os.path.basename(str(path))
    if tool == "Bash":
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
    if tool == "Skill":
        return str(inp.get("skill", inp.get("name", "")))[:40]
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


def main():
    data = json.loads(sys.stdin.read() or "{}")
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    office = os.path.join(root, ".claude", "office")
    if not os.path.isdir(office):
        return
    ev = data.get("hook_event_name", "")
    row = {"ts": round(time.time(), 3), "ev": ev, "sid": str(data.get("session_id", ""))[:12]}
    if data.get("agent_id"):
        row["aid"] = str(data["agent_id"])[:40]
    if data.get("agent_type"):
        row["type"] = str(data["agent_type"])[:40]
    if ev == "PreToolUse":
        tool = str(data.get("tool_name", ""))
        row["tool"] = tool[:40]
        row["detail"] = detail(tool, data.get("tool_input"))
        if tool in ("Agent", "Task"):
            inp = data.get("tool_input") or {}
            row["spawn"] = str(inp.get("subagent_type") or "general-purpose")[:40]
            row["task"] = str(inp.get("description", ""))[:120]
    elif ev == "Notification":
        row["note"] = str(data.get("message", ""))[:120]
        row["kind"] = str(data.get("notification_type", data.get("type", "")))[:40]
    elif ev == "SubagentStop":
        res = last_result(data.get("agent_transcript_path") or "")
        if res:
            row["result"] = res
    elif ev == "SessionStart":
        row["source"] = str(data.get("source", ""))[:20]
    log = os.path.join(office, "events.jsonl")
    try:
        if os.path.getsize(log) > MAX_BYTES:
            os.replace(log, os.path.join(office, "events.1.jsonl"))
    except OSError:
        pass
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
