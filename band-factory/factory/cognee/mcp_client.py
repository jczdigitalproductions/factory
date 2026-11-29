"""Minimal stdlib-only MCP (streamable HTTP) client used by the smoke test and by ELN Foundry.

No third-party dependencies so it can run in any seat runtime (host, WSL2, container).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class MCPError(RuntimeError):
    pass


class MCPClient:
    def __init__(self, url: str, timeout: float = 30.0):
        self.url = url
        self.timeout = timeout
        self.session_id: str | None = None
        self._id = 0

    # --- transport -------------------------------------------------------
    def _post(self, payload: dict, expect_reply: bool = True) -> Any:
        data = json.dumps(payload).encode()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
                if sid:
                    self.session_id = sid
                body = resp.read().decode("utf-8", "replace")
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:  # pragma: no cover - network dependent
            raise MCPError(f"HTTP {e.code}: {e.read()[:300]!r}") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise MCPError(f"unreachable: {e}") from e
        if not expect_reply or not body.strip():
            return None
        if "text/event-stream" in ctype:
            msgs = [json.loads(l[5:].strip()) for l in body.splitlines() if l.startswith("data:") and l[5:].strip()]
            for m in msgs:
                if m.get("id") == payload.get("id"):
                    return self._unwrap(m)
            raise MCPError(f"no matching SSE reply in: {body[:300]}")
        return self._unwrap(json.loads(body))

    @staticmethod
    def _unwrap(msg: dict) -> Any:
        if "error" in msg:
            raise MCPError(str(msg["error"]))
        return msg.get("result")

    def _req(self, method: str, params: dict | None = None) -> Any:
        self._id += 1
        return self._post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}})

    # --- protocol --------------------------------------------------------
    def initialize(self) -> dict:
        res = self._req("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "band-factory", "version": "1.0"},
        })
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, expect_reply=False)
        return res

    def list_tools(self) -> list[str]:
        return [t["name"] for t in (self._req("tools/list") or {}).get("tools", [])]

    def call(self, name: str, **arguments) -> str:
        res = self._req("tools/call", {"name": name, "arguments": arguments}) or {}
        parts = [c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"]
        if res.get("isError"):
            raise MCPError("tool error: " + " ".join(parts))
        return "\n".join(parts)
