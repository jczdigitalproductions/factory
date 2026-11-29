"""Command-line entry point.

  python -m eln_foundry analyze FILE --id CUSIP_OR_ISIN [--source-url URL] [--out DIR]
  python -m eln_foundry batch MANIFEST.csv [--out DIR]
  python -m eln_foundry demo [--out DIR]        # reviewed + negative fixtures

Memory: --memory-url http://localhost:8766/mcp (default: $ELN_COGNEE_URL), or --no-memory.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import PARSER_VERSION
from .export import write_all
from .memory import CogneeMemory, NoMemory
from .pipeline import Registry, analyze, batch

ROOT = Path(__file__).resolve().parents[1]


def _memory(a):
    if a.no_memory:
        return NoMemory()
    url = a.memory_url or os.environ.get("ELN_COGNEE_URL")
    if not url:
        return NoMemory()
    return CogneeMemory(url, outbox=Path(a.out) / "memory_outbox.jsonl")


def _summary(records, paths, mem) -> int:
    for r in records:
        tag = "DUPLICATE" if r.duplicate_of else r.review_status.upper()
        print(f"{tag:13} {r.filename:32} {r.expected_identifier:13} {r.structure or '-':32} "
              + ("; ".join(f"{i.code}" for i in r.review) or "-"))
    print(f"\nmemory: {mem.status}" + (f" ({getattr(mem, 'error', '')})" if mem.status == "unavailable" else ""))
    for k, p in paths.items():
        print(f"{k:6} {p}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="eln_foundry", description=f"ELN Foundry {PARSER_VERSION}")
    ap.add_argument("--memory-url")
    ap.add_argument("--no-memory", action="store_true")
    ap.add_argument("--sql-table", default="dbo.ELN_TERMS")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("analyze")
    s.add_argument("file")
    s.add_argument("--id", required=True, help="expected CUSIP or ISIN")
    s.add_argument("--source-url")
    s.add_argument("--out", default="out/analyze")
    s.add_argument("--json", action="store_true", help="print the record JSON")
    b = sub.add_parser("batch")
    b.add_argument("manifest")
    b.add_argument("--out", default="out/batch")
    d = sub.add_parser("demo")
    d.add_argument("--out", default="out/demo")
    a = ap.parse_args(argv)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    mem = _memory(a)
    reg = Registry(out / "registry.json")
    if a.cmd == "analyze":
        recs = [analyze(Path(a.file), a.id, source_url=a.source_url, memory=mem, registry=reg)]
    elif a.cmd == "batch":
        recs = batch(Path(a.manifest), memory=mem, registry=reg)
    else:
        recs = batch(ROOT / "fixtures" / "manifest.csv", memory=mem, registry=reg)
    reg.save()
    paths = write_all(recs, out, a.sql_table)
    if getattr(a, "json", False):
        print(json.dumps(recs[0].to_dict(), indent=2, default=vars))
    return _summary(recs, paths, mem)


if __name__ == "__main__":
    sys.exit(main())
