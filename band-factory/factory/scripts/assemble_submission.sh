#!/usr/bin/env bash
# Assemble and check the Dispatch submission repository after the stages are final.
#   ./assemble_submission.sh ~/band/band-work/result ~/band/tlv-buildathon-2026
set -euo pipefail
RESULT="${1:?result repo path}"
KICKOFF="${2:-$HOME/band/tlv-buildathon-2026}"
FACTORY="$(cd "$(dirname "$0")/.." && pwd)"
PY="$KICKOFF/.venv/bin/python"

echo "== copy generic mandates + FACTORY.md"
mkdir -p "$RESULT/mandates"
cp "$FACTORY"/mandates/*.md "$RESULT/mandates/"
cp "$FACTORY/FACTORY.md" "$RESULT/FACTORY.md"
[[ -f "$RESULT/README.md" ]] || cp "$FACTORY/../dispatch/README.submission.md" "$RESULT/README.md"

echo "== mandate lint (strict: headers must be filled)"
python3 "$FACTORY/scripts/lint_mandates.py" "$RESULT/mandates" --strict

echo "== required files"
miss=0
for f in README.md FACTORY.md usage.json stage-1/Dockerfile stage-1/RUN.md; do
  [[ -e "$RESULT/$f" ]] || { echo "  missing $f"; miss=1; }
done
ls "$RESULT"/room*.json >/dev/null 2>&1 || { echo "  missing room.json (Download full session)"; miss=1; }
for s in "$RESULT"/stage-*; do
  [[ -d "$s" ]] || continue
  [[ -e "$s/.git" ]] && { echo "  $s contains .git"; miss=1; }
  find "$s" -type l | grep -q . && { echo "  $s contains symlinks"; miss=1; }
  [[ -f "$s/.gitmodules" ]] && { echo "  $s has submodules"; miss=1; }
done
[[ $miss == 0 ]] && echo "  ok"

echo "== secrets / private content (room.json included)"
python3 "$FACTORY/scripts/scan_secrets.py" "$RESULT"

echo "== offline harness check"
( cd "$KICKOFF" && "$PY" -m harness check "$RESULT" --track dispatch )

echo "== isolated-mode check of every stage from a FRESH clone"
CLONE="$(mktemp -d)/result"
git clone -q "$RESULT" "$CLONE"
OUT="$(dirname "$RESULT")/checks/final-$(date +%Y%m%d-%H%M%S)"
( cd "$KICKOFF" && "$PY" -m harness run --track dispatch --repo "$CLONE" --all --mode isolated --out "$OUT" )
echo "results in $OUT"
