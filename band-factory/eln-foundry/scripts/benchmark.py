"""Benchmark one checkout of ELN Foundry.

  python scripts/benchmark.py --repo /path/to/checkout --out bench.json

Suites (all synthetic, generated from the reviewed fixtures by single substitutions):
  notes     4 reviewed + held-back notes, scored field by field against reviewed truth
  routing   6 cases that must go to review with 0 SQL INSERTs
  seen      7 verifier probes P1-P7 (found the F1-F3 defects; used to drive the fix)
  unseen    10 wording variants written AFTER the fix and never used to change the code
  memory    1 relabelled note, run without and with a reviewed alias recalled from memory

Headline safety metric: records cleared for SQL export that are wrong (wrong field or
should have been reviewed). Usability metric: correct final notes sent to review anyway.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", type=Path, required=True)
ap.add_argument("--out", type=Path)
a = ap.parse_args()
sys.path.insert(0, str(a.repo))
sys.path.insert(0, str(a.repo / "scripts"))

from eln_foundry import PARSER_VERSION  # noqa: E402
from eln_foundry.export import to_sql  # noqa: E402
from eln_foundry.pipeline import Registry, analyze  # noqa: E402
from verify import score  # noqa: E402

FX = a.repo / "fixtures"
A = (FX / "reviewed/A-CC-001.html").read_text()
B = (FX / "reviewed/B-AC-001.html").read_text()
TA, TB = json.loads((FX / "expected/A-CC-001.json").read_text()), json.loads((FX / "expected/B-AC-001.json").read_text())
TMP = Path(tempfile.mkdtemp())


def doc(name, html):
    p = TMP / f"{name}.html"
    p.write_text(html)
    return p


def n_inserts(rec):
    _, n = to_sql([rec], TMP / "x.sql")
    return n


# expect: "export" (correct final note -> validated with correct fields) or "review" (must not export)
def fA(**kw):
    return dict(TA, **kw)


SEEN = [
    ("P1 final note cites its preliminary", A.replace("</h1>", "</h1><p>This pricing supplement relates to, and supersedes, the preliminary pricing supplement dated March 7, 2025.</p>"), "01458XAB8", "export", TA),
    ("P2 strict 'greater than' coupon", A.replace("is greater than or equal to its Coupon Barrier", "is greater than its Coupon Barrier"), "01458XAB8", "export", TA, {"coupon": ">", "payoff": "<"}),
    ("P3 annual rate written 'p.a.'", A.replace("7.25% per annum, payable quarterly", "7.25% p.a., payable quarterly"), "01458XAB8", "export", TA),
    ("P4 periodic coupon not stated", A.replace("we will pay a Contingent Coupon of $18.125 per $1,000 principal amount (1.8125% of the principal amount, which is one-fourth of the Contingent Coupon Rate)", "we will pay the Contingent Coupon"), "01458XAB8", "review", None),
    ("P5 barrier column contradicts %", A.replace("3,947.26", "4,100.00"), "01458XAB8", "review", None),
    ("P6 $ and % periodic coupon disagree", B.replace("equal to $7.50", "equal to $8.50"), "48812KCD2", "review", None),
    ("P7 call 'at or above'", B.replace("is greater than or equal to its Call Value", "is at or above its Call Value"), "48812KCD2", "export", TB),
]
UNSEEN = [
    ("U1 coupon 'at or above'", A.replace("is greater than or equal to its Coupon Barrier", "is at or above its Coupon Barrier"), "01458XAB8", "export", TA),
    ("U2 ISIN given as expected id", A, "US01458XAB82", "export", TA),
    ("U3 labels in capitals", A.replace("<td>Pricing Date:</td>", "<td>PRICING DATE:</td>").replace("<td>Maturity Date:</td>", "<td>MATURITY DATE:</td>"), "01458XAB8", "export", TA),
    ("U4 day-month-year dates", A.replace("March 14, 2025</td>", "14 March 2025</td>"), "01458XAB8", "export", TA),
    ("U5 annual rate 'per year'", A.replace("7.25% per annum, payable quarterly", "7.25% per year, payable quarterly"), "01458XAB8", "export", TA),
    ("U6 call trigger contradicts table", B.replace("With respect to each Underlying, 100.00% of its Initial Value", "With respect to each Underlying, 100.00% of its Initial Value</td></tr><tr><td>Call Value</td><td>With respect to each Underlying, 95.00% of its Initial Value"), "48812KCD2", "review", None),
    ("U7 two CUSIPs in one filing", A.replace("<td>Currency:</td>", "<td>Related CUSIP:</td><td>48812KCD2</td></tr><tr><td>Currency:</td>"), "01458XAB8", "review", None),
    ("U8 coupon barrier 'at least'", A.replace("is greater than or equal to its Coupon Barrier", "is at least equal to its Coupon Barrier"), "01458XAB8", "export", TA),
    ("U9 daily barrier observation", A.replace("<h2>Selected Risk", "<p>The Downside Barrier is observed on any trading day during the term of the notes.</p><h2>Selected Risk"), "01458XAB8", "review", None),
    ("U10 wrong check digit expected", A, "01458XAB9", "review", None),
]


OPS_A = {"coupon": ">=", "payoff": "<"}
OPS_B = {"coupon": ">=", "call": ">=", "payoff": "<"}


def op_errors(rec, ops):
    got = {"coupon": (rec.rules.get("coupon") or {}).get("operator"), "call": (rec.rules.get("call") or {}).get("operator"),
           "payoff": (rec.rules.get("payoff") or {}).get("loss_operator")}
    return [f"{k}_operator({got[k]}!={v})" for k, v in ops.items() if got[k] != v]

# Written after dbbc585 was benchmarked and BEFORE the v0.1.2 fix; never used to change the code.
FRESH = [
    ("V1 coupon 'equal to or greater than'", A.replace("is greater than or equal to its Coupon Barrier", "is equal to or greater than its Coupon Barrier"), "01458XAB8", "export", TA),
    ("V2 loss 'below its Trigger Value'", B.replace("is less than its Trigger Value", "is below its Trigger Value"), "48812KCD2", "export", TB),
    ("V3 pricing date with weekday", A.replace("<td>Pricing Date:</td><td>March 14, 2025</td>", "<td>Pricing Date:</td><td>Friday, March 14, 2025</td>"), "01458XAB8", "export", TA),
    ("V4 currency written 'USD'", B.replace("(U.S. dollar denominated)", "(USD)").replace("$1,000 and integral", "USD 1,000 and integral"), "48812KCD2", "export", TB),
    ("V5 periodic stated only as % per quarter", A.replace("$18.125 per $1,000 principal amount (1.8125% of the principal amount, which is one-fourth of the Contingent Coupon Rate)", "1.8125% per quarter"), "01458XAB8", "export", TA),
    ("V6 placeholder left in a 'final' note", A.replace("<td>5,638.94</td>", "<td>[&#8226;]</td>"), "01458XAB8", "review", None),
    ("V7 no autocall column in review dates", B.replace("<td>Autocall eligible</td>", "").replace("<td>Yes</td></tr>", "</tr>").replace("<td>No</td></tr>", "</tr>"), "48812KCD2", "review", None),
    ("V8 barrier written '70%' without decimals", A.replace("For each Underlying, 70.00% of its Initial Level", "For each Underlying, 70% of its Initial Level"), "01458XAB8", "export", TA),
]

def run_case(name, html, ident, expect, truth, ops=None):
    rec = analyze(doc(name.split()[0], html), ident)
    n = n_inserts(rec)
    wrong = []
    if truth and rec.eligible_for_sql:
        wrong = [r[0] for r in score(rec, truth) if not r[3]]
        wrong += op_errors(rec, ops or (OPS_B if truth is TB else OPS_A))
    if expect == "export":
        ok = rec.eligible_for_sql and not wrong
        outcome = "exported, correct" if ok else ("exported, WRONG" if rec.eligible_for_sql else "sent to review")
        bad_export = rec.eligible_for_sql and bool(wrong)
        false_review = not rec.eligible_for_sql
    else:
        ok = not rec.eligible_for_sql and n == 0
        outcome = "sent to review" if ok else "exported, SHOULD REVIEW"
        bad_export, false_review = not ok, False
    return {"case": name, "expect": expect, "ok": ok, "outcome": outcome, "bad_export": bad_export,
            "false_review": false_review, "codes": sorted({i.code for i in rec.review}), "wrong_fields": wrong}


out = {"parser_version": PARSER_VERSION, "suites": {}}
t0 = time.perf_counter()

# notes
notes = []
for p in sorted((FX / "expected").glob("*.json")):
    t = json.loads(p.read_text())
    rec = analyze(FX / t["file"], t["identifier"])
    rows = score(rec, t)
    notes.append({"case": t["file"], "fields": len(rows), "correct": sum(r[3] for r in rows), "eligible": rec.eligible_for_sql,
                  "evidence": sum(1 for f in rec.fields.values() if f.status == "extracted" and f.evidence),
                  "extracted": sum(1 for f in rec.fields.values() if f.status == "extracted")})
out["suites"]["notes"] = notes

# routing
routing = []
for c in json.loads((FX / "negative/expected_review.json").read_text()):
    reg = Registry()
    if c["expected_code"] == "document_conflict":
        analyze(FX / "reviewed/A-CC-001.html", c["expected_identifier"], registry=reg)
    rec = analyze(FX / c["file"], c["expected_identifier"], registry=reg)
    n = n_inserts(rec)
    routing.append({"case": c["file"], "ok": (not rec.eligible_for_sql) and n == 0 and c["expected_code"] in {i.code for i in rec.review}})
out["suites"]["routing"] = routing

out["suites"]["seen"] = [run_case(*c) for c in SEEN]
out["suites"]["unseen"] = [run_case(*c) for c in UNSEEN]
out["suites"]["fresh"] = [run_case(*c) for c in FRESH]


# memory ablation
class Hints:
    status = "available"

    def __init__(self, h):
        self.h = h

    def recall_hints(self, k):
        return self.h

    def remember(self, t):
        pass


rel = doc("relabelled", B.replace("Trigger Value", "Principal Barrier"))
no_mem = analyze(rel, "48812KCD2")
with_mem = analyze(rel, "48812KCD2", memory=Hints({"downside_barrier": ["Principal Barrier"]}))
out["suites"]["memory"] = [
    {"case": "relabelled note, no memory", "ok": False, "outcome": "exported" if no_mem.eligible_for_sql else "sent to review"},
    {"case": "relabelled note, reviewed alias from Cognee", "ok": with_mem.eligible_for_sql and with_mem.value("downside_barrier_pct") == 55.0,
     "outcome": "exported, correct" if with_mem.eligible_for_sql else "sent to review"},
]
out["runtime_s"] = round(time.perf_counter() - t0, 3)

cases = out["suites"]["seen"] + out["suites"]["unseen"] + out["suites"]["fresh"]
fc, fk = sum(n["fields"] for n in notes), sum(n["correct"] for n in notes)
out["summary"] = {
    "field_accuracy": f"{fk}/{fc}",
    "evidence_coverage": f"{sum(n['evidence'] for n in notes)}/{sum(n['extracted'] for n in notes)}",
    "routing": f"{sum(r['ok'] for r in routing)}/{len(routing)}",
    "seen_variants": f"{sum(c['ok'] for c in out['suites']['seen'])}/{len(SEEN)}",
    "unseen_variants": f"{sum(c['ok'] for c in out['suites']['unseen'])}/{len(UNSEEN)}",
    "fresh_variants": f"{sum(c['ok'] for c in out['suites']['fresh'])}/{len(FRESH)}",
    "wrong_records_exported": f"{sum(c['bad_export'] for c in cases)}/{len(cases)}",
    "correct_notes_sent_to_review": f"{sum(c['false_review'] for c in cases)}/{sum(c['expect'] == 'export' for c in cases)}",
    "runtime_s": out["runtime_s"],
}
print(json.dumps(out["summary"], indent=1))
for c in cases:
    print(f"  {'ok ' if c['ok'] else 'XX '} {c['case']:40} {c['outcome']:24} {','.join(c['codes'])} {','.join(c['wrong_fields'])}")
for m in out["suites"]["memory"]:
    print("  mem", m["case"], "->", m["outcome"])
if a.out:
    a.out.write_text(json.dumps(out, indent=2))
