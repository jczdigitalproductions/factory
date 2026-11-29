"""Single-document analysis and batch intake share this pipeline."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from . import ingest
from .extract import extract
from .memory import NoMemory, failure_record
from .models import ReviewItem, Record

SNAPSHOT_FIELDS = ["issuer", "currency", "pricing_date", "maturity", "coupon_rate_pct", "coupon_frequency",
                   "periodic_coupon_pct", "coupon_barrier_pct", "downside_barrier_pct", "call_trigger_pct",
                   "participation_pct", "buffer_pct", "max_return_pct"]


class Registry:
    """Remembers (identifier, document hash) pairs so repeats and corrections are detectable."""

    def __init__(self, path: Path | None = None):
        self.path = path
        self.data: dict[str, list[dict]] = {}
        if path and path.exists():
            self.data = json.loads(path.read_text())

    def check(self, rec: Record) -> None:
        confirmed = rec.fields.get("identifier") is not None and rec.fields["identifier"].status == "extracted"
        key = rec.value("identifier") if confirmed else rec.expected_identifier
        prior = self.data.get(key, [])
        for p in prior:
            if p["sha256"] == rec.document_sha256:
                rec.duplicate_of = p["record_id"]
                return
        comparable = confirmed and rec.document_status == "final"
        snap = {f: rec.value(f) for f in SNAPSHOT_FIELDS}
        finals = [p for p in prior if p.get("comparable")]
        if comparable and finals:
            last = finals[-1]
            diffs = [f for f in SNAPSHOT_FIELDS if last["snapshot"].get(f) != snap.get(f)]
            rec.supersedes = last["sha256"]
            if diffs:
                rec.review.append(ReviewItem(
                    "document_conflict",
                    f"same identifier, different document (sha256 {rec.document_sha256[:12]} vs earlier "
                    f"{last['sha256'][:12]}); changed: {', '.join(diffs)}. Confirm which document is authoritative.",
                    diffs[0]))
        self.data.setdefault(key, []).append({"sha256": rec.document_sha256, "record_id": rec.record_id,
                                              "parser_version": rec.parser_version, "comparable": comparable,
                                              "snapshot": snap})

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=2))


def analyze(source, expected_identifier: str, *, filename: str | None = None, source_url: str | None = None,
            memory=None, registry: Registry | None = None) -> Record:
    memory = memory or NoMemory()
    doc = ingest.load(source, filename)
    from .profiles import detect
    prof = detect(doc.full_text) if doc.readable else None
    hints = memory.recall_hints(prof.key if prof else None)
    rec = extract(doc, expected_identifier, source_url=source_url, hints=hints)
    rec.memory_status = memory.status
    if registry is not None:
        registry.check(rec)
    fr = failure_record(rec)
    if fr:
        memory.remember(fr)
    return rec


def batch(manifest: Path, *, base_dir: Path | None = None, memory=None, registry: Registry | None = None) -> list[Record]:
    """manifest CSV columns: file, expected_identifier, source_url (optional)."""
    base_dir = base_dir or manifest.parent
    out = []
    with open(manifest, newline="") as fh:
        for row in csv.DictReader(fh):
            path = base_dir / row["file"]
            out.append(analyze(path, row["expected_identifier"], source_url=(row.get("source_url") or None),
                               memory=memory, registry=registry))
    return out
