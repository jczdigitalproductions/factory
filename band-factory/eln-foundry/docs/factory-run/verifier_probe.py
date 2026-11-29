"""Verifier's independent, requirement-derived probes (not part of the Builder's tests)."""
import sys, re
from pathlib import Path
repo = Path(sys.argv[1]); sys.path.insert(0, str(repo))
from eln_foundry.pipeline import analyze
FX = repo / "fixtures"
A = (FX / "reviewed/A-CC-001.html").read_text()
B = (FX / "reviewed/B-AC-001.html").read_text()
out = Path("/tmp/verifier-probes/docs"); out.mkdir(exist_ok=True)

def run(name, html, ident, check):
    p = out / f"{name}.html"; p.write_text(html)
    r = analyze(p, ident)
    ok, why = check(r)
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {why}")
    return ok

res = []
# R1 "Confirm ... document status": a FINAL supplement that mentions the earlier preliminary one
final_ref = A.replace("</h1>", "</h1><p>This pricing supplement relates to, and supersedes, the preliminary pricing supplement dated March 7, 2025.</p>")
res.append(run("P1-final-mentions-prelim", final_ref, "01458XAB8",
    lambda r: (r.document_status == "final" and r.eligible_for_sql, f"status={r.document_status} review={[i.code for i in r.review]}")))
# R2 comparison operators: strict 'greater than'
strict = A.replace("is greater than or equal to its Coupon Barrier", "is greater than its Coupon Barrier")
res.append(run("P2-strict-coupon-operator", strict, "01458XAB8",
    lambda r: (r.rules.get("coupon", {}).get("operator") == ">", f"operator={r.rules.get('coupon', {}).get('operator')}")))
# R3 'p.a.' abbreviation for the annual rate
pa = A.replace("7.25% per annum, payable quarterly", "7.25% p.a., payable quarterly")
res.append(run("P3-rate-written-p.a.", pa, "01458XAB8",
    lambda r: (r.value("coupon_rate_pct") == 7.25, f"coupon_rate={r.value('coupon_rate_pct')} status={r.fields['coupon_rate_pct'].status}")))
# R4 periodic coupon must NOT be derived when the document doesn't support it
nop = A.replace("we will pay a Contingent Coupon of $18.125 per $1,000 principal amount (1.8125% of the principal amount, which is one-fourth of the Contingent Coupon Rate)", "we will pay the Contingent Coupon")
res.append(run("P4-no-periodic-convention", nop, "01458XAB8",
    lambda r: (r.value("periodic_coupon_pct") is None and not r.eligible_for_sql, f"periodic={r.value('periodic_coupon_pct')} eligible={r.eligible_for_sql}")))
# R5 barrier columns inconsistent with stated % -> conflict
bad = A.replace("3,947.26", "4,100.00")
res.append(run("P5-barrier-level-conflict", bad, "01458XAB8",
    lambda r: ("document_conflict" in {i.code for i in r.review}, f"codes={sorted({i.code for i in r.review})}")))
# R6 periodic coupon inconsistent with annual rate -> conflict
inc = B.replace("equal to $7.50", "equal to $8.50")
res.append(run("P6-periodic-vs-annual-conflict", inc, "48812KCD2",
    lambda r: (not r.eligible_for_sql, f"periodic={r.value('periodic_coupon_pct')} codes={sorted({i.code for i in r.review})}")))
# R7 'at or above' operator wording for the call
atab = B.replace("is greater than or equal to its Call Value", "is at or above its Call Value")
res.append(run("P7-call-at-or-above", atab, "48812KCD2",
    lambda r: (r.rules.get("call", {}).get("operator") == ">=", f"operator={r.rules.get('call', {}).get('operator')}")))
print(f"\n{sum(res)}/{len(res)} probes passed")
sys.exit(0 if all(res) else 1)
