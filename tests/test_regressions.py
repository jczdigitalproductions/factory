"""Regression tests for verifier findings F1-F3 at f7027fd (docs/factory-run/01-verification-f7027fd.md)."""
from conftest import FX

from eln_foundry.pipeline import analyze

A = (FX / "reviewed/A-CC-001.html").read_text()
B = (FX / "reviewed/B-AC-001.html").read_text()


def _doc(tmp_path, html, name="d.html"):
    p = tmp_path / name
    p.write_text(html)
    return p


def test_f1_final_supplement_referring_to_preliminary_is_final(tmp_path):
    html = A.replace("</h1>", "</h1><p>This pricing supplement relates to, and supersedes, the preliminary pricing "
                              "supplement dated March 7, 2025.</p>")
    r = analyze(_doc(tmp_path, html), "01458XAB8")
    assert r.document_status == "final" and r.eligible_for_sql


def test_f1_real_preliminary_still_detected():
    r = analyze(FX / "negative/A-CC-001-PRELIM.html", "01458XAB8")
    assert r.document_status == "preliminary" and not r.eligible_for_sql


def test_f2_rate_written_pa(tmp_path):
    r = analyze(_doc(tmp_path, A.replace("7.25% per annum, payable quarterly", "7.25% p.a., payable quarterly")),
                "01458XAB8")
    assert r.value("coupon_rate_pct") == 7.25 and r.eligible_for_sql


def test_f3_conflicting_periodic_statements_go_to_review(tmp_path):
    r = analyze(_doc(tmp_path, B.replace("equal to $7.50", "equal to $8.50")), "48812KCD2")
    assert not r.eligible_for_sql
    assert any(i.code == "document_conflict" and i.field == "periodic_coupon_pct" for i in r.review)


# ---- benchmark findings at dbbc585 (scripts/benchmark.py, operator scoring) ----
def test_b1_payment_operator_never_taken_from_non_payment_clause(tmp_path):
    html = A.replace("is greater than or equal to its Coupon Barrier", "is at least equal to its Coupon Barrier")
    r = analyze(_doc(tmp_path, html), "01458XAB8")
    assert r.rules["coupon"]["operator"] == ">=" and r.eligible_for_sql


def test_b1_unknown_payment_phrase_goes_to_review(tmp_path):
    html = A.replace("is greater than or equal to its Coupon Barrier", "is comfortably clear of its Coupon Barrier")
    r = analyze(_doc(tmp_path, html), "01458XAB8")
    assert r.rules["coupon"]["operator"] == "?" and not r.eligible_for_sql
    assert r.formulas["CPN_FORMULA"] is None


def test_b2_day_month_year_dates(tmp_path):
    r = analyze(_doc(tmp_path, A.replace("March 14, 2025</td>", "14 March 2025</td>")), "01458XAB8")
    assert r.value("pricing_date") == "2025-03-14" and r.eligible_for_sql
