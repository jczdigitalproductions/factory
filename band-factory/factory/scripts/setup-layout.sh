#!/usr/bin/env bash
# Create the separate locations the brief asks for:
#   kickoff checkout | factory config | Dispatch results | ELN Foundry
set -euo pipefail
ROOT="${1:-$HOME/band}"
mkdir -p "$ROOT"
cd "$ROOT"

[[ -d tlv-buildathon-2026 ]] || git clone https://github.com/band-ai/tlv-buildathon-2026.git
mkdir -p factory band-work/checks

# Factory config lives in its own repo (mandates, templates, scripts, FACTORY.md)
SRC="$(cd "$(dirname "$0")/.." && pwd)"
if [[ ! -d factory/.git ]]; then
  cp -r "$SRC"/. factory/
  git -C factory init -b main -q && git -C factory add -A && git -C factory commit -qm "factory config"
fi

# Fresh Dispatch result repo (delete and re-run for the submitted run)
if [[ ! -d band-work/result/.git ]]; then
  git init -b main -q band-work/result
  git -C band-work/result commit --allow-empty -qm "empty result repository"
fi

# Separate ELN Foundry repo
if [[ ! -d eln-foundry/.git ]]; then
  git init -b main -q eln-foundry
  git -C eln-foundry commit --allow-empty -qm "empty ELN Foundry repository"
fi

cat <<EOF
Layout ready under $ROOT
  kickoff:   $ROOT/tlv-buildathon-2026
  factory:   $ROOT/factory
  dispatch:  $ROOT/band-work/result     (give seats this absolute path)
  checks:    $ROOT/band-work/checks
  eln:       $ROOT/eln-foundry
EOF
