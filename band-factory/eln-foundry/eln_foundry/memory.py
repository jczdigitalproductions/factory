"""Cognee-backed memory for reviewed issuer terminology and earlier parser failures.

Memory only supplies label *hints* (where to look). Values are always read from the
note's own source and carry evidence from that note. If Cognee is unreachable,
extraction proceeds with the built-in profiles and the record says memory_status=unavailable;
records that would have been written are queued in an outbox file for later sync.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .profiles import GENERIC_LABELS

ALIAS_RE = re.compile(r"\[alias\]\s*issuer=(\S+)\s+field=(\S+)\s+label=(.+?)\s*(?:\[|$)", re.M)


class NoMemory:
    status = "disabled"

    def recall_hints(self, issuer_key: str | None) -> dict[str, list[str]]:
        return {}

    def recall_failures(self, issuer_key: str | None) -> list[str]:
        return []

    def remember(self, text: str) -> None:
        pass


class CogneeMemory:
    """Talks to the shared Cognee MCP server (http://localhost:8766/mcp for the ELN store)."""

    def __init__(self, url: str, dataset_tag: str = "eln-foundry", outbox: Path | None = None, timeout: float = 8.0):
        from ._mcp import MCPClient
        self.url, self.tag = url, dataset_tag
        self.outbox = outbox
        self.status = "unknown"
        self.error = ""
        self._client = MCPClient(url, timeout=timeout)
        try:
            self._client.initialize()
            self.status = "available"
        except Exception as e:  # MCPError or anything network related
            self.status, self.error = "unavailable", str(e)

    def _search(self, query: str) -> str:
        if self.status != "available":
            return ""
        try:
            return self._client.call("search", search_query=query, search_type="CHUNKS")
        except Exception as e:
            self.status, self.error = "unavailable", str(e)
            return ""

    def recall_hints(self, issuer_key: str | None) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        text = self._search(f"{self.tag} [alias] issuer={issuer_key or ''} reviewed terminology")
        for iss, field, label in ALIAS_RE.findall(text):
            if issuer_key and iss != issuer_key:
                continue
            if field in GENERIC_LABELS:
                out.setdefault(field, [])
                if label.strip() not in out[field]:
                    out[field].append(label.strip())
        return out

    def recall_failures(self, issuer_key: str | None) -> list[str]:
        text = self._search(f"{self.tag} [failure] issuer={issuer_key or ''} parser failure")
        return [l.strip() for l in text.splitlines() if "[failure]" in l][:10]

    def remember(self, text: str) -> None:
        if self.status == "available":
            try:
                self._client.call("cognify", data=f"{self.tag} {text}")
                return
            except Exception as e:
                self.status, self.error = "unavailable", str(e)
        if self.outbox:
            self.outbox.parent.mkdir(parents=True, exist_ok=True)
            with open(self.outbox, "a") as fh:
                fh.write(json.dumps({"tag": self.tag, "text": text}) + "\n")


def alias_record(issuer_key: str, field: str, label: str, reviewer: str, ref: str) -> str:
    """Format a reviewed terminology alias (written only after a human/verifier review)."""
    return f"[alias] issuer={issuer_key} field={field} label={label} [why] reviewed by {reviewer} [ref] {ref}"


def failure_record(rec) -> str | None:
    if not rec.review:
        return None
    codes = ",".join(sorted({r.code for r in rec.review}))
    fields = ",".join(sorted({r.field for r in rec.review if r.field}))
    return (f"[failure] issuer={rec.issuer_profile} parser={rec.parser_version} codes={codes} fields={fields} "
            f"[ref] sha256={rec.document_sha256[:16]}")
