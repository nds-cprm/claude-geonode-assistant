#!/usr/bin/env python3
"""Summarize OpenShift/Kubernetes pod health for a stress run (used by run_stress.sh --oc-namespace).

    oc_report.py <result_dir> <run_start_utc_iso>

Reads, from <result_dir>/openshift/: pods-before.json, pods-after.json (oc get pods -o json),
events.json (oc get events -o json) and pods-top.csv (time,pod,cpu,mem from oc adm top pods).
Prints: restarts and OOMKills during the run, pods created/removed (scaling, replacements),
peak CPU/memory per pod against its limits, and warning events during the run.
"""
import csv
import json
import os
import sys
from collections import Counter, defaultdict


def load(path):
    try:
        with open(path) as f:
            return json.load(f).get("items", [])
    except (OSError, ValueError):
        return []


def cpu_m(v):
    """'250m' -> 250, '2' -> 2000 (millicores)."""
    if not v:
        return None
    v = str(v)
    if v.endswith("n"):
        return float(v[:-1]) / 1e6
    if v.endswith("u"):
        return float(v[:-1]) / 1e3
    if v.endswith("m"):
        return float(v[:-1])
    return float(v) * 1000


UNITS = {"Ki": 2**10, "Mi": 2**20, "Gi": 2**30, "Ti": 2**40, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}


def mem_b(v):
    """'512Mi' -> bytes."""
    if not v:
        return None
    v = str(v)
    for u in sorted(UNITS, key=len, reverse=True):
        if v.endswith(u):
            return float(v[: -len(u)]) * UNITS[u]
    return float(v)


def pod_info(p):
    statuses = p.get("status", {}).get("containerStatuses", []) or []
    restarts = sum(c.get("restartCount", 0) for c in statuses)
    reasons = [((c.get("lastState") or {}).get("terminated") or {}).get("reason") for c in statuses]
    lim_cpu = lim_mem = 0
    has_cpu = has_mem = True
    for c in p.get("spec", {}).get("containers", []):
        lim = (c.get("resources") or {}).get("limits") or {}
        if "cpu" in lim:
            lim_cpu += cpu_m(lim["cpu"])
        else:
            has_cpu = False
        if "memory" in lim:
            lim_mem += mem_b(lim["memory"])
        else:
            has_mem = False
    return {"restarts": restarts, "reasons": [r for r in reasons if r],
            "phase": p.get("status", {}).get("phase"),
            "lim_cpu": lim_cpu if has_cpu else None, "lim_mem": lim_mem if has_mem else None}


def main():
    res, start = sys.argv[1], sys.argv[2]
    d = os.path.join(res, "openshift")
    before = {p["metadata"]["name"]: pod_info(p) for p in load(os.path.join(d, "pods-before.json"))}
    after = {p["metadata"]["name"]: pod_info(p) for p in load(os.path.join(d, "pods-after.json"))}
    if not before and not after:
        print("no pod snapshots (oc not logged in or no access to the namespace?)")
        return

    alerts = 0
    print("Restarts during the run:")
    found = False
    for name, a in sorted(after.items()):
        delta = a["restarts"] - before.get(name, {"restarts": 0})["restarts"]
        if delta > 0 or (name not in before and a["restarts"] > 0):
            found = True
            alerts += 1
            why = ", ".join(a["reasons"]) or "?"
            print(f"  ! {name}: +{delta if name in before else a['restarts']} (last termination: {why})")
    if not found:
        print("  none")

    new = sorted(set(after) - set(before))
    gone = sorted(set(before) - set(after))
    print(f"Pods created during the run: {', '.join(new) if new else 'none'}")
    print(f"Pods removed during the run: {', '.join(gone) if gone else 'none'}")
    not_ready = [n for n, a in after.items() if a["phase"] not in ("Running", "Succeeded")]
    if not_ready:
        alerts += 1
        print(f"  ! pods not Running at the end: {', '.join(sorted(not_ready))}")

    peak = defaultdict(lambda: [0.0, 0.0])
    try:
        with open(os.path.join(d, "pods-top.csv")) as f:
            for r in csv.DictReader(f):
                c, m = cpu_m(r["cpu"]), mem_b(r["mem"])
                pk = peak[r["pod"]]
                pk[0] = max(pk[0], c or 0)
                pk[1] = max(pk[1], m or 0)
    except (OSError, ValueError, KeyError):
        pass
    if peak:
        print("\nPeak usage (oc adm top, every 5 s; '!' = 90% of limit or more):")
        print(f"  {'pod':48} {'cpu m':>7} {'% lim':>6} {'mem MiB':>8} {'% lim':>6}")
        for name, (c, m) in sorted(peak.items(), key=lambda kv: -kv[1][0]):
            info = after.get(name) or before.get(name) or {}
            pc = f"{100 * c / info['lim_cpu']:.0f}" if info.get("lim_cpu") else "-"
            pm = f"{100 * m / info['lim_mem']:.0f}" if info.get("lim_mem") else "-"
            hot = any(x != "-" and float(x) >= 90 for x in (pc, pm))
            alerts += hot
            print(f"{'!' if hot else ' '} {name[:48]:48} {c:>7.0f} {pc:>6} {m / 2**20:>8.0f} {pm:>6}")
        print("  (CPU near its limit means throttling: slow without reaching 100% of a node core)")
    else:
        print("\nno oc adm top samples (metrics API unavailable?)")

    evs = []
    for e in load(os.path.join(d, "events.json")):
        ts = e.get("lastTimestamp") or e.get("eventTime") or (e.get("metadata") or {}).get("creationTimestamp") or ""
        if e.get("type") == "Warning" and ts[:19] >= start[:19]:
            evs.append((ts, e.get("reason"), (e.get("involvedObject") or {}).get("name"), (e.get("message") or "")[:120]))
    print("\nWarning events during the run:")
    if evs:
        alerts += 1
        for reason, n in Counter(r for _, r, _, _ in evs).most_common():
            print(f"  {reason}: {n}")
        for ts, reason, obj, msg in sorted(evs)[-10:]:
            print(f"    {ts} {reason} {obj}: {msg}")
    else:
        print("  none")
    print(f"\n[openshift] {'ATTENTION: ' + str(alerts) + ' finding(s) above' if alerts else 'no restarts, OOMKills, hot pods or warnings'}")


if __name__ == "__main__":
    main()
