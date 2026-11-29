"""Score extraction against reviewed truth and check the review-queue cases.

  python scripts/verify.py                 # reviewed fixtures only (development)
  python scripts/verify.py --holdout       # adds the held-back note (final verification only)
  python scripts/verify.py --holdout --md out/verify.md --json out/verify.json

Metrics (with denominators):
  field accuracy      = correct applicable fields / applicable fields compared
  evidence coverage   = extracted fields with locator+excerpt / extracted fields
  incorrect cleared   = records eligible for SQL with >=1 wrong field / records eligible for SQL
  review routing      = negative cases routed to review with the expected code and no SQL / negative cases
  runtime             = wall-clock seconds per document (extraction only, no LLM calls)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eln_foundry import PARSER_VERSION  # noqa: E402
from eln_foundry.export import to_sql  # noqa: E402
from eln_foundry.models import EXTRACTED, INAPPLICABLE  # noqa: E402
from eln_foundry.pipeline import Registry, analyze  # noqa: E402

FX = ROOT / "fixtures"
SCALARS = ["identifier", "issuer", "currency", "pricing_date", "maturity", "coupon_rate_pct", "coupon_frequency",
           "periodic_coupon_pct", "coupon_barrier_pct", "downside_barrier_pct", "call_trigger_pct",
           "participation_pct", "buffer_pct", "max_return_pct"]
TRUTH_KEY = {"identifier": "identifier", "coupon_frequency": "coupon_frequency"}


def score(rec, t) -> list[tuple[str, object, object, bool]]:
    rows = []
    for f in SCALARS:
        exp = t.get(TRUTH_KEY.get(f, f))
        got = rec.value(f)
        if exp is None:
            st = rec.fields[f].status if f in rec.fields else "missing"
            rows.append((f, "inapplicable", st, st in (INAPPLICABLE, "missing")))
            continue
        ok = got == exp if not isinstance(exp, float) else (got is not None and abs(got - exp) < 1e-6)
        rows.append((f, exp, got, ok))
    rows.append(("structure", t["structure"], rec.structure, rec.structure == t["structure"]))
    rows.append(("aggregation", t["aggregation"], (rec.rules.get("payoff") or {}).get("aggregation"),
                 (rec.rules.get("payoff") or {}).get("aggregation") == t["aggregation"]))
    for i, u in enumerate(t["underlyings"]):
        got = rec.underlyings[i] if i < len(rec.underlyings) else None
        rows.append((f"underlying[{i}].ticker", u["ticker"], got and got.ticker, bool(got) and got.ticker == u["ticker"]))
        rows.append((f"underlying[{i}].initial_level", u["initial_level"], got and got.initial_level,
                     bool(got) and got.initial_level == u["initial_level"]))
    if len(rec.underlyings) != len(t["underlyings"]):
        rows.append(("number_of_underlyings", len(t["underlyings"]), len(rec.underlyings), False))
    if t.get("n_observations"):
        n = len((rec.rules.get("coupon") or {}).get("observations", []))
        rows.append(("coupon_observations", t["n_observations"], n, n == t["n_observations"]))
    if t.get("n_call_observations"):
        n = len((rec.rules.get("call") or {}).get("observations", []))
        rows.append(("call_observations", t["n_call_observations"], n, n == t["n_call_observations"]))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--holdout", action="store_true")
    ap.add_argument("--md", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()

    truths = [json.loads(p.read_text()) for p in sorted((FX / "expected").glob("*.json"))]
    truths = [t for t in truths if a.holdout or not t["file"].startswith("holdout/")]
    notes, all_ok = [], True
    for t in truths:
        t0 = time.perf_counter()
        rec = analyze(FX / t["file"], t["identifier"])
        dt = time.perf_counter() - t0
        rows = score(rec, t)
        extracted = [f for f in rec.fields.values() if f.status == EXTRACTED]
        covered = [f for f in extracted if f.evidence and all(e.locator and e.excerpt for e in f.evidence)]
        wrong = [r for r in rows if not r[3]]
        notes.append({"file": t["file"], "held_back": t["file"].startswith("holdout/"), "eligible": rec.eligible_for_sql,
                      "review": [f"{i.code}: {i.detail}" for i in rec.review], "fields_compared": len(rows),
                      "fields_correct": len(rows) - len(wrong), "wrong": [list(map(str, w[:3])) for w in wrong],
                      "extracted": len(extracted), "with_evidence": len(covered), "seconds": round(dt, 4)})
        all_ok &= not wrong and rec.eligible_for_sql

    neg = json.loads((FX / "negative/expected_review.json").read_text())
    routed = []
    import tempfile
    for c in neg:
        reg = Registry()
        if c["expected_code"] == "document_conflict":
            analyze(FX / "reviewed/A-CC-001.html", c["expected_identifier"], registry=reg)
        rec = analyze(FX / c["file"], c["expected_identifier"], registry=reg)
        with tempfile.TemporaryDirectory() as td:
            _, n = to_sql([rec], Path(td) / "x.sql")
        ok = (not rec.eligible_for_sql) and c["expected_code"] in {i.code for i in rec.review} and n == 0
        routed.append({"file": c["file"], "expected_code": c["expected_code"], "ok": ok,
                       "codes": sorted({i.code for i in rec.review}), "sql_inserts": n})
        all_ok &= ok

    fc = sum(n["fields_compared"] for n in notes)
    fk = sum(n["fields_correct"] for n in notes)
    ex = sum(n["extracted"] for n in notes)
    ev = sum(n["with_evidence"] for n in notes)
    elig = [n for n in notes if n["eligible"]]
    bad_cleared = [n for n in elig if n["wrong"]]
    summary = {
        "parser_version": PARSER_VERSION, "notes": len(notes), "held_back_included": a.holdout,
        "field_accuracy": f"{fk}/{fc}", "evidence_coverage": f"{ev}/{ex}",
        "incorrect_records_cleared_for_export": f"{len(bad_cleared)}/{len(elig)}",
        "review_routing": f"{sum(r['ok'] for r in routed)}/{len(routed)}",
        "runtime_seconds_total": round(sum(n["seconds"] for n in notes), 4),
        "llm_calls_in_extraction": 0, "pass": all_ok,
    }
    out = {"summary": summary, "notes": notes, "negative_cases": routed}
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(out, indent=2))
    md = [f"### Verification — parser {PARSER_VERSION}", "", "| metric | value |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in summary.items()]
    md += ["", "| note | held back | SQL-eligible | fields correct | evidence | s | issues |", "|---|---|---|---|---|---|---|"]
    for n in notes:
        issues = "; ".join([f"{w[0]}: expected {w[1]}, got {w[2]}" for w in n["wrong"]] + n["review"]) or "-"
        md.append(f"| {n['file']} | {'yes' if n['held_back'] else 'no'} | {n['eligible']} | "
                  f"{n['fields_correct']}/{n['fields_compared']} | {n['with_evidence']}/{n['extracted']} | {n['seconds']} | {issues} |")
    md += ["", "| negative case | expected code | routed | codes | SQL inserts |", "|---|---|---|---|---|"]
    md += [f"| {r['file']} | {r['expected_code']} | {r['ok']} | {', '.join(r['codes'])} | {r['sql_inserts']} |" for r in routed]
    text = "\n".join(md)
    if a.md:
        a.md.parent.mkdir(parents=True, exist_ok=True)
        a.md.write_text(text + "\n")
    print(text)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
