"""Reviewed fixtures (holdout excluded) vs reviewed truth; evidence on every exported value."""
import pytest
from conftest import FX, expected

from eln_foundry import identifiers as ids
from eln_foundry.export import sql_row
from eln_foundry.models import EXTRACTED, INAPPLICABLE
from eln_foundry.pipeline import analyze

REVIEWED = ["A-CC-001", "A-BUF-001", "B-AC-001"]


def check_against_truth(rec, t):
    assert rec.eligible_for_sql, [(i.code, i.detail) for i in rec.review]
    assert rec.structure == t["structure"]
    assert rec.value("identifier") == t["identifier"]
    assert rec.value("issuer") == t["issuer"]
    assert rec.value("currency") == t["currency"]
    assert rec.value("pricing_date") == t["pricing_date"]
    assert rec.value("maturity") == t["maturity"]
    for fld, key in [("coupon_rate_pct", "coupon_rate_pct"), ("coupon_frequency", "coupon_frequency"),
                     ("periodic_coupon_pct", "periodic_coupon_pct"), ("coupon_barrier_pct", "coupon_barrier_pct"),
                     ("downside_barrier_pct", "downside_barrier_pct"), ("call_trigger_pct", "call_trigger_pct")]:
        if t.get(key) is None:
            assert rec.fields[fld].status == INAPPLICABLE, fld
        else:
            assert rec.value(fld) == pytest.approx(t[key]), fld
    assert [(u.ticker, u.initial_level) for u in rec.underlyings] == \
        [(u["ticker"], u["initial_level"]) for u in t["underlyings"]]
    if rec.rules.get("coupon"):
        assert len(rec.rules["coupon"]["observations"]) == t["n_observations"]
        assert rec.rules["coupon"]["aggregation"] == t["aggregation"]
    if t.get("n_call_observations"):
        assert len(rec.rules["call"]["observations"]) == t["n_call_observations"]


@pytest.mark.parametrize("name", REVIEWED)
def test_reviewed_fixture_matches_truth(name):
    t = expected(name)
    rec = analyze(FX / t["file"], t["identifier"])
    check_against_truth(rec, t)


@pytest.mark.parametrize("name", REVIEWED)
def test_every_extracted_value_has_source_evidence(name):
    t = expected(name)
    rec = analyze(FX / t["file"], t["identifier"])
    for fname, f in rec.fields.items():
        if f.status == EXTRACTED:
            assert f.evidence and all(e.locator and e.excerpt for e in f.evidence), fname
    for u in rec.underlyings:
        assert u.evidence
    # each SQL value that comes from a field is backed by an extracted field
    row = sql_row(rec)
    for col, fld in [("CUSIP", "identifier"), ("CRNCY", "currency"), ("SECURITY_PRICING_DATE", "pricing_date"),
                     ("MATURITY", "maturity"), ("CPN", "coupon_rate_pct"), ("CPN_FREQ", "coupon_frequency")]:
        if row[col] is not None:
            assert rec.fields[fld].status == EXTRACTED


def test_locators_point_to_page_or_section():
    rec = analyze(FX / "reviewed/A-BUF-001.pdf", expected("A-BUF-001")["identifier"])
    assert rec.fields["participation_pct"].evidence[0].locator == "page 1"
    assert rec.fields["maturity_payoff"].evidence[0].locator == "page 2"
    rec = analyze(FX / "reviewed/B-AC-001.html", expected("B-AC-001")["identifier"])
    assert rec.fields["coupon_barrier_pct"].evidence[0].locator == "section 'Summary of Terms'"


def test_isin_as_expected_identifier():
    t = expected("B-AC-001")
    rec = analyze(FX / t["file"], ids.isin_from_cusip(t["identifier"]))
    assert rec.eligible_for_sql and rec.value("identifier") == t["identifier"]


def test_periodic_coupon_stated_not_derived():
    rec = analyze(FX / "reviewed/A-CC-001.html", expected("A-CC-001")["identifier"])
    assert rec.rules["coupon"]["periodic_basis"] == "stated"


def test_cpn_in_percentage_points_and_formulas_label_units():
    rec = analyze(FX / "reviewed/A-CC-001.html", expected("A-CC-001")["identifier"])
    row = sql_row(rec)
    assert row["CPN"] == 7.25 and row["CPN_FREQ"] == 4 and row["NUMBER_OF_INDEX"] == 2
    assert "Units:" in row["CPN_FORMULA"] and "Units:" in row["PAYOFF_FORMULA"]
    assert "MIN_i(S_i(t) / I_i) >= 70%" in row["CPN_FORMULA"]
    assert "X < 60%" in row["PAYOFF_FORMULA"]


def test_identifier_check_digits():
    assert ids.is_valid_cusip("037833100")      # well-known public CUSIP format check
    assert not ids.is_valid_cusip("037833101")
    assert ids.is_valid_isin("US0378331005")
    assert ids.cusip_from_isin("US0378331005") == "037833100"
