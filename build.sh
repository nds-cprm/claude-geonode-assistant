#!/usr/bin/env bash
# Gera o zip de cada plugin deste repositório em dist/<nome>-<versão>.zip.
# Nome e versão vêm de <plugin>/.claude-plugin/plugin.json.
#
# Uso: ./build.sh            # todos os plugins
#      ./build.sh <plugin>   # só um (nome do diretório)
set -euo pipefail
cd "$(dirname "$0")"
command -v zip >/dev/null || { echo "zip não encontrado" >&2; exit 2; }
mkdir -p dist

build() {
  local dir="${1%/}" manifest="${1%/}/.claude-plugin/plugin.json" name version out
  [ -f "$manifest" ] || { echo "sem $manifest" >&2; return 1; }
  read -r name version < <(python3 -c 'import json,sys; m=json.load(open(sys.argv[1])); print(m["name"], m["version"])' "$manifest")
  out="$PWD/dist/$name-$version.zip"
  rm -f "$out"
  (cd "$dir" && zip -qr "$out" . -x '*/__pycache__/*' '*.pyc' '.DS_Store' '*/.DS_Store' '*.swp')
  echo "$out ($(unzip -l "$out" | tail -1 | awk '{print $2}') arquivos)"
}

if [ $# -gt 0 ]; then
  build "$1"
else
  found=0
  for m in */.claude-plugin/plugin.json; do
    [ -f "$m" ] || continue
    build "${m%%/.claude-plugin/plugin.json}"; found=1
  done
  [ "$found" -eq 1 ] || { echo "nenhum plugin encontrado" >&2; exit 1; }
fi
