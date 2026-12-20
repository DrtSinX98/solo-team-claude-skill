#!/usr/bin/env python3
"""List the git repos of a workspace (a folder of several repos), for setup and /solo-team:senior.

    repos.py ROOT [--depth 4] [--lanes lanes] [--json]

Finds repos up to --depth levels below ROOT, not descending into a repo once found, and skipping
folders that aren't source: the lanes folder, build output, caches and hidden folders. If ROOT (or a
folder right under it) holds a repo-tool checkout (.repo/manifest.xml), or the workspace holds a manifest
repo (default.xml, else one *.xml listing <project> entries; its other *.xml files are pinned snapshots,
not read), its project list comes first, with paths from the manifest repo's parent folder (where
`repo init` lays the tree out), else from the root. Repos found on disk outside it are listed after it. Checkouts of the same repo (same remote, or a clone of another checkout here) are
grouped, so the owner can name one canonical path per repo. Reads only; standard library only.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET

SKIP = {"out", "node_modules", "__pycache__", "bazel-out", "venv", "cache", "caches"}   # never source; build/ can be (AOSP's build/make)
BUILD_MARKERS = ("CMakeCache.txt", "build.ninja", ".ninja_log", "CMakeFiles")           # a folder of build output


def git(path, *args):
    try:
        r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def is_repo(path):
    return os.path.lexists(os.path.join(path, ".git"))


def walk(root, depth, skip_names):
    """Repos up to `depth` levels below root, relative paths. Stops at a repo; skips non-source folders."""
    out, stack = [], [(root, 0)]
    while stack:
        d, lvl = stack.pop()
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name, reverse=True)
        except OSError:
            continue
        for e in entries:
            if not e.is_dir(follow_symlinks=False) or e.name.startswith(".") or e.name.lower() in SKIP \
                    or lvl == 0 and e.name in skip_names:       # hidden (.git, .repo, .cache …), build output, the lanes folder
                continue
            if is_repo(e.path):
                out.append(os.path.relpath(e.path, root))
            elif any(os.path.lexists(os.path.join(e.path, m)) for m in BUILD_MARKERS):
                continue
            elif lvl + 1 < depth:
                stack.append((e.path, lvl + 1))
    return sorted(out)


def parse_manifest(path, seen=None, incdir=None):
    """Projects of a repo-tool style manifest, following <include> (relative to incdir): [{name, path, revision, remote_url}]."""
    seen = seen or set()
    path = os.path.realpath(path)
    incdir = incdir or os.path.dirname(path)
    if path in seen:
        return [], {}, {}
    seen.add(path)
    try:
        tree = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return [], {}, {}
    if tree.tag != "manifest":
        return [], {}, {}
    projects, remotes, default = [], {}, {}
    for el in tree:
        if el.tag == "remote":
            remotes[el.get("name")] = el.get("fetch", "")
        elif el.tag == "default":
            default = dict(el.attrib)
        elif el.tag == "include" and el.get("name"):
            p, r, d = parse_manifest(os.path.join(incdir, el.get("name")), seen, incdir)
            projects += p
            remotes.update(r)
            default = default or d
        elif el.tag == "remove-project":
            projects = [p for p in projects if p["name"] != el.get("name")]
        elif el.tag == "project" and el.get("name"):
            projects.append({"name": el.get("name"), "path": el.get("path") or el.get("name"),
                             "revision": el.get("revision") or "", "remote": el.get("remote") or ""})
    for p in projects:
        p["revision"] = p["revision"] or default.get("revision", "")
        fetch = remotes.get(p["remote"] or default.get("remote", ""), "")
        p["remote_url"] = fetch.rstrip("/") + "/" + p["name"] if "://" in fetch or fetch.startswith("git@") else ""
    return projects, remotes, default


def is_manifest(f):
    try:
        t = ET.parse(f).getroot()
    except (OSError, ET.ParseError):
        return False
    return t.tag == "manifest" and (t.find("project") is not None or t.find("include") is not None)


def included(f, seen=None):
    """The files a manifest pulls in through <include>, recursively (same folder)."""
    seen = seen if seen is not None else set()
    try:
        for el in ET.parse(f).getroot().iter("include"):
            g = os.path.realpath(os.path.join(os.path.dirname(f), el.get("name", "")))
            if el.get("name") and g not in seen:
                seen.add(g)
                included(g, seen)
    except (OSError, ET.ParseError):
        pass
    return seen


def find_manifests(root, repos):
    """(manifest file, folders its paths are relative to (first that has the path wins), label, pinned files)
    for repo-tool checkouts and manifest repos. A manifest repo's other manifests are pinned snapshots."""
    found = []
    for base in [root] + [e.path for e in sorted(os.scandir(root), key=lambda e: e.name)
                          if e.is_dir(follow_symlinks=False) and not e.name.startswith(".")]:
        for f in (os.path.join(base, ".repo", "manifest.xml"), os.path.join(base, ".repo", "manifests", "default.xml")):
            if os.path.isfile(f):
                found.append((f, [base], os.path.relpath(f, root), []))
                break
    for r in repos:                                   # a manifest repo, anywhere: an xml manifest at its top level
        top = os.path.join(root, r)
        xmls = [f for f in sorted(glob.glob(os.path.join(top, "*.xml"))) if is_manifest(f)]
        if not xmls:
            continue
        main = os.path.join(top, "default.xml") if os.path.join(top, "default.xml") in xmls else xmls[0]
        parent = os.path.dirname(top)
        found.append((main, [parent] + ([root] if parent != root else []), os.path.relpath(main, root),
                      [os.path.relpath(f, root) for f in xmls if f != main and os.path.realpath(f) not in included(main)]))
    return found


def norm_url(url):
    u = url.strip().rstrip("/")
    u = re.sub(r"\.git$", "", u)
    m = re.match(r"^[\w.-]+@([^:/]+):(.+)$", u)              # git@host:path
    if m:
        return f"{m.group(1).lower()}/{m.group(2)}"
    m = re.match(r"^[a-z+]+://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+)$", u)   # scheme://[user@]host[:port]/path
    if m:
        return f"{m.group(1).lower()}/{m.group(2)}"
    return u


def remote_of(path):
    """The repo's fetch URL: origin's if it has one, else its first remote's."""
    lines = git(path, "config", "--get-regexp", r"^remote\..*\.url$").splitlines()
    urls = dict(l.split(" ", 1) for l in lines if " " in l)
    return urls.get("remote.origin.url") or (next(iter(urls.values())) if urls else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root")
    ap.add_argument("--depth", type=int, default=4)
    ap.add_argument("--lanes", default="lanes", help="the lanes folder, relative to root (skipped)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    root = os.path.realpath(a.root)
    lanes = os.path.normpath(a.lanes).split(os.sep)[0]
    on_disk = walk(root, a.depth, {lanes})

    manifests = find_manifests(root, on_disk)
    listed, man_info = {}, []
    for f, bases, label, pinned in manifests:
        repo_tool = os.path.basename(os.path.dirname(f)) == ".repo"     # .repo/manifest.xml includes from .repo/manifests/
        projects = parse_manifest(f, incdir=os.path.join(os.path.dirname(f), "manifests") if repo_tool else None)[0]
        man_info.append({"file": label, "base": os.path.relpath(bases[0], root), "projects": len(projects), "pinned": pinned})
        for p in projects:          # the first base where the path exists; if none has it, the first base (reported missing)
            base = next((b for b in bases if is_repo(os.path.join(b, p["path"]))), bases[0])
            rel = os.path.normpath(os.path.relpath(os.path.join(base, p["path"]), root))
            listed.setdefault(rel, p)

    repos = {}
    for rel, p in listed.items():
        repos[rel] = {"path": rel, "source": "manifest", "present": is_repo(os.path.join(root, rel)),
                      "revision": p["revision"], "remote": p["remote_url"]}
    for rel in on_disk:
        if rel not in repos:
            repos[rel] = {"path": rel, "source": "disk", "present": True, "revision": "", "remote": ""}
    for r in repos.values():
        if r["present"]:
            full = os.path.join(root, r["path"])
            r["remote"] = remote_of(full) or r["remote"]
            r["branch"] = git(full, "symbolic-ref", "-q", "--short", "HEAD") or "(detached)"
        else:
            r["branch"] = ""
        r["manifest_repo"] = any(m["file"].startswith(r["path"] + os.sep) for m in man_info)

    # the same repo checked out more than once: same remote, or a clone of another checkout in this workspace
    by_real = {os.path.realpath(os.path.join(root, r["path"])): r for r in repos.values() if r["present"]}

    def ident(r, depth=0):
        url = r["remote"]
        local = os.path.realpath(os.path.join(root, r["path"], url)) if url and not re.match(r"^[\w.+-]+(://|@)", url) else ""
        if local in by_real and depth < 8 and by_real[local] is not r:
            return ident(by_real[local], depth + 1)
        if url and not local:
            return norm_url(url)
        return "local:" + r["path"]
    groups = {}
    for r in repos.values():
        if r["present"]:
            r["identity"] = ident(r)
            groups.setdefault(r["identity"], []).append(r["path"])
    dups = {k: v for k, v in groups.items() if len(v) > 1}

    ordered = sorted(repos.values(), key=lambda r: (r["source"] != "manifest", r["path"]))
    if a.json:
        print(json.dumps({"root": root, "manifests": man_info, "repos": ordered, "same_repo": dups}, indent=1))
        return
    if man_info:
        print("Manifest: " + "; ".join(f"{m['file']} ({m['projects']} projects, paths from {m['base']}/)"
                                       + (f", pinned snapshots not read: {', '.join(m['pinned'])}" if m["pinned"] else "") for m in man_info))
    else:
        print(f"No manifest; repos found on disk up to {a.depth} levels down.")
    w = max([len(r["path"]) for r in ordered] + [4])
    print(f"{'path':<{w}}  {'from':<8}  {'branch':<14}  remote")
    for r in ordered:
        state = r["branch"] if r["present"] else "(missing)"
        tag = r["source"] + ("*" if r["manifest_repo"] else "")
        print(f"{r['path']:<{w}}  {tag:<8}  {state:<14}  {r['remote'] or '—'}")
    if any(r["manifest_repo"] for r in ordered):
        print("* the manifest repo")
    if dups:
        print("\nSame repo, several checkouts: name one canonical path for each in CLAUDE.md §Git:")
        for k, v in sorted(dups.items()):
            print(f"  {k}: {', '.join(sorted(v))}")


if __name__ == "__main__":
    main()
