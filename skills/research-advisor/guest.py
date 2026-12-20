#!/usr/bin/env python3
"""Send one self-contained message to the advisor's researcher or co-advisor CLI and save the reply.

Usage: guest.py ROLE IN_FILE OUT_FILE [--timeout SECONDS]

ROLE is "researcher" or "co-advisor", configured in .claude/guests.json at the project root:
  {"researcher": {"cli": "gemini", "model": ""}, "co-advisor": {"cli": "codex", "model": ""}}
An empty model means the CLI's default. Roles filled by a Claude Code session or by hand are not run here.

The CLI runs once, read-only, in the project folder, with the owner's own login:
  gemini -p <message> --approval-mode plan --output-format json [-m MODEL]
  codex exec --sandbox read-only --ephemeral -o <file> [-m MODEL] -   (message on stdin)
Nothing is remembered between sends. The reply is written to OUT_FILE (never overwritten), and the
start and end are logged to the project's office, if it has one, so the office shows the exchange.
Standard library only. Exit codes: 0 reply saved, 1 the CLI failed, 2 usage or configuration problem.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROLES = ("researcher", "co-advisor")


def project_root():
    root = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    try:                                   # a worktree's main checkout holds the config and the office
        common = subprocess.run(["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True, timeout=5).stdout.strip()
        if common and os.path.isfile(os.path.join(os.path.dirname(common), ".claude", "guests.json")):
            return root, os.path.dirname(common)
    except (OSError, subprocess.SubprocessError):
        pass
    home, d = os.path.realpath(os.path.expanduser("~")), os.path.realpath(root)   # a workspace: walk up to the root's config
    while not os.path.isfile(os.path.join(d, ".claude", "guests.json")) and d != home and os.path.dirname(d) != d:
        d = os.path.dirname(d)
        if d != home and os.path.isfile(os.path.join(d, ".claude", "guests.json")):
            return root, d
    return root, root


def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def log(main, row):
    office = os.path.join(main, ".claude", "office")
    if os.path.isdir(office):
        row["ts"] = round(time.time(), 3)
        with open(os.path.join(office, "events.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")


def run(cli, model, text, cwd, timeout):
    """Run the CLI once; return (reply, error)."""
    if cli == "gemini":
        cmd = ["gemini", "-p", text, "--approval-mode", "plan", "--output-format", "json"] + (["-m", model] if model else [])
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        try:
            out = json.loads(p.stdout)
        except ValueError:
            out = {}
        if p.returncode == 0 and out.get("response"):
            return out["response"], None
        err = (out.get("error") or {}).get("message") or p.stderr.strip() or p.stdout.strip()
        if "trusted directory" in err:
            err += "\nTrust this folder once by running `gemini` here interactively (that is the owner's decision)."
        return None, err[-2000:]
    if cli == "codex":
        fd, last = tempfile.mkstemp(suffix=".md")
        os.close(fd)
        try:
            cmd = ["codex", "exec", "--sandbox", "read-only", "--ephemeral", "-o", last] + (["-m", model] if model else []) + ["-"]
            p = subprocess.run(cmd, cwd=cwd, input=text, capture_output=True, text=True, timeout=timeout)
            reply = open(last, encoding="utf-8").read().strip() if os.path.exists(last) else ""
            if p.returncode == 0 and reply:
                return reply, None
            return None, (p.stderr.strip() or p.stdout.strip() or "no reply")[-2000:]
        finally:
            os.remove(last)
    return None, f"unknown cli {cli!r} (use gemini or codex)"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("role", choices=ROLES)
    ap.add_argument("in_file")
    ap.add_argument("out_file")
    ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()
    root, main_dir = project_root()
    try:
        cfg = json.load(open(os.path.join(main_dir, ".claude", "guests.json"), encoding="utf-8")).get(a.role)
    except (OSError, ValueError):
        cfg = None
    if not isinstance(cfg, dict) or not cfg.get("cli"):
        die(f"{a.role} is not a CLI in .claude/guests.json (it is {cfg!r}); message it as a session or hand it over by hand.")
    cli, model = cfg["cli"], cfg.get("model", "")
    if not shutil.which(cli):
        die(f"{cli} is not installed or not on PATH.")
    if os.path.exists(a.out_file):
        die(f"{a.out_file} exists; pick a new name.")
    text = open(a.in_file, encoding="utf-8").read()
    about = next((l.strip("# ").strip() for l in text.splitlines() if l.strip()), "")[:80]
    log(main_dir, {"ev": "GuestStart", "role": a.role, "cli": cli, "model": model, "in": os.path.relpath(a.in_file, root), "about": about})
    try:
        reply, err = run(cli, model, text, root, a.timeout)
    except subprocess.TimeoutExpired:
        reply, err = None, f"no reply within {a.timeout} s"
    if reply:
        os.makedirs(os.path.dirname(os.path.abspath(a.out_file)), exist_ok=True)
        with open(a.out_file, "w", encoding="utf-8") as f:
            f.write(f"<!-- {a.role}: {cli}{' ' + model if model else ''}, {time.strftime('%Y-%m-%d %H:%M')}; unchecked until the advisor checks it -->\n\n{reply}\n")
    log(main_dir, {"ev": "GuestEnd", "role": a.role, "cli": cli, "ok": bool(reply), "out": os.path.relpath(a.out_file, root) if reply else "", "error": (err or "")[:200]})
    if not reply:
        print(f"{a.role} ({cli}) failed: {err}", file=sys.stderr)
        sys.exit(1)
    print(f"{a.role} ({cli}) replied: {a.out_file}")


if __name__ == "__main__":
    main()
