#!/usr/bin/env python3
"""Small, dependency-free client for the GeoNode REST API v2.

Configuration (environment variables):
    GEONODE_URL       base URL of the instance, e.g. https://geonode.example.org
    GEONODE_TOKEN     OAuth2 access token (sent as "Authorization: Bearer ...")
    GEONODE_USER /
    GEONODE_PASSWORD  HTTP Basic credentials (used when no token is set)

Read commands never change the instance. Write commands (put, patch, post, delete,
perms-set, upload) refuse to run without --yes.

Examples:
    geonode_api.py get resources --param "filter{resource_type}=dataset" --param page_size=5
    geonode_api.py get resources --all --fields pk,title,resource_type
    geonode_api.py perms-get 42
    geonode_api.py perms-set 42 perms.json --yes
    geonode_api.py upload roads.shp roads.dbf roads.shx roads.prj --yes
    geonode_api.py wait <execution_id>
    geonode_api.py request POST resources/42/favorite --yes
"""
import argparse
import base64
import json
import mimetypes
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
SIDECARS = {".dbf": "dbf_file", ".shx": "shx_file", ".prj": "prj_file", ".cpg": "cpg_file",
            ".xml": "xml_file", ".sld": "sld_file"}
BASE_EXT = (".shp", ".tif", ".tiff", ".geojson", ".json", ".gpkg", ".kml", ".kmz", ".csv", ".zip",
            ".xlsx", ".xls", ".pdf", ".doc", ".docx", ".png", ".jpg", ".jpeg", ".txt")


def config():
    url = os.environ.get("GEONODE_URL", "").rstrip("/")
    if not url:
        sys.exit("Set GEONODE_URL (e.g. https://geonode.example.org)")
    headers = {"Accept": "application/json"}
    token = os.environ.get("GEONODE_TOKEN")
    user, pwd = os.environ.get("GEONODE_USER"), os.environ.get("GEONODE_PASSWORD")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    elif user and pwd:
        headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode()
    return url, headers


def api_url(base, path, params=None):
    if path.startswith("http://") or path.startswith("https://"):
        url = path
    else:
        path = path.lstrip("/")
        if not path.startswith("api/"):
            path = "api/v2/" + path
        url = f"{base}/{path}"
    if params:
        sep = "&" if "?" in url else "?"
        url += sep + urllib.parse.urlencode(params, doseq=True, safe="{}[]")
    return url


def call(method, url, headers, body=None, content_type=None, insecure=False):
    h = dict(headers)
    if content_type:
        h["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    ctx = ssl._create_unverified_context() if insecure else None
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=120) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw and "json" in r.headers.get("Content-Type", "") else raw.decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            raw = json.loads(raw)
        except ValueError:
            pass
        return e.code, raw
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", e)
        sys.exit(f"Could not reach {url.split('?')[0]}: {reason}. Check GEONODE_URL, the network/proxy "
                 "between this machine and the instance, or run the command where the instance is reachable.")


def parse_params(items):
    out = []
    for it in items or []:
        k, _, v = it.partition("=")
        out.append((k, v))
    return out


def pick(obj, fields):
    if not fields:
        return obj
    return {f: obj.get(f) for f in fields}


def list_key(data):
    for k, v in data.items():
        if isinstance(v, list) and k not in ("links",):
            return k
    return None


def multipart(fields, files):
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    for k, path in files:
        name = os.path.basename(path)
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        with open(path, "rb") as fh:
            data = fh.read()
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\n"
                     f"Content-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def require_yes(args, what):
    if not args.yes:
        sys.exit(f"Refusing to {what} without --yes (this changes the instance).")


def out(status, data):
    print(json.dumps({"status": status, "data": data}, indent=2, ensure_ascii=False))
    if status >= 400:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--insecure", action="store_true", help="skip TLS verification (self-signed test instances only)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("get", help="GET a path under /api/v2/")
    g.add_argument("path")
    g.add_argument("--param", action="append", help="query parameter k=v (repeatable)")
    g.add_argument("--all", action="store_true", help="follow pagination and merge all pages")
    g.add_argument("--fields", help="comma-separated fields to keep from each item")
    g.add_argument("--max-pages", type=int, default=50)

    r = sub.add_parser("request", help="any method; write methods need --yes")
    r.add_argument("method")
    r.add_argument("path")
    r.add_argument("json_file", nargs="?", help="JSON body file ('-' for stdin)")
    r.add_argument("--param", action="append")
    r.add_argument("--yes", action="store_true")

    pg = sub.add_parser("perms-get", help="GET resources/{pk}/permissions (4.x/5.x)")
    pg.add_argument("pk")

    ps = sub.add_parser("perms-set", help="PUT resources/{pk}/permissions with a perm spec JSON (4.x/5.x)")
    ps.add_argument("pk")
    ps.add_argument("json_file")
    ps.add_argument("--patch", action="store_true", help="use PATCH (merge) instead of PUT (replace)")
    ps.add_argument("--yes", action="store_true")
    ps.add_argument("--wait", action="store_true", help="poll the execution until it finishes")

    up = sub.add_parser("upload", help="POST uploads/upload with a dataset or document (4.x/5.x)")
    up.add_argument("files", nargs="+", help="base file first or any order; sidecars (.dbf .shx .prj .xml .sld) are detected")
    up.add_argument("--field", action="append", help="extra form field k=v (e.g. action=upload, overwrite_existing_layer=true)")
    up.add_argument("--yes", action="store_true")
    up.add_argument("--wait", action="store_true")

    w = sub.add_parser("wait", help="poll an execution request until finished/failed")
    w.add_argument("exec_id")
    w.add_argument("--interval", type=float, default=3)
    w.add_argument("--timeout", type=float, default=900)

    args = ap.parse_args()
    base, headers = config()

    def wait_exec(exec_id, interval=3, timeout=900):
        t0 = time.time()
        while True:
            st, data = call("GET", api_url(base, f"executionrequest/{exec_id}"), headers, insecure=args.insecure)
            req = data.get("request", data) if isinstance(data, dict) else {}
            status = req.get("status")
            print(json.dumps({"exec_id": exec_id, "status": status, "step": req.get("step"),
                              "log": req.get("log")}, ensure_ascii=False), file=sys.stderr)
            if st >= 400 or status in ("finished", "failed") or time.time() - t0 > timeout:
                return st, data
            time.sleep(interval)

    if args.cmd == "get":
        params = parse_params(args.param)
        fields = [f.strip() for f in args.fields.split(",")] if args.fields else None
        url = api_url(base, args.path, params)
        st, data = call("GET", url, headers, insecure=args.insecure)
        if st >= 400 or not isinstance(data, dict):
            return out(st, data)
        key = list_key(data)
        if key is None:
            return out(st, pick(data, fields))
        items, pages = list(data[key]), 1
        while args.all and data.get("links", {}).get("next") and pages < args.max_pages:
            st, data = call("GET", data["links"]["next"], headers, insecure=args.insecure)
            if st >= 400:
                return out(st, data)
            items += data.get(key, [])
            pages += 1
        return out(st, {"total": data.get("total"), "pages_read": pages, key: [pick(i, fields) for i in items]})

    if args.cmd == "request":
        method = args.method.upper()
        if method in WRITE_METHODS:
            require_yes(args, f"send {method}")
        body = None
        if args.json_file:
            body = (sys.stdin.read() if args.json_file == "-" else open(args.json_file, encoding="utf-8").read()).encode()
        st, data = call(method, api_url(base, args.path, parse_params(args.param)), headers, body,
                        "application/json" if body else None, args.insecure)
        return out(st, data)

    if args.cmd == "perms-get":
        return out(*call("GET", api_url(base, f"resources/{args.pk}/permissions"), headers, insecure=args.insecure))

    if args.cmd == "perms-set":
        require_yes(args, "change permissions")
        body = open(args.json_file, encoding="utf-8").read().encode()
        json.loads(body)  # validate
        st, data = call("PATCH" if args.patch else "PUT", api_url(base, f"resources/{args.pk}/permissions"),
                        headers, body, "application/json", args.insecure)
        if args.wait and st < 400 and isinstance(data, dict) and data.get("execution_id"):
            return out(*wait_exec(data["execution_id"]))
        return out(st, data)

    if args.cmd == "upload":
        require_yes(args, "upload")
        fields = dict(parse_params(args.field)) or {}
        fields.setdefault("action", "upload")
        files, base_set = [], False
        for p in args.files:
            ext = os.path.splitext(p)[1].lower()
            if ext in SIDECARS and not (ext == ".xml" and not base_set and len(args.files) == 1):
                files.append((SIDECARS[ext], p))
            elif not base_set:
                files.append(("base_file", p))
                base_set = True
            else:
                sys.exit(f"Two base files given ({p}); upload one dataset at a time.")
        if not base_set:
            sys.exit("No base file (e.g. .shp, .tif, .gpkg, .geojson, .csv, .zip) among the files.")
        body, ctype = multipart(fields, files)
        st, data = call("POST", api_url(base, "uploads/upload"), headers, body, ctype, args.insecure)
        if args.wait and st < 400 and isinstance(data, dict) and data.get("execution_id"):
            return out(*wait_exec(data["execution_id"]))
        return out(st, data)

    if args.cmd == "wait":
        return out(*wait_exec(args.exec_id, args.interval, args.timeout))


if __name__ == "__main__":
    main()
