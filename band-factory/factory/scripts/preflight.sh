#!/usr/bin/env bash
# Preflight before dispatching any work. Run inside WSL2 on Windows.
# Usage: ./preflight.sh [path-to-tlv-buildathon-2026]
KICKOFF="${1:-$HOME/band/tlv-buildathon-2026}"
fail=0
ok()   { printf '  [ok]   %s\n' "$*"; }
bad()  { printf '  [FAIL] %s\n' "$*"; fail=1; }
warn() { printf '  [warn] %s\n' "$*"; }

echo "== Tools"
command -v git >/dev/null && ok "git $(git --version | awk '{print $3}')" || bad "git missing"
git config --global user.name >/dev/null && git config --global user.email >/dev/null \
  && ok "git identity set" || bad "git user.name / user.email not set"
if command -v docker >/dev/null && docker info >/dev/null 2>&1; then ok "docker daemon reachable"; else bad "docker missing or daemon not running"; fi
PY=$(command -v python3.12 || command -v python3.13 || command -v python3)
if "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)' 2>/dev/null; then
  ok "python $("$PY" -V 2>&1 | awk '{print $2}') ($PY) satisfies harness >=3.12"
else bad "harness needs Python 3.12+ (found $("$PY" -V 2>&1))"; fi

echo "== Platform"
if grep -qi microsoft /proc/version 2>/dev/null; then ok "running inside WSL2"
elif [[ "$(uname -s)" == MINGW* || "$(uname -s)" == CYGWIN* ]]; then bad "on Windows: run inside WSL2 per the participant guide"
else ok "$(uname -s)"; fi

echo "== Kickoff checkout"
if [[ -d "$KICKOFF/harness" ]]; then
  ok "kickoff at $KICKOFF"
  [[ -x "$KICKOFF/.venv/bin/python" ]] && "$KICKOFF/.venv/bin/python" -m harness --help >/dev/null 2>&1 \
    && ok "harness runs from .venv" || warn "harness venv not ready: see participant guide setup"
else warn "kickoff checkout not found at $KICKOFF"; fi

echo "== Separate locations"
for d in "$HOME/band/factory" "$HOME/band/band-work/result" "$HOME/band/eln-foundry"; do
  [[ -d "$d" ]] && ok "$d" || warn "$d not created yet (scripts/setup-layout.sh)"
done

echo "== Model credentials (presence only, values never printed)"
[[ -f "$HOME/.cognee.env" ]] && grep -q '^LLM_API_KEY=.\+' "$HOME/.cognee.env" && ! grep -q 'replace-me' "$HOME/.cognee.env" \
  && ok "~/.cognee.env has LLM_API_KEY" || bad "~/.cognee.env missing or LLM_API_KEY unset"
for v in ANTHROPIC_API_KEY OPENAI_API_KEY; do [[ -n "${!v:-}" ]] && ok "$v set in env"; done
command -v claude >/dev/null && ok "Claude Code CLI present" || warn "claude CLI not on PATH"
command -v codex  >/dev/null && ok "Codex CLI present" || true

echo "== BAND Desktop"
warn "manual: open BAND Desktop, confirm sign-in and that 4 seat identities can be created"

echo "== Secrets never in repos"
for d in "$HOME/band/factory" "$HOME/band/band-work/result" "$HOME/band/eln-foundry"; do
  [[ -d "$d" ]] || continue
  if grep -rIlE '(sk-ant-|sk-[A-Za-z0-9]{20,}|LLM_API_KEY=[^r])' "$d" --exclude-dir=.git 2>/dev/null | grep -q .; then
    bad "possible secret under $d"; else ok "no key patterns under $d"; fi
done

echo; [[ $fail == 0 ]] && echo "PREFLIGHT PASS" || echo "PREFLIGHT FAIL"; exit $fail
