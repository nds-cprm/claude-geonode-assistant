#!/usr/bin/env bash
# Detect the container runtime, compose command and project type (GeoNode core or geonode-project).
# Run from the repository/project root.
# Usage: detect-runtime.sh [docker|podman]   (optional preference)
# Prints KEY=VALUE lines; read-only, changes nothing on the system.

pref="${1:-}"

has() { command -v "$1" >/dev/null 2>&1; }

docker_compose=""
podman_compose=""

if has docker; then
  if docker compose version >/dev/null 2>&1; then
    docker_compose="docker compose"
  elif has docker-compose; then
    docker_compose="docker-compose"
  fi
  # docker may be the podman-docker shim
  if docker --version 2>/dev/null | grep -qi podman; then
    echo "DOCKER_IS_PODMAN_SHIM=yes"
  fi
fi

if has podman; then
  echo "PODMAN_VERSION=$(podman version --format '{{.Client.Version}}' 2>/dev/null)"
  if podman compose version >/dev/null 2>&1; then
    podman_compose="podman compose"
  elif has podman-compose; then
    podman_compose="podman-compose"
  fi
  rootless=$(podman info --format '{{.Host.Security.Rootless}}' 2>/dev/null)
  echo "PODMAN_ROOTLESS=${rootless:-unknown}"
  sock="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/podman/podman.sock"
  [ -S "$sock" ] && echo "PODMAN_SOCKET=$sock" || echo "PODMAN_SOCKET=inactive"
  echo "UNPRIVILEGED_PORT_START=$(cat /proc/sys/net/ipv4/ip_unprivileged_port_start 2>/dev/null || echo unknown)"
fi

if has getenforce; then
  echo "SELINUX=$(getenforce 2>/dev/null)"
else
  echo "SELINUX=absent"
fi

case "$pref" in
  docker) compose="$docker_compose" ;;
  podman) compose="$podman_compose" ;;
  *)      compose="${docker_compose:-$podman_compose}" ;;
esac

echo "DOCKER_COMPOSE=${docker_compose:-none}"
echo "PODMAN_COMPOSE=${podman_compose:-none}"
echo "COMPOSE_CMD=${compose:-none}"

# Project type: GeoNode core checkout vs project generated from geonode-project
if [ -f geonode/settings.py ] && [ -f geonode/__init__.py ]; then
  ptype="geonode-core"
elif ls src/*/settings.py >/dev/null 2>&1 || { [ -f manage.py ] && ls */settings.py >/dev/null 2>&1; } || ls src/manage.py >/dev/null 2>&1; then
  ptype="geonode-project"
else
  ptype="unknown"
fi
echo "PROJECT_TYPE=$ptype"
if [ "$ptype" = "geonode-core" ] && command -v git >/dev/null 2>&1; then
  echo "GIT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)"
  echo "GIT_COMMIT=$(git rev-parse --short HEAD 2>/dev/null)"
fi

shopt -s nullglob
cf=( docker-compose*.yml docker-compose*.yaml compose*.yml compose*.yaml )
ef=(); for f in .env .env.* .env_*; do [ -f "$f" ] && ef+=("$f"); done
shopt -u nullglob
echo "COMPOSE_FILES_FOUND=${cf[*]:-none}"
echo "ENV_FILES_FOUND=${ef[*]:-none}"
[ -f .env ] && echo "ENV_FILE=present" || echo "ENV_FILE=missing"

[ -z "$compose" ] && { echo "ERROR=no compose command found for preference '${pref:-any}'"; exit 1; }
exit 0
