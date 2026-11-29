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
