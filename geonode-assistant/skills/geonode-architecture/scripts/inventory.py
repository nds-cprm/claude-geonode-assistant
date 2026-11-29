#!/usr/bin/env python3
"""Static inventory of a GeoNode core or geonode-mapstore-client checkout.

Read-only: parses files, never imports or executes project code.

Usage:
    python3 -I inventory.py <repo_path> [--kind auto|core|client] [--format md|json] [--max N]
"""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
import warnings

warnings.filterwarnings("ignore", category=SyntaxWarning)
from collections import defaultdict

SKIP_DIRS = {
    ".git", "node_modules", "migrations", "__pycache__", "dist", "build",
    "MapStore2", "venv", ".venv", "static", "locale", "fixtures",
}


def walk(root, exts):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        for f in files:
            if f.endswith(exts):
                yield os.path.join(d, f)


def rel(path, root):
    return os.path.relpath(path, root)


def is_test(path):
    p = path.replace("\\", "/")
    return "/tests/" in p or "/test/" in p or os.path.basename(p).startswith("test") or "__tests__" in p


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def git_info(root):
    def run(*a):
        try:
            return subprocess.run(["git", "-C", root, *a], capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:
            return ""
    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"), "commit": run("rev-parse", "--short", "HEAD"),
            "describe": run("describe", "--tags", "--always")}


def detect_kind(root):
    if os.path.isfile(os.path.join(root, "geonode", "settings.py")):
        return "core"
    if os.path.isdir(os.path.join(root, "geonode_mapstore_client", "client")):
        return "client"
    return "unknown"


def name_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{name_of(node.value)}.{node.attr}"
    if isinstance(node, ast.Call):
        return name_of(node.func)
    return ""


# ---------------- core (Python/Django) ----------------

def inventory_core(root):
    pkg = os.path.join(root, "geonode")
    out = defaultdict(list)
    env_vars = set()
    route_re = re.compile(r"\.register\(\s*r?['\"]([^'\"]+)['\"]\s*,\s*([\w.]+)")
    path_re = re.compile(r"\b(?:re_path|path|url)\(\s*r?['\"]([^'\"]*)['\"]")
    env_re = re.compile(r"(?:os\.getenv|os\.environ\.get|getenv)\(\s*['\"](\w+)['\"]")
    getattr_re = re.compile(r"(?:getattr|hasattr)\(\s*\w*settings\s*,\s*['\"]([A-Z][A-Z0-9_]+)['\"]")
    attr_re = re.compile(r"\b\w*settings\.([A-Z][A-Z0-9_]+)\b")
    settings_read = set()

    for d, dirs, files in os.walk(pkg):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        if "apps.py" in files and not is_test(d):
            out["django_apps"].append(rel(d, root))
        if os.path.basename(d) == "commands" and os.path.basename(os.path.dirname(d)) == "management":
            for f in files:
                if f.endswith(".py") and not f.startswith("_"):
                    out["management_commands"].append({"name": f[:-3], "file": rel(os.path.join(d, f), root)})

    for path in walk(pkg, (".py",)):
        if is_test(path):
            continue
        src = read(path)
        r = rel(path, root)
        env_vars.update(env_re.findall(src))
        settings_read.update(getattr_re.findall(src))
        settings_read.update(attr_re.findall(src))
        if os.path.basename(path) == "urls.py":
            for p in path_re.findall(src):
                out["url_patterns"].append({"pattern": p, "file": r})
        for prefix, view in route_re.findall(src):
            out["api_routes"].append({"prefix": prefix, "viewset": view, "file": r})
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        in_models = os.path.basename(path) == "models.py" or "/models/" in path.replace("\\", "/")
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases = [name_of(b) for b in node.bases]
                bstr = " ".join(bases)
                entry = {"name": node.name, "bases": bases, "file": r, "line": node.lineno}
                if in_models and re.search(r"Model\b|ResourceBase|Model$", bstr):
                    out["models"].append(entry)
                if re.search(r"ViewSet|APIView|GenericAPIView", bstr):
                    out["api_views"].append(entry)
                if re.search(r"Serializer", bstr) and node.name.endswith("Serializer"):
                    out["serializers"].append(entry)
                if node.name.endswith("Handler") or re.search(r"Handler\b", bstr):
                    out["handlers"].append(entry)
                if node.name.endswith(("Manager", "Storage")) and not in_models:
                    out["managers_storages"].append(entry)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decos = [name_of(d) for d in node.decorator_list]
                if any(re.search(r"(^|\.)(task|shared_task)$", x) for x in decos):
                    out["celery_tasks"].append({"name": node.name, "file": r, "line": node.lineno})
                if any(x.endswith("receiver") for x in decos):
                    out["signal_receivers"].append({"name": node.name, "file": r, "line": node.lineno})
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "connect":
                tgt = name_of(node.func.value)
                if "signal" in tgt.lower() or tgt.split(".")[-1].startswith(("post_", "pre_", "m2m_")):
                    handler = name_of(node.args[0]) if node.args else ""
                    out["signal_connections"].append({"signal": tgt, "handler": handler, "file": r, "line": node.lineno})
    out["settings_env_vars"] = sorted(env_vars)
    # apps declared in settings.py (GeoNode 3.x apps often have no apps.py)
    declared = set(re.findall(r"['\"](geonode(?:\.[a-z_0-9]+)*)['\"]", read(os.path.join(pkg, "settings.py"))))
    for mod in declared:
        d = os.path.join(root, *mod.split("."))
        if os.path.isdir(d) and os.path.isfile(os.path.join(d, "__init__.py")):
            r = rel(d, root)
            if r not in out["django_apps"]:
                out["django_apps"].append(r)
    out["settings_read_in_code"] = sorted(settings_read)
    defined = set()
    try:
        stree = ast.parse(read(os.path.join(pkg, "settings.py")))

        def visit(body):
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, (ast.AnnAssign, ast.AugAssign)) else []
                for t in targets:
                    for n in ([t] if isinstance(t, ast.Name) else [e for e in getattr(t, "elts", []) if isinstance(e, ast.Name)]):
                        if n.id.isupper():
                            defined.add(n.id)
                for field in ("body", "orelse", "finalbody"):
                    visit(getattr(node, field, []) or [])
                for h in getattr(node, "handlers", []) or []:
                    visit(h.body)
        visit(stree.body)
    except SyntaxError:
        pass
    out["settings_defined"] = sorted(defined)
    return out


# ---------------- client (JS/React) ----------------

IMPORT_DEFAULT = re.compile(r"import\s+(\w+)\s+from\s+['\"]([^'\"]+)['\"]")
IMPORT_NAMED = re.compile(r"import\s*\{([^}]*)\}\s*from\s+['\"]([^'\"]+)['\"]", re.S)
LAZY_PLUGIN = re.compile(
    r"to(?:Module|Lazy)Plugin\(\s*['\"](\w+)['\"]\s*,\s*(?:\(\)\s*=>\s*)?import\(\s*(?:/\*.*?\*/\s*)?['\"]([^'\"]+)['\"]", re.S)


def _origin(src_path, js_root):
    """Classify where a plugin implementation comes from."""
    if src_path.startswith("@mapstore/"):
        return "mapstore"
    if src_path.startswith(("@js/", "./", "../")):
        local = src_path.replace("@js/", "", 1).lstrip("./")
        for cand in (local, local + ".jsx", local + ".js", os.path.join(local, "index.jsx"), os.path.join(local, "index.js")):
            f = os.path.join(js_root, cand) if not src_path.startswith(".") else os.path.join(js_root, "plugins", cand)
            if os.path.isfile(f):
                txt = read(f)
                if re.search(r"from\s+['\"]@mapstore/framework/plugins/", txt) and "createPlugin(" not in txt:
                    return "geonode-wraps-mapstore"
                return "geonode"
        return "geonode"
    return "other"


def _split_top_level(body):
    parts, depth, cur, quote = [], 0, [], None
    i = 0
    while i < len(body):
        ch = body[i]
        if quote:
            cur.append(ch)
            if ch == "\\":
                cur.append(body[i + 1]); i += 1
            elif ch == quote:
                quote = None
        elif body.startswith("/*", i):
            j = body.find("*/", i + 2); j = len(body) if j < 0 else j + 2
            cur.append(body[i:j]); i = j; continue
        elif body.startswith("//", i):
            j = body.find("\n", i); j = len(body) if j < 0 else j
            i = j; continue
        elif ch in "'\"`":
            quote = ch; cur.append(ch)
        elif ch in "([{":
            depth += 1; cur.append(ch)
        elif ch in ")]}":
            depth -= 1; cur.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(cur).strip()); cur = []
        else:
            cur.append(ch)
        i += 1
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return parts


def parse_plugin_registry(js_root, root):
    """Parse `export const plugins = {...}` registries plus any lazy toModulePlugin() calls."""
    entries, seen = [], set()
    for path in walk(js_root, (".js", ".jsx")):
        if is_test(path):
            continue
        src = read(path)
        if not re.search(r"to(?:Module|Lazy)Plugin\(", src) and not re.search(r"export\s+const\s+plugins\s*=\s*\{", src):
            continue
        r = rel(path, root)
        imports = {}
        for name, p in IMPORT_DEFAULT.findall(src):
            imports[name] = p
        for names, p in IMPORT_NAMED.findall(src):
            for n in names.split(","):
                n = n.strip()
                if not n:
                    continue
                local = n.split(" as ")[-1].strip()
                imports[local] = p
        m = re.search(r"export\s+const\s+plugins\s*=\s*\{", src)
        if m:
            start, depth, i = m.end(), 1, m.end()
            while i < len(src) and depth:
                depth += {"{": 1, "}": -1}.get(src[i], 0)
                i += 1
            for part in _split_top_level(src[start:i - 1]):
                if not part or part.startswith("..."):
                    continue
                key, _, val = part.partition(":")
                key, val = key.strip(), val.strip() or key.strip()
                lazy = LAZY_PLUGIN.search(val)
                if lazy:
                    name, src_path, is_lazy = lazy.group(1), lazy.group(2), True
                else:
                    ident = re.match(r"[\w.]+", val)
                    ident = ident.group(0) if ident else val
                    src_path, is_lazy = imports.get(ident.split(".")[0], ""), False
                    name = re.sub(r"Plugin$", "", key)
                entries.append({"name": name, "key": key, "lazy": is_lazy, "source": src_path,
                                "origin": _origin(src_path, js_root) if src_path else "unknown", "file": r})
                seen.add((key, r))
        # lazy plugins declared outside a registry object
        for name, src_path in LAZY_PLUGIN.findall(src):
            if any(e["name"] == name and e["file"] == r for e in entries):
                continue
            entries.append({"name": name, "key": name + "Plugin", "lazy": True, "source": src_path,
                            "origin": _origin(src_path, js_root), "file": r})
    return entries

def inventory_client(root):
    base = os.path.join(root, "geonode_mapstore_client", "client")
    js = os.path.join(base, "js")
    out = defaultdict(list)
    plugin_re = re.compile(r"createPlugin\(\s*['\"](\w+)['\"]")
    epic_re = re.compile(r"export\s+const\s+(\w+)\s*=\s*\(?\s*action\$")
    export_re = re.compile(r"export\s+(?:const|function|async\s+function)\s+(\w+)")
    import_ms = re.compile(r"from\s+['\"]@mapstore/(?:framework/)?([\w/]+)['\"]")
    ms_usage = defaultdict(int)

    for path in walk(js, (".js", ".jsx", ".ts", ".tsx")):
        if is_test(path):
            continue
        src = read(path)
        r = rel(path, root)
        parts = rel(path, js).replace("\\", "/").split("/")
        top = parts[0] if len(parts) > 1 else ""
        for p in plugin_re.findall(src):
            out["plugins"].append({"name": p, "file": r})
        for e in epic_re.findall(src):
            out["epics"].append({"name": e, "file": r})
        if top == "api":
            for e in export_re.findall(src):
                out["api_functions"].append({"name": e, "file": r})
        if top in ("routes", "apps", "pages"):
            out["routes_apps_pages"].append(r)
        if top == "reducers":
            out["reducers"].append(r)
        if top == "selectors":
            out["selectors"].append(r)
        for m in import_ms.findall(src):
            ms_usage[m.split("/")[0]] += 1
    out["mapstore_framework_usage"] = dict(sorted(ms_usage.items(), key=lambda kv: -kv[1]))
    out["plugin_registry"] = parse_plugin_registry(js, root)
    for cfg in walk(os.path.join(base, "static"), (".json",)) if os.path.isdir(os.path.join(base, "static")) else []:
        if os.path.basename(cfg).lower().startswith(("localconfig", "pluginsconfig")):
            out["config_files"].append(rel(cfg, root))
    # also check top-level configs
    for d in (os.path.join(root, "geonode_mapstore_client", "static"), os.path.join(root, "geonode_mapstore_client", "templates")):
        for f in walk(d, (".json", ".html")) if os.path.isdir(d) else []:
            b = os.path.basename(f).lower()
            if "localconfig" in b or "pluginsconfig" in b or b.startswith("_geonode_config"):
                out["config_files"].append(rel(f, root))
    sub = os.path.join(base, "MapStore2")
    out["mapstore_submodule_present"] = os.path.isdir(sub) and bool(os.listdir(sub))
    pkg = os.path.join(base, "package.json")
    if os.path.isfile(pkg):
        try:
            data = json.loads(read(pkg))
            out["npm_scripts"] = data.get("scripts", {})
        except ValueError:
            pass
    return out


# ---------------- output ----------------

def to_md(meta, inv, maxn):
    lines = [f"# Inventory: {meta['kind']} @ {meta['git'].get('describe') or meta['git'].get('commit') or 'unknown'}",
             f"Path: `{meta['path']}`  Branch: `{meta['git'].get('branch')}`  Commit: `{meta['git'].get('commit')}`", ""]
    lines.append("| Section | Count |\n|---|---|")
    for k, v in inv.items():
        if isinstance(v, (list, dict)):
            lines.append(f"| {k} | {len(v)} |")
    lines.append("")
    for k, v in inv.items():
        lines.append(f"## {k}")
        if isinstance(v, dict):
            for kk, vv in list(v.items())[:maxn]:
                lines.append(f"- `{kk}`: {vv}")
        elif isinstance(v, list):
            for item in v[:maxn]:
                if isinstance(item, dict):
                    label = item.get("name") or item.get("prefix") or item.get("pattern") or item.get("signal")
                    extra = item.get("viewset") or item.get("handler") or ((item.get("origin", "") + (" (lazy)" if item.get("lazy") else "")) if "origin" in item else "")
                    loc = item.get("file", "") + (f":{item['line']}" if "line" in item else "")
                    lines.append(f"- `{label}` {('→ ' + extra) if extra else ''} ({loc})")
                else:
                    lines.append(f"- `{item}`")
            if len(v) > maxn:
                lines.append(f"- … {len(v) - maxn} more (use --format json for all)")
        else:
            lines.append(f"- {v}")
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--kind", default="auto", choices=["auto", "core", "client"])
    ap.add_argument("--format", default="md", choices=["md", "json"])
    ap.add_argument("--max", type=int, default=40, help="max items per section in md output")
    a = ap.parse_args()
    root = os.path.abspath(a.path)
    kind = detect_kind(root) if a.kind == "auto" else a.kind
    if kind == "unknown":
        sys.exit("Could not detect repository type; pass --kind core|client")
    inv = inventory_core(root) if kind == "core" else inventory_client(root)
    if kind == "client":
        reg = inv.get("plugin_registry", [])
        inv["plugin_registry_summary"] = {o: sum(1 for e in reg if e["origin"] == o) for o in sorted({e["origin"] for e in reg})}
    for k, v in inv.items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            v.sort(key=lambda x: (x.get("file", ""), x.get("line", 0)))
        elif isinstance(v, list):
            v.sort()
    meta = {"kind": kind, "path": root, "git": git_info(root)}
    if a.format == "json":
        print(json.dumps({"meta": meta, "inventory": inv}, indent=2, ensure_ascii=False))
    else:
        print(to_md(meta, inv, a.max))


if __name__ == "__main__":
    main()
