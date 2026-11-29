"""Generate the SYNTHETIC fixture set.

Issuers "Aldermoor Bank N.A." and "Kestrel Financial Corp." are fictional. Identifiers have
valid check digits but are made up. Index names are used only as underlier labels.
Every fixture carries a visible SYNTHETIC banner.

  python scripts/make_fixtures.py            # writes fixtures/
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eln_foundry.identifiers import cusip_check_digit, isin_from_cusip  # noqa: E402

FX = ROOT / "fixtures"
BANNER = "SYNTHETIC TEST FIXTURE - fictional issuer and identifiers - not an offering document"


def cusip(base8: str) -> str:
    return base8 + cusip_check_digit(base8)


def fmt_date(d: date) -> str:
    return d.strftime("%B %-d, %Y")


def add_months(d: date, m: int) -> date:
    y, mo = divmod(d.month - 1 + m, 12)
    day = min(d.day, 28)
    return date(d.year + y, mo + 1, day)


def bday(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def schedule(start: date, months_step: int, n: int, pay_lag: int = 3):
    rows = []
    for k in range(1, n + 1):
        o = bday(add_months(start, months_step * k))
        rows.append((o, bday(o + timedelta(days=pay_lag))))
    return rows


def money(x: float) -> str:
    return f"{x:,.2f}"


# ---------------------------------------------------------------------------
# Aldermoor (issuer A): <h2> sections, two-column key-term tables, "Pricing Date", "Coupon Barrier"
# ---------------------------------------------------------------------------
def aldermoor_cc(cus: str, *, preliminary=False, maturity_shift_days=0, memory=False,
                 title_no="1,204") -> tuple[str, dict]:
    pricing = date(2025, 3, 14)
    obs = schedule(pricing, 3, 8)
    final_val, maturity = obs[-1][0], bday(obs[-1][0] + timedelta(days=3 + maturity_shift_days))
    unders = [("S&P 500&reg; Index", "SPX", 5638.94), ("Russell 2000&reg; Index", "RTY", 2059.24)]
    isin = isin_from_cusip(cus)
    tbd = "[&#9679;]"
    if preliminary:
        head = (f"<p><b>Subject to Completion. Preliminary Pricing Supplement dated March 7, 2025</b></p>"
                f"<p>The information in this preliminary pricing supplement is not complete and may be changed.</p>")
        rate = "At least 7.00% per annum, payable quarterly (to be determined on the Pricing Date)"
        cpn_text = ("we will pay a Contingent Coupon equal to one-fourth of the Contingent Coupon Rate multiplied by "
                    "the principal amount")
    else:
        head = f"<p><b>Pricing Supplement No. {title_no} dated {fmt_date(pricing)}</b></p>"
        rate = "7.25% per annum, payable quarterly, if applicable"
        cpn_text = ("we will pay a Contingent Coupon of $18.125 per $1,000 principal amount (1.8125% of the principal "
                    "amount, which is one-fourth of the Contingent Coupon Rate)")
    memory_row = ("<tr><td>Memory Coupon:</td><td>Applicable. Any previously unpaid Contingent Coupons will be paid on "
                  "the next Coupon Payment Date on which a Contingent Coupon is payable.</td></tr>") if memory else ""
    u_rows = ""
    for n, t, lvl in unders:
        if preliminary:
            u_rows += f"<tr><td>{n}</td><td>{t}</td><td>{tbd}</td><td>{tbd}</td><td>{tbd}</td></tr>"
        else:
            u_rows += (f"<tr><td>{n}</td><td>{t}</td><td>{money(lvl)}</td><td>{money(lvl * .70)}</td>"
                       f"<td>{money(lvl * .60)}</td></tr>")
    o_rows = "".join(f"<tr><td>{fmt_date(o)}</td><td>{fmt_date(p)}</td></tr>" for o, p in obs)
    html = f"""<!DOCTYPE html><html><head><title>424B2</title></head><body>
<p><b>{BANNER}</b></p>
<p>Filed Pursuant to Rule 424(b)(2)</p>
{head}
<h1>Aldermoor Bank N.A.</h1>
<p>Contingent Coupon Notes Linked to the Least Performing of the S&amp;P 500&reg; Index and the Russell 2000&reg; Index due {fmt_date(maturity)}</p>
<h2>Key Terms</h2>
<table>
<tr><td>Issuer:</td><td>Aldermoor Bank N.A.</td></tr>
<tr><td>CUSIP / ISIN:</td><td>{cus} / {isin}</td></tr>
<tr><td>Currency:</td><td>U.S. dollars</td></tr>
<tr><td>Principal Amount:</td><td>$1,000 per note</td></tr>
<tr><td>Pricing Date:</td><td>{fmt_date(pricing) if not preliminary else "Expected to be " + fmt_date(pricing)}</td></tr>
<tr><td>Original Issue Date:</td><td>{fmt_date(bday(pricing + timedelta(days=5)))}</td></tr>
<tr><td>Final Valuation Date:</td><td>{fmt_date(final_val)}</td></tr>
<tr><td>Maturity Date:</td><td>{fmt_date(maturity)}</td></tr>
<tr><td>Contingent Coupon Rate:</td><td>{rate}</td></tr>
<tr><td>Contingent Coupon:</td><td>For each quarterly Coupon Observation Date on which the Closing Level of each Underlying is greater than or equal to its Coupon Barrier, {cpn_text}. If the Closing Level of any Underlying is less than its Coupon Barrier, no Contingent Coupon will be paid for that quarter.</td></tr>
{memory_row}
<tr><td>Coupon Barrier:</td><td>For each Underlying, 70.00% of its Initial Level</td></tr>
<tr><td>Downside Barrier:</td><td>For each Underlying, 60.00% of its Initial Level</td></tr>
<tr><td>Initial Level:</td><td>For each Underlying, its Closing Level on the Pricing Date, as specified in the table below</td></tr>
<tr><td>Early Redemption:</td><td>Not applicable. The notes are not subject to automatic or optional early redemption.</td></tr>
</table>
<h2>Underlyings</h2>
<table>
<tr><th>Underlying</th><th>Bloomberg Ticker</th><th>Initial Level</th><th>Coupon Barrier</th><th>Downside Barrier</th></tr>
{u_rows}
</table>
<h2>Coupon Observation Dates and Coupon Payment Dates</h2>
<table><tr><th>Coupon Observation Date</th><th>Coupon Payment Date</th></tr>{o_rows}</table>
<h2>Payment at Maturity</h2>
<p>If the Final Level of the Least Performing Underlying is greater than or equal to its Downside Barrier, you will receive at maturity $1,000 per $1,000 principal amount plus the final Contingent Coupon, if payable.</p>
<p>If the Final Level of the Least Performing Underlying is less than its Downside Barrier, you will receive at maturity $1,000 &times; (Final Level / Initial Level) of the Least Performing Underlying. You will lose 1% of the principal amount for each 1% decline, and you could lose your entire investment.</p>
<p>The Least Performing Underlying is the Underlying with the lowest Underlying Return, where the Underlying Return of each Underlying equals (Final Level - Initial Level) / Initial Level, calculated for that Underlying using its own Initial Level.</p>
<h2>Selected Risk Considerations</h2>
<p>The notes do not guarantee any return of principal. You will not participate in any appreciation of any Underlying.</p>
</body></html>"""
    truth = {
        "identifier": cus, "issuer": "Aldermoor Bank N.A.", "currency": "USD",
        "pricing_date": pricing.isoformat(), "maturity": maturity.isoformat(),
        "structure": "contingent_coupon", "coupon_rate_pct": 7.25, "coupon_frequency": 4,
        "periodic_coupon_pct": 1.8125, "coupon_barrier_pct": 70.0, "downside_barrier_pct": 60.0,
        "call_trigger_pct": None, "n_observations": 8,
        "underlyings": [{"ticker": t, "initial_level": lvl} for _, t, lvl in unders],
        "aggregation": "worst_of",
    }
    return html, truth


# ---------------------------------------------------------------------------
# Kestrel (issuer B): <p><b> headings, "Trade Date", "Interest Barrier", "Trigger Value", "Review Dates"
# ---------------------------------------------------------------------------
def kestrel_ac(cus: str, *, trade: date, months_step: int, n_reviews: int, rate: float, unders,
               interest_barrier: float, trigger: float, call_value: float, first_call: int,
               include_payoff=True, series="K-2291") -> tuple[str, dict]:
    reviews = schedule(trade, months_step, n_reviews)
    maturity = reviews[-1][1]
    freq = 12 // months_step
    periodic = rate / freq
    per_word = {1: "month", 3: "quarter"}[months_step]
    isin = isin_from_cusip(cus)
    u_rows = "".join(
        f"<tr><td>{n}</td><td>{t}</td><td>{money(l)}</td><td>{money(l * interest_barrier / 100)}</td>"
        f"<td>{money(l * trigger / 100)}</td></tr>" for n, t, l in unders)
    r_rows = "".join(
        f"<tr><td>{fmt_date(o)}</td><td>{fmt_date(p)}</td><td>{'Yes' if first_call <= i < n_reviews else 'No'}</td></tr>"
        for i, (o, p) in enumerate(reviews, start=1))
    names = ", ".join(n for n, _, _ in unders[:-1]) + " and " + unders[-1][0]
    payoff = f"""<p><b>Payment at Maturity</b></p>
<p>If the notes have not been automatically called and the Final Value of each Underlying is greater than or equal to its Trigger Value, you will receive a cash payment, for each $1,000 principal amount note, equal to (a) $1,000 plus (b) the Contingent Interest Payment applicable to the final Review Date, if any.</p>
<p>If the notes have not been automatically called and the Final Value of any Underlying is less than its Trigger Value, at maturity you will lose 1% of the principal amount of your notes for every 1% that the Final Value of the Least Performing Underlying is less than its Initial Value, and your payment will equal $1,000 + ($1,000 &times; Least Performing Underlying Return).</p>
<p>Underlying Return, for each Underlying, equals (Final Value - Initial Value) / Initial Value. The Least Performing Underlying is the Underlying with the lowest Underlying Return.</p>""" if include_payoff else ""
    html = f"""<html><body>
<div><p><b>{BANNER}</b></p></div>
<div><p>Pricing supplement dated {fmt_date(trade)} to the prospectus and prospectus supplement. Registration Statement No. 333-000000. Filed pursuant to Rule 424(b)(2).</p></div>
<div><p>KESTREL FINANCIAL CORP.</p><p>Series {series} Auto Callable Contingent Interest Notes Linked to the Lesser Performing of {names}</p></div>
<p><b>Summary of Terms</b></p>
<table>
<tr><td>Issuer</td><td>Kestrel Financial Corp.</td></tr>
<tr><td>CUSIP</td><td>{cus}</td></tr>
<tr><td>ISIN</td><td>{isin}</td></tr>
<tr><td>Denominations</td><td>$1,000 and integral multiples of $1,000 in excess thereof (U.S. dollar denominated)</td></tr>
<tr><td>Trade Date</td><td>{fmt_date(trade)}</td></tr>
<tr><td>Original Issue Date (Settlement Date)</td><td>{fmt_date(bday(trade + timedelta(days=3)))}</td></tr>
<tr><td>Stated Maturity Date</td><td>{fmt_date(maturity)}, subject to postponement</td></tr>
<tr><td>Contingent Interest Rate</td><td>{rate:.2f}% per annum, payable at a rate of {periodic:.4f}% per {per_word}</td></tr>
<tr><td>Contingent Interest Payment</td><td>If the notes have not been automatically called and the closing value of each Underlying on any Review Date is greater than or equal to its Interest Barrier, you will receive on the related Interest Payment Date for each $1,000 principal amount note a Contingent Interest Payment equal to ${periodic * 10:.2f} (equivalent to a Contingent Interest Rate of {rate:.2f}% per annum, payable at a rate of {periodic:.4f}% per {per_word}). If the closing value of any Underlying on a Review Date is less than its Interest Barrier, no Contingent Interest Payment will be made with respect to that Review Date.</td></tr>
<tr><td>Interest Barrier</td><td>With respect to each Underlying, {interest_barrier:.2f}% of its Initial Value</td></tr>
<tr><td>Trigger Value</td><td>With respect to each Underlying, {trigger:.2f}% of its Initial Value</td></tr>
<tr><td>Call Value</td><td>With respect to each Underlying, {call_value:.2f}% of its Initial Value</td></tr>
<tr><td>Automatic Call</td><td>If the closing value of each Underlying on any Review Date marked as autocall eligible below is greater than or equal to its Call Value, the notes will be automatically called for a cash payment, for each $1,000 principal amount note, equal to (a) $1,000 plus (b) the Contingent Interest Payment applicable to that Review Date, payable on the applicable Call Settlement Date. No further payments will be made on the notes after they have been automatically called.</td></tr>
<tr><td>Initial Value</td><td>With respect to each Underlying, its closing value on the Trade Date, as set forth below</td></tr>
</table>
<p><b>The Underlyings</b></p>
<table>
<tr><td>Underlying</td><td>Bloomberg Ticker</td><td>Initial Value</td><td>Interest Barrier</td><td>Trigger Value</td></tr>
{u_rows}
</table>
<p><b>Review Dates</b></p>
<table><tr><td>Review Date</td><td>Interest Payment Date / Call Settlement Date</td><td>Autocall eligible</td></tr>{r_rows}</table>
{payoff}
<p><b>Additional Risk Factors</b></p>
<p>You may lose some or all of your principal. The notes are subject to the credit risk of Kestrel Financial Corp.</p>
</body></html>"""
    truth = {
        "identifier": cus, "issuer": "Kestrel Financial Corp.", "currency": "USD",
        "pricing_date": trade.isoformat(), "maturity": maturity.isoformat(),
        "structure": "autocallable_contingent_coupon", "coupon_rate_pct": rate, "coupon_frequency": freq,
        "periodic_coupon_pct": round(periodic, 6), "coupon_barrier_pct": interest_barrier,
        "downside_barrier_pct": trigger, "call_trigger_pct": call_value, "n_observations": n_reviews,
        "n_call_observations": n_reviews - first_call,
        "underlyings": [{"ticker": t, "initial_level": l} for _, t, l in unders],
        "aggregation": "worst_of",
    }
    return html, truth


# ---------------------------------------------------------------------------
# Aldermoor buffered participation note as a PDF
# ---------------------------------------------------------------------------
def aldermoor_buffered_pdf(path: Path, cus: str) -> dict:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    pricing, maturity = date(2025, 6, 6), date(2029, 6, 11)
    isin = isin_from_cusip(cus)
    pages = [
        [BANNER, "Filed Pursuant to Rule 424(b)(2)",
         f"Pricing Supplement No. 1,377 dated {fmt_date(pricing)}", "Aldermoor Bank N.A.",
         "Buffered Participation Notes Linked to the EURO STOXX 50(R) Index", "",
         "Key Terms",
         "Issuer: Aldermoor Bank N.A.",
         f"CUSIP / ISIN: {cus} / {isin}",
         "Currency: U.S. dollars",
         "Principal Amount: $1,000 per note",
         f"Pricing Date: {fmt_date(pricing)}",
         f"Maturity Date: {fmt_date(maturity)}",
         "Underlying: EURO STOXX 50(R) Index (Bloomberg ticker: SX5E)",
         "Initial Level: 5,430.17, the Closing Level of the Underlying on the Pricing Date",
         "Upside Participation Rate: 150.00%",
         "Maximum Return: 32.00% (maximum payment at maturity of $1,320.00 per $1,000 principal amount)",
         "Buffer Amount: 15.00%",
         "Buffer Level: 85.00% of the Initial Level",
         "Contingent Coupon: Not applicable. The notes do not pay interest.",
         "Early Redemption: Not applicable."],
        ["Payment at Maturity",
         "If the Final Level is greater than the Initial Level, you will receive at maturity",
         "$1,000 + ($1,000 x the lesser of (i) Underlying Return x Upside Participation Rate and (ii) Maximum Return).",
         "If the Final Level is equal to or less than the Initial Level but greater than or equal to the Buffer Level,",
         "you will receive at maturity $1,000 per $1,000 principal amount.",
         "If the Final Level is less than the Buffer Level, you will receive at maturity",
         "$1,000 + [$1,000 x (Underlying Return + Buffer Amount)].",
         "You will lose 1% of the principal amount for every 1% that the Final Level declines below the Buffer Level.",
         "Underlying Return = (Final Level - Initial Level) / Initial Level."],
    ]
    c = canvas.Canvas(str(path), pagesize=letter)
    for lines in pages:
        y = 750
        for ln in lines:
            c.setFont("Helvetica", 9)
            c.drawString(40, y, ln)
            y -= 14
        c.showPage()
    c.save()
    return {
        "identifier": cus, "issuer": "Aldermoor Bank N.A.", "currency": "USD",
        "pricing_date": pricing.isoformat(), "maturity": maturity.isoformat(),
        "structure": "buffered_participation", "coupon_rate_pct": None, "coupon_frequency": None,
        "periodic_coupon_pct": None, "coupon_barrier_pct": None, "downside_barrier_pct": None,
        "call_trigger_pct": None, "participation_pct": 150.0, "max_return_pct": 32.0, "buffer_pct": 15.0,
        "underlyings": [{"ticker": "SX5E", "initial_level": 5430.17}], "aggregation": "single",
    }


def image_only_pdf(path: Path) -> None:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=letter)
    for i in range(30):
        c.rect(40, 700 - i * 20, 500, 10, fill=1)  # looks like text lines in a scan; no text layer
    c.showPage()
    c.save()


def main() -> None:
    for d in ("reviewed", "holdout", "negative", "expected"):
        (FX / d).mkdir(parents=True, exist_ok=True)
    ids = {
        "A-CC-001": cusip("01458XAB"), "A-BUF-001": cusip("01458XAC"),
        "B-AC-001": cusip("48812KCD"), "B-AC-002": cusip("48812KCE"),
        "B-AC-NOPAYOFF": cusip("48812KCF"), "A-CC-MEMORY": cusip("01458XAD"),
    }
    manifest = []

    html, t = aldermoor_cc(ids["A-CC-001"])
    (FX / "reviewed/A-CC-001.html").write_text(html); t["file"] = "reviewed/A-CC-001.html"
    (FX / "expected/A-CC-001.json").write_text(json.dumps(t, indent=2))

    t = aldermoor_buffered_pdf(FX / "reviewed/A-BUF-001.pdf", ids["A-BUF-001"]); t["file"] = "reviewed/A-BUF-001.pdf"
    (FX / "expected/A-BUF-001.json").write_text(json.dumps(t, indent=2))

    b1 = dict(trade=date(2025, 4, 22), months_step=1, n_reviews=24, rate=9.00,
              unders=[("Nasdaq-100 Index&reg;", "NDX", 19412.67), ("S&amp;P 500&reg; Index", "SPX", 5287.76),
                      ("Russell 2000&reg; Index", "RTY", 1919.83)],
              interest_barrier=65.0, trigger=55.0, call_value=100.0, first_call=6)
    html, t = kestrel_ac(ids["B-AC-001"], **b1)
    (FX / "reviewed/B-AC-001.html").write_text(html); t["file"] = "reviewed/B-AC-001.html"
    (FX / "expected/B-AC-001.json").write_text(json.dumps(t, indent=2))

    # held-back note: different terms, quarterly, two underliers
    html, t = kestrel_ac(ids["B-AC-002"], trade=date(2025, 7, 15), months_step=3, n_reviews=8, rate=10.40,
                         unders=[("Nasdaq-100 Index&reg;", "NDX", 22884.50), ("Russell 2000&reg; Index", "RTY", 2205.89)],
                         interest_barrier=70.0, trigger=60.0, call_value=100.0, first_call=2, series="K-2340")
    (FX / "holdout/B-AC-002.html").write_text(html); t["file"] = "holdout/B-AC-002.html"
    (FX / "expected/B-AC-002.json").write_text(json.dumps(t, indent=2))

    # negatives
    html, _ = aldermoor_cc(ids["A-CC-001"], preliminary=True)
    (FX / "negative/A-CC-001-PRELIM.html").write_text(html)
    manifest.append(("negative/A-CC-001-PRELIM.html", ids["A-CC-001"], "preliminary_document"))

    manifest.append(("reviewed/A-CC-001.html", ids["B-AC-001"], "identifier_mismatch"))

    html, _ = kestrel_ac(ids["B-AC-NOPAYOFF"], **b1, include_payoff=False, series="K-2299")
    (FX / "negative/B-AC-NOPAYOFF.html").write_text(html)
    manifest.append(("negative/B-AC-NOPAYOFF.html", ids["B-AC-NOPAYOFF"], "missing_formula_evidence"))

    html, _ = aldermoor_cc(ids["A-CC-001"], maturity_shift_days=1, title_no="1,204 (amended)")
    (FX / "negative/A-CC-001-CORRECTED.html").write_text(html)
    manifest.append(("negative/A-CC-001-CORRECTED.html", ids["A-CC-001"], "document_conflict"))

    html, _ = aldermoor_cc(ids["A-CC-MEMORY"], memory=True)
    (FX / "negative/A-CC-MEMORY.html").write_text(html)
    manifest.append(("negative/A-CC-MEMORY.html", ids["A-CC-MEMORY"], "unsupported_term"))

    image_only_pdf(FX / "negative/SCANNED.pdf")
    manifest.append(("negative/SCANNED.pdf", ids["A-BUF-001"], "unreadable_text"))

    (FX / "negative/expected_review.json").write_text(json.dumps(
        [{"file": f, "expected_identifier": i, "expected_code": c} for f, i, c in manifest], indent=2))

    with open(FX / "manifest.csv", "w") as fh:
        fh.write("file,expected_identifier,source_url\n")
        for k in ("A-CC-001.html", "A-BUF-001.pdf", "B-AC-001.html"):
            fh.write(f"reviewed/{k},{ids[k.split('.')[0]]},\n")
        for f, i, _ in manifest:
            fh.write(f"{f},{i},\n")
    print("fixtures written:", ", ".join(f"{k}={v}" for k, v in ids.items()))


if __name__ == "__main__":
    main()
