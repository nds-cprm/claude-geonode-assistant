#!/usr/bin/env python3
"""Index a documentation checkout (Sphinx .rst or MkDocs/Markdown .md) and optionally
compare it with a code inventory produced by inventory.py.

Read-only: only reads text files.

Usage:
    python3 -I docs_index.py <docs_path> [--format md|json] [--max N]
    python3 -I docs_index.py <docs_path> --compare inventory-core.json [--compare inventory-client.json]
"""
import argparse
import json
import os
import re
import subprocess
from collections import defaultdict

SKIP = {".git", "_build", "build", "site", "node_modules", "_static", "_templates", "locale", "venv", ".venv"}
RST_UNDERLINE = re.compile(r"^([=\-~^\"'`#*+])\1{2,}\s*$")
MD_HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")
SETTING_TOKEN = re.compile(r"\b([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\b")
PLUGIN_TOKEN = re.compile(r"\b(?:plugin|Plugin)s?\b[^\n]{0,40}?[`\"']?([A-Z][A-Za-z0-9]+)[`\"']?")
CAPS_TOKEN = re.compile(r"\b([A-Z][A-Z0-9_]{2,})\b")
ENDPOINT_TOKEN = re.compile(r"(/api/v2/[\w\-/{}<>:]*)")


def walk(root):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP and not x.startswith(".")]
        for f in files:
            if f.endswith((".rst", ".md", ".txt")):
                yield os.path.join(d, f)


def git_info(root):
    def run(*a):
        try:
            return subprocess.run(["git", "-C", root, *a], capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:
            return ""
    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"), "commit": run("rev-parse", "--short", "HEAD")}


def headings(path, text):
    out = []
    lines = text.splitlines()
    if path.endswith(".md"):
        in_code = False
        for i, line in enumerate(lines):
            if line.strip().startswith("```"):
                in_code = not in_code
            if not in_code:
                m = MD_HEADING.match(line)
                if m:
                    out.append({"level": len(m.group(1)), "title": m.group(2), "line": i + 1})
    else:
        levels = []
        for i in range(1, len(lines)):
            title, under = lines[i - 1].strip(), lines[i]
            if title and RST_UNDERLINE.match(under) and len(under.strip()) >= len(title) - 1:
                ch = under.strip()[0]
                if ch not in levels:
                    levels.append(ch)
                out.append({"level": levels.index(ch) + 1, "title": title, "line": i})
    return out


def documented_settings(files):
    """Setting names used as headings on settings / env-var reference pages."""
    out = set()
    for f in files:
        if not re.search(r"settings|env_vars", f["file"]):
            continue
        for h in f["headings"]:
            t = h["title"].strip("`* ")
            if SETTING_TOKEN.fullmatch(t) or re.fullmatch(r"[A-Z][A-Z0-9]{3,}", t):
                out.add(t)
    return sorted(out)


def index(root):
    files, settings, endpoints, plugins = [], defaultdict(set), defaultdict(set), defaultdict(set)
    caps = set()
    texts = {}
    for path in walk(root):
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        r = os.path.relpath(path, root)
        texts[r] = text
        hs = headings(path, text)
        files.append({"file": r, "title": hs[0]["title"] if hs else "", "headings": hs,
                      "toctree": bool(re.search(r"^\.\. toctree::", text, re.M))})
        for s in SETTING_TOKEN.findall(text):
            if len(s) > 4:
                settings[s].add(r)
        caps.update(CAPS_TOKEN.findall(text))
        for e in ENDPOINT_TOKEN.findall(text):
            endpoints[e.rstrip("/.,)")].add(r)
        for p in PLUGIN_TOKEN.findall(text):
            plugins[p].add(r)
    files.sort(key=lambda x: x["file"])
    as_list = lambda d: {k: sorted(v) for k, v in sorted(d.items())}
    return {"files": files, "settings_mentioned": as_list(settings),
            "api_endpoints_mentioned": as_list(endpoints), "plugin_names_mentioned": as_list(plugins),
            "caps_tokens": sorted(caps),
            "documented_settings": documented_settings(files)}, texts


def camel_words(name):
    return " ".join(re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", name)).lower()


def compare(idx, inventories, texts=None):
    report = {}
    doc_settings = set(idx["settings_mentioned"])
    doc_endpoints = " ".join(idx["api_endpoints_mentioned"])
    for inv_path in inventories:
        data = json.load(open(inv_path, encoding="utf-8"))
        kind, inv = data["meta"]["kind"], data["inventory"]
        if kind == "core":
            code_env = set(inv.get("settings_env_vars", []))
            code_defined = set(inv.get("settings_defined", [])) | set(inv.get("settings_read_in_code", [])) | set(inv.get("settings_read_with_getattr", []))
            caps = set(idx.get("caps_tokens", []))
            routes = sorted({x["prefix"] for x in inv.get("api_routes", [])})
            report["core"] = {
                "env_vars_in_code_not_in_docs": sorted(code_env - caps),
                "settings_in_code_not_in_docs": sorted((code_defined - code_env) - caps),
                "documented_settings_not_found_in_code": sorted(set(idx.get("documented_settings", [])) - code_env - code_defined),
                "api_route_prefixes_not_mentioned_in_docs": [p for p in routes if p.strip("^/").split("/")[0] not in doc_endpoints],
                "note": "documented_settings_not_found_in_code: headings on settings/env-var pages with no match in settings.py (incl. conditional blocks), env reads, or settings.X / getattr / hasattr reads — candidates for removed or renamed settings (they may still be read in other ways).",
            }
        elif kind == "client":
            origin = {x["name"]: x.get("origin", "geonode") for x in inv.get("plugin_registry", [])}
            for x in inv.get("plugins", []):
                origin.setdefault(x["name"], "geonode")
            blob = " ".join((texts or {}).values()).lower()
            blob_compact = re.sub(r"[\s_\-]+", " ", blob)
            def covered(n):
                return n.lower() in blob or camel_words(n) in blob_compact
            report["client"] = {
                "geonode_plugins_not_in_docs": sorted(n for n, o in origin.items() if o != "mapstore" and not covered(n)),
                "geonode_plugins_in_docs": sorted(n for n, o in origin.items() if o != "mapstore" and covered(n)),
                "mapstore_plugins_not_in_docs": sorted(n for n, o in origin.items() if o == "mapstore" and not covered(n)),
                "note": "Coverage = plugin name or its words (e.g. MetadataEditor -> 'metadata editor') appear in the docs text. MapStore plugins are documented in the MapStore docs; GeoNode docs may describe them only by UI label.",
            }
    return report


def to_md(meta, idx, cmp, maxn):
    out = [f"# Docs index: `{meta['path']}`", f"Branch: `{meta['git'].get('branch')}`  Commit: `{meta['git'].get('commit')}`", "",
           f"- Files: {len(idx['files'])}", f"- Settings-like tokens: {len(idx['settings_mentioned'])}",
           f"- API endpoints mentioned: {len(idx['api_endpoints_mentioned'])}", "", "## Table of contents (top headings)"]
    for f in idx["files"][: maxn * 3]:
        tops = [h["title"] for h in f["headings"] if h["level"] <= 2][:6]
        out.append(f"- `{f['file']}` — {f['title']}" + (f" ({'; '.join(tops[1:])})" if len(tops) > 1 else ""))
    if len(idx["files"]) > maxn * 3:
        out.append(f"- … {len(idx['files']) - maxn * 3} more files")
    out.append("\n## API endpoints mentioned")
    for e, fs in list(idx["api_endpoints_mentioned"].items())[:maxn]:
        out.append(f"- `{e}` ({', '.join(fs[:3])})")
    for kind, rep in (cmp or {}).items():
        out.append(f"\n## Docs vs code — {kind}")
        for k, v in rep.items():
            if isinstance(v, list):
                out.append(f"### {k} ({len(v)})")
                out += [f"- `{x}`" for x in v[:maxn]]
                if len(v) > maxn:
                    out.append(f"- … {len(v) - maxn} more")
            else:
                out.append(f"> {v}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--format", default="md", choices=["md", "json"])
    ap.add_argument("--compare", action="append", default=[], help="inventory JSON from inventory.py (repeatable)")
    ap.add_argument("--max", type=int, default=40)
    a = ap.parse_args()
    root = os.path.abspath(a.path)
    idx, texts = index(root)
    cmp = compare(idx, a.compare, texts) if a.compare else None
    meta = {"path": root, "git": git_info(root)}
    if a.format == "json":
        print(json.dumps({"meta": meta, "index": idx, "comparison": cmp}, indent=2, ensure_ascii=False))
    else:
        print(to_md(meta, idx, cmp, a.max))


if __name__ == "__main__":
    main()
