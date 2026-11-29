#!/usr/bin/env bash
# Register the shared Cognee MCP endpoint at USER scope in each harness a seat uses.
# User scope avoids writing .mcp.json into any repository.
# Run this inside each seat's runtime (host, WSL2, or container).
set -euo pipefail
URL="${1:-http://localhost:8765/mcp}"

if command -v claude >/dev/null; then
  claude mcp remove cognee -s user >/dev/null 2>&1 || true
  claude mcp add --scope user --transport http cognee "$URL" && echo "Claude Code -> $URL"
fi
if command -v codex >/dev/null; then
  codex mcp remove cognee >/dev/null 2>&1 || true
  codex mcp add cognee --url "$URL" && echo "Codex -> $URL"
fi

# Reachability from THIS runtime (matters for WSL2/containers where localhost may differ).
code=$(curl -s -o /dev/null -w '%{http_code}' "$URL" || echo 000)
echo "HTTP $code from $(uname -n) to $URL"
[[ "$code" != "000" ]] || { echo "unreachable from this runtime; on WSL2/containers try host.docker.internal or the Windows host IP"; exit 1; }
