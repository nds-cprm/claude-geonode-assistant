#!/usr/bin/env bash
# Run a GeoNode stress scenario with Locust (headless) and sample the containers while it runs.
# Run it in YOUR terminal, on the machine where the GeoNode compose stack runs.
#
#   bash run_stress.sh <scenario> <profile> [--stats] [--runtime docker|podman] [--oc-namespace NS]
#                      [--users N] [--out DIR] [--yes] [--allow-remote]
#
#   scenario: api | ogc | web | upload | mixed (api+ogc+web) | all (mixed + upload)
#   profile:  smoke (1 min) | load (~11 min) | stress (step ramp until failure, <=20 min)
#             | spike (~9 min) | soak (3 h)
#
# Environment: GEONODE_URL (default http://localhost), GEONODE_TOKEN or GEONODE_USER/GEONODE_PASSWORD.
# Scenarios upload/all WRITE to the instance (tiny GeoJSON datasets titled stress-test-*, deleted after);
# they ask first unless --yes. Targets other than localhost/127.0.0.1/*.localhost/*.test are refused
# unless --allow-remote: never stress a server you do not own or without its operators knowing.
#
# Output: <out>/<scenario>-<profile>-<timestamp>/  report.html, stats*.csv, locust.log,
#         containers.csv (CPU/memory of running containers every 5 s, with --stats), summary.txt
#         openshift/ (with --oc-namespace, for stacks on OpenShift/Kubernetes; needs "oc login" and the
#         "view" role on NS): oc adm top pods every 5 s, pod snapshots before/after, warning events;
#         summary.txt then lists restarts, OOMKills, new/removed pods, peak CPU/memory vs limits
set -u

die() { echo "ERROR: $*" >&2; exit 2; }
usage() { sed -n 2,22p "$0"; exit 2; }

[ $# -ge 2 ] || usage
SCENARIO=$1 PROFILE=$2; shift 2
STATS=0 OCNS="" RUNTIME="" USERS="" OUT="$HOME/geonode-src/stress-results" YES=0 REMOTE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --stats) STATS=1; shift;;
    --oc-namespace) OCNS="$2"; shift 2;;
    --runtime) RUNTIME="$2"; shift 2;;
    --users) USERS="$2"; shift 2;;
    --out) OUT="$2"; shift 2;;
    --yes) YES=1; shift;;
    --allow-remote) REMOTE=1; shift;;
    *) usage;;
  esac
done

case "$SCENARIO" in
  api) CLASSES="ApiReader";; ogc) CLASSES="OgcClient";; web) CLASSES="WebBrowser";;
  upload) CLASSES="UploadUser";; mixed) CLASSES="ApiReader OgcClient WebBrowser";;
  all) CLASSES="ApiReader OgcClient WebBrowser UploadUser";;
  *) die "unknown scenario: $SCENARIO";;
esac
case "$PROFILE" in smoke|load|stress|spike|soak) ;; *) die "unknown profile: $PROFILE";; esac

HERE=$(cd "$(dirname "$0")" && pwd)
LOCUSTFILE="$HERE/locustfile.py"
command -v locust >/dev/null || die "locust not found: python3 -m pip install -r $HERE/requirements.txt (a venv is fine)"

export GEONODE_URL="${GEONODE_URL:-http://localhost}"
GEONODE_URL="${GEONODE_URL%/}"
HOSTPART=$(echo "$GEONODE_URL" | sed -E 's#^[a-z]+://##; s#[/:].*$##')
case "$HOSTPART" in
  localhost|127.0.0.1|*.localhost|*.test) ;;
  *) [ "$REMOTE" -eq 1 ] || die "$HOSTPART is not a local host. Stress only servers you operate; pass --allow-remote to confirm.";;
esac
[ -n "${GEONODE_TOKEN:-}${GEONODE_USER:-}" ] || echo "WARN: no GEONODE_TOKEN/GEONODE_USER: discovery and API run anonymously (public data only)"

if [ "$SCENARIO" = upload ] || [ "$SCENARIO" = all ]; then
  if [ "$YES" -ne 1 ]; then
    printf "This scenario UPLOADS small test datasets to %s (titles stress-test-*) and deletes them. Continue? [y/N] " "$GEONODE_URL"
    read -r a; [ "$a" = y ] || [ "$a" = Y ] || die "aborted"
  fi
  export STRESS_WRITE=1
fi

if [ -n "$OCNS" ]; then
  command -v oc >/dev/null || die "oc not found (OpenShift CLI)"
  oc get pods -n "$OCNS" >/dev/null 2>&1 || die "cannot list pods in namespace $OCNS: run 'oc login' and check you have the view role there"
fi

# reachability
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$GEONODE_URL/api/v2/") || true
case "$code" in 200|401|403) ;; *) die "$GEONODE_URL/api/v2/ answered '$code': is the stack up?";; esac

TS=$(date +%Y%m%d-%H%M%S)
RES="$OUT/$SCENARIO-$PROFILE-$TS"
mkdir -p "$RES" || die "cannot create $RES"

# container sampler
SAMPLER=""
if [ "$STATS" -eq 1 ]; then
  ENGINE="${RUNTIME:-$(command -v docker >/dev/null && echo docker || echo podman)}"
  if command -v "$ENGINE" >/dev/null; then
    echo "time,container,cpu,mem,net,block" > "$RES/containers.csv"
    (
      while :; do
        now=$(date +%H:%M:%S)
        "$ENGINE" stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}},{{.NetIO}},{{.BlockIO}}' 2>/dev/null \
          | sed "s/^/$now,/" >> "$RES/containers.csv"
        sleep 5
      done
    ) &
    SAMPLER=$!
  else
    echo "WARN: $ENGINE not found, containers not sampled"
  fi
fi

# OpenShift sampler: pod CPU/memory every 5 s plus snapshots before/after the run
OCSAMPLER=""
START_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)
if [ -n "$OCNS" ]; then
  OCD="$RES/openshift"; mkdir -p "$OCD"
  oc get pods -n "$OCNS" -o json > "$OCD/pods-before.json" 2>/dev/null
  echo "time,pod,cpu,mem" > "$OCD/pods-top.csv"
  (
    warned=0
    while :; do
      now=$(date +%H:%M:%S)
      if out=$(oc adm top pods -n "$OCNS" --no-headers 2>&1); then
        echo "$out" | awk -v t="$now" 'NF>=3 {print t","$1","$2","$3}' >> "$OCD/pods-top.csv"
      elif [ "$warned" -eq 0 ]; then
        echo "WARN: oc adm top pods failed (metrics API?): $out" | tee -a "$OCD/sampler.log" >&2; warned=1
      fi
      sleep 5
    done
  ) &
  OCSAMPLER=$!
fi
trap '[ -n "$SAMPLER" ] && kill "$SAMPLER" 2>/dev/null; [ -n "$OCSAMPLER" ] && kill "$OCSAMPLER" 2>/dev/null' EXIT

export STRESS_PROFILE="$PROFILE"
[ -n "$USERS" ] && export STRESS_PEAK_USERS="$USERS"

echo "== $SCENARIO / $PROFILE against $GEONODE_URL -> $RES"
# shellcheck disable=SC2086
locust -f "$LOCUSTFILE" --headless --host "$GEONODE_URL" $CLASSES \
  --csv "$RES/stats" --csv-full-history --html "$RES/report.html" \
  --logfile "$RES/locust.log" --loglevel INFO --stop-timeout 60 --only-summary 2>&1 | tee "$RES/console.txt"
RC=${PIPESTATUS[0]}
if [ -n "$OCNS" ]; then
  [ -n "$OCSAMPLER" ] && kill "$OCSAMPLER" 2>/dev/null; OCSAMPLER=""
  oc get pods -n "$OCNS" -o json > "$OCD/pods-after.json" 2>/dev/null
  oc get events -n "$OCNS" -o json > "$OCD/events.json" 2>/dev/null
fi

{
  echo "scenario=$SCENARIO profile=$PROFILE url=$GEONODE_URL peak_users=${USERS:-default} exit=$RC"
  grep -E '^\[stress\]' "$RES/console.txt"
  echo
  echo "Top endpoints by p95 (ms):"
  python3 - "$RES/stats_stats.csv" <<'PY'
import csv, sys
rows = [r for r in csv.DictReader(open(sys.argv[1])) if r["Name"] != "Aggregated"]
rows.sort(key=lambda r: float(r.get("95%") or 0), reverse=True)
print(f"{'endpoint':45} {'reqs':>7} {'fail':>6} {'p50':>7} {'p95':>7} {'p99':>7} {'rps':>7}")
for r in rows[:15]:
    print(f"{r['Type'][:5]+' '+r['Name'][:39]:45} {r['Request Count']:>7} {r['Failure Count']:>6} "
          f"{r['50%']:>7} {r['95%']:>7} {r['99%']:>7} {float(r['Requests/s']):>7.1f}")
PY
  if [ -n "$OCNS" ]; then
    echo; echo "OpenShift namespace $OCNS (run started $START_UTC):"
    python3 "$HERE/oc_report.py" "$RES" "$START_UTC"
  fi
} > "$RES/summary.txt" 2>&1
cat "$RES/summary.txt"
echo "Results: $RES (open report.html)"
exit "$RC"
