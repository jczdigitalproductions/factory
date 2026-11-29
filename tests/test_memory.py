"""Cognee memory: unavailable fallback, hint use without value leakage, and a stub MCP server round-trip."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from conftest import FX, expected

from eln_foundry.memory import CogneeMemory, alias_record
from eln_foundry.pipeline import analyze


def test_unavailable_memory_keeps_extraction_usable(tmp_path):
    mem = CogneeMemory("http://127.0.0.1:9/mcp", outbox=tmp_path / "outbox.jsonl", timeout=1)
    t = expected("A-CC-001")
    rec = analyze(FX / t["file"], t["identifier"], memory=mem)
    assert rec.memory_status == "unavailable" and rec.eligible_for_sql
    bad = analyze(FX / "negative/A-CC-MEMORY.html", "01458XAD4", memory=mem)
    assert bad.memory_status == "unavailable"
    lines = (tmp_path / "outbox.jsonl").read_text().splitlines()
    assert lines and "[failure]" in json.loads(lines[0])["text"]


class FakeMemory:
    status = "available"

    def __init__(self, hints):
        self.hints, self.written = hints, []

    def recall_hints(self, issuer_key):
        return self.hints

    def remember(self, text):
        self.written.append(text)


def _relabelled(tmp_path):
    """A Kestrel note where the issuer renamed 'Trigger Value' to 'Principal Barrier'."""
    html = (FX / "reviewed/B-AC-001.html").read_text().replace("Trigger Value", "Principal Barrier")
    p = tmp_path / "relabelled.html"
    p.write_text(html)
    return p


def test_reviewed_alias_from_memory_is_used(tmp_path):
    p = _relabelled(tmp_path)
    t = expected("B-AC-001")
    without = analyze(p, t["identifier"])
    assert not without.eligible_for_sql                       # unknown label -> review
    mem = FakeMemory({"downside_barrier": ["Principal Barrier"]})
    rec = analyze(p, t["identifier"], memory=mem)
    assert rec.eligible_for_sql and rec.value("downside_barrier_pct") == 55.0
    assert "downside_barrier<-Principal Barrier" in rec.memory_hints_used
    # the value still comes from THIS note's text
    assert "Principal Barrier" in rec.fields["downside_barrier_pct"].evidence[0].excerpt


def test_memory_cannot_inject_values(tmp_path):
    # a hint naming a label that is not in the note changes nothing
    mem = FakeMemory({"downside_barrier": ["Totally Absent Label"]})
    t = expected("A-CC-001")
    rec = analyze(FX / t["file"], t["identifier"], memory=mem)
    assert rec.value("downside_barrier_pct") == 60.0 and not rec.memory_hints_used


# ---------------------------------------------------------------- stub MCP server (streamable HTTP, SSE replies)
class _Stub(BaseHTTPRequestHandler):
    store: list[str] = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "id" not in msg:
            self.send_response(202); self.end_headers(); return
        m = msg["method"]
        if m == "initialize":
            result = {"protocolVersion": "2025-03-26", "capabilities": {}, "serverInfo": {"name": "stub"}}
        elif m == "tools/list":
            result = {"tools": [{"name": "cognify"}, {"name": "search"}]}
        elif msg["params"]["name"] == "cognify":
            _Stub.store.append(msg["params"]["arguments"]["data"])
            result = {"content": [{"type": "text", "text": "queued"}]}
        else:
            result = {"content": [{"type": "text", "text": "\n".join(_Stub.store)}]}
        body = f"event: message\ndata: {json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'result': result})}\n\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Mcp-Session-Id", "s1")
        self.end_headers()
        self.wfile.write(body.encode())


@pytest.fixture
def stub_url():
    _Stub.store = []
    srv = HTTPServer(("127.0.0.1", 0), _Stub)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_port}/mcp"
    srv.shutdown()


def test_cognee_round_trip_via_mcp(stub_url, tmp_path):
    writer = CogneeMemory(stub_url)
    assert writer.status == "available"
    writer.remember(alias_record("kestrel", "downside_barrier", "Principal Barrier", "verifier", "sha=abc"))
    reader = CogneeMemory(stub_url)                     # a second session
    assert reader.recall_hints("kestrel") == {"downside_barrier": ["Principal Barrier"]}
    rec = analyze(_relabelled(tmp_path), expected("B-AC-001")["identifier"], memory=reader)
    assert rec.memory_status == "available" and rec.eligible_for_sql
