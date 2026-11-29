#!/usr/bin/env bash
# Start one shared HTTP Cognee MCP server for all seats.
#   ./start-cognee.sh                 -> container "cognee",       port 8765 (Dispatch run)
#   ./start-cognee.sh eln 8766        -> container "cognee-eln",   port 8766 (ELN Foundry, separate store)
#   ./start-cognee.sh smoke 8799      -> disposable instance for the smoke test
# Each start uses --rm with no volume, so memory begins empty.
set -euo pipefail
NAME_SUFFIX="${1:-}"
PORT="${2:-8765}"
NAME="cognee${NAME_SUFFIX:+-$NAME_SUFFIX}"
ENV_FILE="${COGNEE_ENV_FILE:-$HOME/.cognee.env}"

[[ -f "$ENV_FILE" ]] || { echo "missing $ENV_FILE (see cognee.env.example)"; exit 1; }
grep -q '^COGNEE_MCP_AGENT_SCOPED=false' "$ENV_FILE" || { echo "$ENV_FILE must set COGNEE_MCP_AGENT_SCOPED=false"; exit 1; }

if docker ps -a --format '{{.Names}}' | grep -qx "$NAME"; then
  echo "removing existing $NAME so memory starts empty"; docker rm -f "$NAME" >/dev/null
fi

docker run --rm -d --name "$NAME" \
  -e TRANSPORT_MODE=http \
  --env-file "$ENV_FILE" \
  -p "$PORT:8000" \
  cognee/cognee-mcp:main

echo "waiting for http://localhost:$PORT/mcp ..."
for _ in $(seq 1 60); do
  if curl -s -o /dev/null -w '%{http_code}' "http://localhost:$PORT/mcp" | grep -qE '^(200|307|400|405|406)$'; then
    echo "up: http://localhost:$PORT/mcp"; exit 0
  fi
  sleep 2
done
echo "server did not answer; check: docker logs $NAME"; exit 1
