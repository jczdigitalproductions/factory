"""Smoke-test shared Cognee memory: write from one seat, retrieve from another.

Run against a DISPOSABLE instance (./start-cognee.sh smoke 8799), never the submission store.

Two-runtime test (the real one):
  seat A runtime:  python smoke_test.py write --url http://localhost:8799/mcp --token T123
  seat B runtime:  python smoke_test.py read  --url http://localhost:8799/mcp --token T123

Single-host shortcut:
  python smoke_test.py both --url http://localhost:8799/mcp
"""
from __future__ import annotations

import argparse
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from mcp_client import MCPClient, MCPError  # noqa: E402


def write(url: str, token: str) -> None:
    c = MCPClient(url, timeout=120)
    c.initialize()
    tools = c.list_tools()
    print("tools:", ", ".join(tools))
    record = (f"[task] smoke-test [kind] decision [what] shared memory token {token} "
              f"[why] verify cross-seat retrieval [ref] none [seat] smoke-writer")
    print(c.call("cognify", data=record))
    # cognify runs in the background on cognee-mcp; poll status if the tool exists
    if "cognify_status" in tools:
        for _ in range(60):
            s = c.call("cognify_status")
            if "COMPLETED" in s.upper() or "COMPLETE" in s.upper():
                break
            time.sleep(5)
    print("wrote token", token)


def read(url: str, token: str, tries: int = 24) -> bool:
    c = MCPClient(url, timeout=120)  # new session = a different seat
    c.initialize()
    for i in range(tries):
        try:
            out = c.call("search", search_query=f"shared memory token {token}", search_type="CHUNKS")
        except MCPError as e:
            out = str(e)
        if token in out:
            print(f"PASS: token {token} retrieved by a second session (attempt {i + 1})")
            return True
        time.sleep(5)
    print(f"FAIL: token {token} not retrieved; last response:\n{out[:500]}")
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["write", "read", "both"])
    ap.add_argument("--url", default="http://localhost:8799/mcp")
    ap.add_argument("--token", default=None)
    a = ap.parse_args()
    token = a.token or uuid.uuid4().hex[:12]
    try:
        if a.mode in ("write", "both"):
            write(a.url, token)
        if a.mode in ("read", "both"):
            return 0 if read(a.url, token) else 1
    except MCPError as e:
        print("FAIL:", e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
