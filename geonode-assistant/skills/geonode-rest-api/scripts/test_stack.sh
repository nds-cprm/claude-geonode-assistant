#!/usr/bin/env bash
# End-to-end test of a local GeoNode compose stack (GeoNode core checkout or geonode-project)
# through the REST API v2. Run it in YOUR terminal, on the machine where Docker/Podman runs.
#
#   bash test_stack.sh <stack_dir> [--runtime docker|podman] [--out DIR] [--no-up] [--yes]
#
# What it does
#   1. detects the compose command, creates .env with create-envfile.py if missing (random passwords)
#   2. starts the stack (compose up -d) and waits until SITEURL answers
#   3. read tests: resources, resource types, users (auth), facets
#   4. write tests on a throw-away dataset it creates itself (asks first unless --yes):
#      upload a 1-point GeoJSON, read and re-apply its permissions, delete it
#   5. writes log + summary to <out>/<stack>-<timestamp>/ ; passwords and tokens are never printed
# It never runs "down -v" and never touches other resources. Stop the stack yourself with:
#   <compose> down        (keeps the data volumes)
set -u

die() { echo "ERROR: $*" >&2; exit 1; }
usage() { sed -n 2,15p "$0"; exit 1; }

[ $# -ge 1 ] || usage
STACK=$(cd "$1" 2>/dev/null && pwd) || die "stack dir not found: $1"
shift
RUNTIME="" OUT="$HOME/geonode-src/test-results" DO_UP=1 ASSUME_YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --runtime) RUNTIME="$2"; shift 2;;
    --out) OUT="$2"; shift 2;;
    --no-up) DO_UP=0; shift;;
    --yes) ASSUME_YES=1; shift;;
    *) usage;;
  esac
done

HERE=$(cd "$(dirname "$0")" && pwd)
API="$HERE/geonode_api.py"
DETECT="$HERE/../../geonode-compose/scripts/detect-runtime.sh"
[ -f "$API" ] || die "geonode_api.py not found next to this script"
command -v python3 >/dev/null || die "python3 is required"
command -v curl >/dev/null || die "curl is required"

NAME=$(basename "$STACK")
TS=$(date +%Y%m%d-%H%M%S)
RES="$OUT/$NAME-$TS"
mkdir -p "$RES" || die "cannot create $RES"
LOG="$RES/test.log"; SUMMARY="$RES/summary.txt"
: > "$SUMMARY"
exec > >(tee -a "$LOG") 2>&1

PASS=0; FAIL=0
ok()   { echo "PASS  $*" | tee -a "$SUMMARY"; PASS=$((PASS+1)); }
bad()  { echo "FAIL  $*" | tee -a "$SUMMARY"; FAIL=$((FAIL+1)); }
step() { echo; echo "=== $*"; }
jget() { python3 -c "import json,sys
d=json.load(sys.stdin)
for k in sys.argv[1].split('.'):
    d = d[int(k)] if isinstance(d, list) else (d or {}).get(k)
print('' if d is None else d)" "$1"; }

cd "$STACK" || die "cannot cd to $STACK"
echo "Stack: $STACK"; echo "Results: $RES"; echo "Host: $(uname -sm)"

step "1. Runtime and environment"
if [ -f "$DETECT" ]; then bash "$DETECT" $RUNTIME | tee "$RES/runtime.txt"; fi
COMPOSE=$(grep '^COMPOSE_CMD=' "$RES/runtime.txt" 2>/dev/null | cut -d= -f2-)
if [ -z "$COMPOSE" ] || [ "$COMPOSE" = "none" ]; then
  if docker compose version >/dev/null 2>&1; then COMPOSE="docker compose"
  elif podman compose version >/dev/null 2>&1; then COMPOSE="podman compose"
  else die "no compose command found (docker compose / podman compose)"; fi
fi
echo "Compose command: $COMPOSE"
if [ ! -f .env ]; then
  [ -f create-envfile.py ] || die ".env missing and no create-envfile.py in $STACK"
  echo "Creating .env with create-envfile.py (hostname localhost, random passwords)..."
  python3 create-envfile.py --noinput --hostname localhost >/dev/null || die "create-envfile.py failed"
fi
envval() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//'; }
SITEURL=$(envval SITEURL); SITEURL=${SITEURL%/}
[ -n "$SITEURL" ] || die "SITEURL not set in .env"
echo "SITEURL: $SITEURL  COMPOSE_PROJECT_NAME: $(envval COMPOSE_PROJECT_NAME)"
export GEONODE_URL="$SITEURL"
export GEONODE_USER="$(envval ADMIN_USERNAME)"
export GEONODE_PASSWORD="$(envval ADMIN_PASSWORD)"
unset GEONODE_TOKEN
[ -n "$GEONODE_USER" ] && [ -n "$GEONODE_PASSWORD" ] || die "ADMIN_USERNAME/ADMIN_PASSWORD missing in .env"
ok "environment ready (admin user read from .env, password not shown)"

step "2. Start the stack"
if [ "$DO_UP" = 1 ]; then
  PORT=$(envval HTTP_PORT); PORT=${PORT:-80}
  if ! $COMPOSE ps --status running 2>/dev/null | grep -q nginx; then
    if (command -v lsof >/dev/null && lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1); then
      die "port $PORT is already in use (another GeoNode stack?). Stop it first, or change HTTP_PORT/SITEURL in .env"
    fi
  fi
  echo "$COMPOSE up -d  (first run builds/pulls images; this can take a while)"
  $COMPOSE up -d || { bad "compose up"; exit 1; }
fi
$COMPOSE ps | tee "$RES/ps.txt"
echo "Waiting for $SITEURL/api/v2/ ..."
T0=$(date +%s); CODE=000
while :; do
  CODE=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$SITEURL/api/v2/" || true)
  case "$CODE" in 200|301|302) break;; esac
  [ $(( $(date +%s) - T0 )) -gt 1500 ] && break
  sleep 10
done
if [ "$CODE" = 200 ] || [ "$CODE" = 301 ] || [ "$CODE" = 302 ]; then
  ok "API answers ($CODE) after $(( $(date +%s) - T0 ))s"
else
  bad "API not answering after 25 min (last HTTP $CODE); see django-logs.txt"
  $COMPOSE logs --tail 200 django > "$RES/django-logs.txt" 2>&1
  exit 1
fi

api() { python3 -I "$API" "$@"; }

step "3. Read tests"
if api get resources --param page_size=5 --fields pk,title,resource_type > "$RES/resources.json"; then
  ok "GET resources (total=$(jget data.total < "$RES/resources.json"))"; else bad "GET resources"; fi
if api get resources/resource_types > "$RES/resource_types.json"; then ok "GET resources/resource_types"; else bad "GET resources/resource_types"; fi
if api get users --param page_size=1 --fields pk,username > "$RES/users.json"; then ok "GET users (authenticated)"; else bad "GET users (check admin credentials)"; fi
if api get facets > "$RES/facets.json"; then ok "GET facets"; else bad "GET facets"; fi

step "4. Write tests on a throw-away dataset"
if [ "$ASSUME_YES" != 1 ]; then
  printf "This will UPLOAD a 1-point test dataset to %s, change nothing else, and DELETE it at the end. Continue? [y/N] " "$SITEURL"
  read -r ANSWER
  case "$ANSWER" in y|Y|s|S) ;; *) echo "Skipped write tests."; echo; cat "$SUMMARY"; exit 0;; esac
fi
TNAME="gn_assistant_test_$TS"
TFILE="$RES/$TNAME.geojson"
cat > "$TFILE" <<EOF
{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"name":"geonode-assistant test"},"geometry":{"type":"Point","coordinates":[-47.88,-15.79]}}]}
EOF
if api upload "$TFILE" --wait --yes > "$RES/upload.json" 2> "$RES/upload-progress.log"; then
  ST=$(jget data.request.status < "$RES/upload.json")
  [ "$ST" = finished ] && ok "upload GeoJSON (execution finished)" || bad "upload GeoJSON (status=$ST, see upload.json)"
else bad "upload GeoJSON (see upload.json)"; fi

PK=""
for i in 1 2 3 4 5 6; do
  api get resources --param "search=$TNAME" --param search_fields=title --fields pk,title > "$RES/find.json" 2>/dev/null
  PK=$(jget data.resources.0.pk < "$RES/find.json" 2>/dev/null)
  [ -n "$PK" ] && break; sleep 5
done
if [ -z "$PK" ]; then
  bad "find uploaded dataset by name ($TNAME); remove it manually if it exists"
else
  ok "uploaded dataset found (pk=$PK)"
  if api perms-get "$PK" > "$RES/perms-before.json"; then ok "GET permissions"; else bad "GET permissions"; fi
  python3 -c "import json;d=json.load(open('$RES/perms-before.json'))['data'];json.dump({k:d[k] for k in ('users','groups','organizations') if k in d},open('$RES/perms-spec.json','w'))"
  if api perms-set "$PK" "$RES/perms-spec.json" --wait --yes > "$RES/perms-set.json" 2>> "$RES/perms-progress.log"; then
    ok "PUT permissions (same spec re-applied, async)"; else bad "PUT permissions (see perms-set.json)"; fi
  if api request DELETE "resources/$PK/delete" --yes > "$RES/delete.json"; then
    EID=$(jget data.execution_id < "$RES/delete.json")
    [ -n "$EID" ] && api wait "$EID" > "$RES/delete-wait.json" 2>/dev/null
    sleep 3
    if api get "resources/$PK" > /dev/null 2>&1; then bad "DELETE resource (still exists)"; else ok "DELETE resource (pk=$PK gone)"; fi
  else bad "DELETE resource (see delete.json)"; fi
fi

echo; echo "=== Summary: $PASS passed, $FAIL failed"; cat "$SUMMARY"
echo "Results in $RES"
echo "Stack left running. Stop it with: (cd $STACK && $COMPOSE down)"
[ "$FAIL" = 0 ]
