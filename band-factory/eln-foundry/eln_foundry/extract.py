"""Evidence-backed extraction of ELN terms from one document.

The same `extract()` is used by single-document analysis, batch intake, the CLI and the UI.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from . import PARSER_VERSION
from . import formulas as F
from . import identifiers as ids
from . import profiles as P
from .ingest import Document, Line
from .models import (ABSENT, EXTRACTED, INAPPLICABLE, UNRESOLVED, Evidence, Field, Record, ReviewItem,
                     Underlying)
from .rules import CallRule, CouponRule, Observation, PayoffRule, to_dict

# --------------------------------------------------------------------------- parsing helpers
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], start=1)}
DATE_RE = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
                     r"\s+(\d{1,2}),\s+(\d{4})\b", re.I)
DMY_RE = re.compile(r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December),?\s+(\d{4})\b", re.I)
ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
PCT_RE = re.compile(r"(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*%")
NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\w%])")
TBD_RE = re.compile(r"\[\s*[●•]\s*\]|\bto be determined\b|\bTBD\b", re.I)

# Preliminary markers are matched per line. "Preliminary pricing supplement" only counts as a title at the start
# of a line; final 424B2s routinely *refer to* "the preliminary pricing supplement dated ...".
PRELIM_MARKERS = [r"^\W*subject to completion", r"^\W*(subject to completion\.?\s*)?preliminary (pricing supplement|terms)\b",
                  r"is not complete and may be changed", r"\[\s*[●•]\s*\]", r"to be determined on the (pricing|trade) date"]
FINAL_MARKERS = [r"pricing supplement (no\.\s*[\d,]+\s*)?(\([^)]*\)\s*)?dated", r"final terms", r"filed pursuant to rule 424\(b\)"]

UNSUPPORTED_PATTERNS = {
    r"\bmemory coupon\b|\bmemory feature\b|previously unpaid contingent": "memory coupon",
    r"on any (trading|scheduled trading) day during the term|observed (daily|continuously)": "continuous/daily barrier observation",
    r"\blookback\b": "lookback observation",
    r"redeem the notes, in whole .{0,40}at our option|issuer call": "issuer optional redemption",
    r"\bdigital\b|\bbinary\b": "digital payoff",
}

OP_PHRASES = [
    (r"greater than or equal to|equal to or greater than|at or above|equal to or above|at least equal to|not less than|no less than", ">="),
    (r"less than or equal to|equal to or less than|at or below|equal to or below", "<="),
    (r"greater than|above", ">"),
    (r"less than|below", "<"),
]


def norm_label(s: str) -> str:
    s = s.replace("®", "").replace("(R)", "").replace("&reg;", "")
    return re.sub(r"\s+", " ", s.strip().rstrip(":").strip()).lower()


def parse_date(s: str) -> str | None:
    m = DATE_RE.search(s or "")
    if m:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"
    m = DMY_RE.search(s or "")
    if m:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    m = ISO_RE.search(s or "")
    return m.group(0) if m else None


def parse_pct(s: str) -> float | None:
    m = PCT_RE.search(s or "")
    return float(m.group(1).replace(",", "")) if m else None


def parse_num(s: str) -> float | None:
    m = NUM_RE.search(s or "")
    return float(m.group(1).replace(",", "")) if m else None


def op_near(text: str, term: str, allowed: tuple[str, ...] | None = None) -> str | None:
    """First comparison phrase directly governing `term`. `allowed` restricts the operators that
    count: a payment condition (coupon, call) must be >= or >; a "less than" clause there describes
    the NON-payment branch and must never be taken as the payment condition."""
    for phrase, op in OP_PHRASES:
        if allowed and op not in allowed:
            continue
        if re.search(rf"(?:{phrase})\s+(?:(?:its|the|their|each|respective)\s+)*{re.escape(term)}", text, re.I):
            return op
    return None


# --------------------------------------------------------------------------- document access
class View:
    def __init__(self, doc: Document, profile: P.IssuerProfile, hints: dict[str, list[str]]):
        self.doc, self.profile, self.hints = doc, profile, hints
        self.hint_hits: list[str] = []

    def labels(self, canonical: str) -> list[str]:
        own = self.profile.labels_for(canonical)
        return own + [h for h in self.hints.get(canonical, []) if h not in own]

    def kv(self, canonical: str) -> list[tuple[Line, str, str]]:
        """All (line, label, value) pairs whose label matches the field, in label-priority order."""
        out = []
        for label in self.labels(canonical):
            nl = norm_label(label)
            for line in self.doc.lines:
                cand = None
                if line.cells and len(line.cells) == 2:
                    cand = (line.cells[0], line.cells[1])
                elif not line.cells and ":" in line.text:
                    k, v = line.text.split(":", 1)
                    if len(k) <= 60:
                        cand = (k, v.strip())
                if cand and norm_label(cand[0]) == nl:
                    out.append((line, label, cand[1]))
                    if label in self.hints.get(canonical, []) and label not in self.profile.labels_for(canonical):
                        self.hint_hits.append(f"{canonical}<-{label}")
            if out:
                return out
        return out

    def tables(self) -> list[list[Line]]:
        """Group consecutive table rows (same locator, same cell count) into tables."""
        groups, cur = [], []
        for line in self.doc.lines:
            if line.cells and len(line.cells) >= 2 and cur and cur[-1].locator == line.locator \
                    and len(cur[-1].cells) == len(line.cells):
                cur.append(line)
            else:
                if cur:
                    groups.append(cur)
                cur = [line] if line.cells and len(line.cells) >= 2 else []
        if cur:
            groups.append(cur)
        return groups

    def section_lines(self, headings: list[str]) -> list[Line]:
        hs = [h.lower() for h in headings]
        out = [l for l in self.doc.lines if any(f"'{h}" in l.locator.lower() for h in hs)]
        if out:
            return out
        # PDFs: heading is a line; take following lines on the same page
        for i, l in enumerate(self.doc.lines):
            if norm_label(l.text) in hs:
                return [x for x in self.doc.lines[i + 1:] if x.locator == l.locator]
        return []


# --------------------------------------------------------------------------- main entry
def extract(doc: Document, expected_identifier: str, *, source_url: str | None = None,
            hints: dict[str, list[str]] | None = None) -> Record:
    rec = Record(
        record_id=uuid.uuid4().hex[:12],
        expected_identifier=(expected_identifier or "").strip().upper(),
        document_sha256=doc.sha256,
        parser_version=PARSER_VERSION,
        filename=doc.filename,
        source_url=source_url or None,
        processed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    flag = lambda code, detail, field=None, *ev: rec.review.append(ReviewItem(code, detail, field, list(ev)))

    if not doc.readable:
        flag("unreadable_text", doc.note or "document text could not be read")
        return rec

    text = doc.full_text
    profile = P.detect(text) or P.generic()
    rec.issuer_profile = profile.key
    if not profile.supported:
        flag("unsupported_issuer", "issuer not in a reviewed terminology profile; generic labels used")
    v = View(doc, profile, hints or {})

    _status(rec, v, flag)
    _identifier(rec, v, flag)
    _basic_fields(rec, v, flag)
    _structure(rec, v, flag)
    _underlyings(rec, v, flag)
    obs = _schedule(v)
    _coupon(rec, v, obs, flag)
    _call(rec, v, obs, flag)
    _payoff(rec, v, flag)
    _unsupported(rec, v, flag)
    _finalise(rec, flag)
    rec.memory_hints_used = sorted(set(v.hint_hits))
    return rec


# --------------------------------------------------------------------------- steps
def _status(rec, v: View, flag):
    text = v.doc.full_text
    prelim = [m for m in PRELIM_MARKERS if any(re.search(m, l.text, re.I) for l in v.doc.lines)]
    final = [m for m in FINAL_MARKERS if re.search(m, text, re.I)]
    ev = []
    for line in v.doc.lines:
        if any(re.search(m, line.text, re.I) for m in (prelim or final)):
            ev.append(Evidence.of(line))
            break
    if prelim:
        rec.document_status = "preliminary"
        flag("preliminary_document", "document is preliminary (terms not final)", "document_status", *ev)
    elif final:
        rec.document_status = "final"
    else:
        rec.document_status = "unknown"
        flag("unknown_document_status", "no final pricing-supplement marker found", "document_status")
    rec.fields["document_status"] = Field.ok(rec.document_status, *ev) if ev else Field.unresolved("no status marker")


def _identifier(rec, v: View, flag):
    exp = rec.expected_identifier
    exp_kind = ids.kind_of(exp)
    if exp_kind is None:
        flag("uncertain_identifier", f"expected identifier {exp!r} fails CUSIP/ISIN check-digit validation", "identifier")
    exp_cusip = exp if exp_kind == "CUSIP" else (ids.cusip_from_isin(exp) if exp_kind == "ISIN" else None)

    found_cusips, found_isins, ev = {}, {}, []
    lines = [l for l, _, _ in v.kv("identifier")] + [l for l in v.doc.lines if re.search(r"\b(CUSIP|ISIN)\b", l.text)]
    seen = set()
    for line in lines:
        if id(line) in seen:
            continue
        seen.add(id(line))
        for tok in re.findall(r"\b[0-9A-Z]{9,12}\b", line.text.upper()):
            if len(tok) == 9 and ids.is_valid_cusip(tok):
                found_cusips.setdefault(tok, line)
            elif len(tok) == 12 and ids.is_valid_isin(tok):
                found_isins.setdefault(tok, line)
    isin_cusips = {ids.cusip_from_isin(i) for i in found_isins} - {None}
    all_cusips = set(found_cusips) | isin_cusips

    if not all_cusips:
        flag("uncertain_identifier", "no valid CUSIP/ISIN found in the document", "identifier")
        rec.fields["identifier"] = Field.unresolved("not found")
    elif len(all_cusips) > 1:
        flag("document_conflict", f"document contains several identifiers: {sorted(all_cusips)}", "identifier",
             *[Evidence.of(l) for l in found_cusips.values()])
        rec.fields["identifier"] = Field.unresolved("multiple identifiers")
    else:
        cus = next(iter(all_cusips))
        line = found_cusips.get(cus) or next(iter(found_isins.values()))
        ev = [Evidence.of(line)]
        if exp_cusip and exp_cusip != cus:
            flag("identifier_mismatch", f"expected {exp} but document identifies {cus}", "identifier", *ev)
            rec.fields["identifier"] = Field.unresolved(f"document shows {cus}; expected {exp}", *ev)
        elif exp_kind:
            rec.fields["identifier"] = Field.ok(cus, *ev, note="matches expected identifier")
    isin = next(iter(found_isins), None)
    rec.fields["isin"] = Field.ok(isin, Evidence.of(found_isins[isin])) if isin else Field.absent("no ISIN stated")


def _first(v: View, canonical: str, parse, flag, rec, required=True, name=None):
    name = name or canonical
    hits = v.kv(canonical)
    vals = []
    for line, _, value in hits:
        if TBD_RE.search(value):
            continue
        pv = parse(value)
        if pv is not None:
            vals.append((pv, line))
    if not vals:
        f = Field.unresolved(f"no parseable {name}", *[Evidence.of(l) for l, _, _ in hits]) if required \
            else Field.absent(f"{name} not stated")
        rec.fields[name] = f
        return None
    distinct = {pv for pv, _ in vals}
    if len(distinct) > 1:
        flag("document_conflict", f"{name} has conflicting values {sorted(map(str, distinct))}", name,
             *[Evidence.of(l) for _, l in vals])
        rec.fields[name] = Field.unresolved("conflicting values", *[Evidence.of(l) for _, l in vals])
        return None
    pv, line = vals[0]
    rec.fields[name] = Field.ok(pv, Evidence.of(line))
    return pv


def _currency(value: str) -> str | None:
    v = value.lower()
    if re.search(r"u\.s\. dollar|us dollar|\busd\b|united states dollar", v) or re.search(r"^\s*\$|\$\d", value):
        return "USD"
    if re.search(r"\beuro\b|\beur\b|€", v):
        return "EUR"
    if re.search(r"pound sterling|\bgbp\b|£", v):
        return "GBP"
    if re.search(r"\bjpy\b|japanese yen", v):
        return "JPY"
    return None


def _basic_fields(rec, v: View, flag):
    hits = v.kv("issuer")
    if hits:
        line, _, value = hits[0]
        rec.fields["issuer"] = Field.ok(value.strip(), Evidence.of(line))
    else:
        rec.fields["issuer"] = Field.unresolved("issuer label not found")
    _first(v, "currency", _currency, flag, rec)
    _first(v, "pricing_date", parse_date, flag, rec)
    _first(v, "maturity", parse_date, flag, rec)


def _structure(rec, v: View, flag):
    t = v.doc.full_text.lower()
    call_kv = v.kv("call_terms")
    call_na = any(re.match(r"\s*not applicable", val, re.I) for _, _, val in call_kv)
    has_call = (bool(v.kv("call_trigger")) or "automatically called" in t) and not call_na
    cpn_kv = v.kv("coupon_payment") + v.kv("coupon_rate")
    cpn_na = bool(cpn_kv) and all(re.match(r"\s*not applicable", val, re.I) for _, _, val in cpn_kv)
    has_cc = ("contingent coupon" in t or "contingent interest" in t) and not cpn_na
    has_buf = "buffer" in t and "participation" in t
    if has_buf and not has_cc:
        rec.structure = "buffered_participation"
    elif has_cc and has_call:
        rec.structure = "autocallable_contingent_coupon"
    elif has_cc:
        rec.structure = "contingent_coupon"
    else:
        rec.structure = None
        flag("unsupported_term", "structure not recognised as contingent coupon, autocallable, or buffered participation")


def _underlyings(rec, v: View, flag):
    init_labels = [norm_label(x) for x in v.labels("initial_level")]
    for tbl in v.tables():
        head = [norm_label(c) for c in tbl[0].cells]
        if not head or not head[0].startswith(tuple(norm_label(x) for x in v.labels("underlying"))):
            continue
        ci = next((i for i, h in enumerate(head) if h in init_labels), None)
        if ci is None:
            continue
        ti = next((i for i, h in enumerate(head) if "ticker" in h), None)
        for row in tbl[1:]:
            name = row.cells[0].replace("®", "").strip()
            raw = row.cells[ci]
            level = None if TBD_RE.search(raw) else parse_num(raw)
            rec.underlyings.append(Underlying(name, row.cells[ti] if ti is not None else None, level,
                                              [Evidence.of(row)]))
            if level is None:
                flag("unresolved_field", f"initial level for {name} not stated", "initial_level", Evidence.of(row))
        # cross-check per-underlier barrier columns against the stated percentages later
        rec.rules["_barrier_columns"] = {h: i for i, h in enumerate(head)}
        rec.rules["_underlying_rows"] = [r.cells for r in tbl[1:]]
        break
    if not rec.underlyings:  # single underlier in key-value form
        u = v.kv("underlying")
        lv = v.kv("initial_level")
        if u:
            line, _, value = u[0]
            m = re.search(r"ticker:?\s*([A-Z0-9.]+)", value, re.I)
            name = re.sub(r"\s*\([^()]*\)\s*$", "", value.replace("(R)", "").replace("®", "")).strip()
            level, ev = None, [Evidence.of(line)]
            if lv and not TBD_RE.search(lv[0][2]):
                level = parse_num(lv[0][2])
                ev.append(Evidence.of(lv[0][0]))
            rec.underlyings.append(Underlying(name, m.group(1) if m else None, level, ev))
            if level is None:
                flag("unresolved_field", "initial level not stated", "initial_level", *ev)
    if not rec.underlyings:
        flag("unresolved_field", "no underlyings found", "underlyings")
    rec.fields["number_of_underlyings"] = Field.ok(len(rec.underlyings), *[u.evidence[0] for u in rec.underlyings]) \
        if rec.underlyings else Field.unresolved("no underlyings")


def _schedule(v: View) -> list[tuple[Observation, Line]]:
    date_heads = [norm_label(h) for h in P.SCHEDULE_DATE_HEADERS]
    flag_heads = [norm_label(h) for h in P.CALL_FLAG_HEADERS]
    for tbl in v.tables():
        head = [norm_label(c) for c in tbl[0].cells]
        if head[0] not in date_heads:
            continue
        fi = next((i for i, h in enumerate(head) if h in flag_heads), None)
        out = []
        for row in tbl[1:]:
            od = parse_date(row.cells[0])
            if not od:
                continue
            pd = parse_date(row.cells[1]) if len(row.cells) > 1 else None
            callable_ = bool(fi is not None and re.match(r"\s*(yes|y|x)\b", row.cells[fi], re.I))
            out.append((Observation(od, pd, True, callable_), row))
        if out:
            return out
    return []


def _freq(text: str) -> int | None:
    t = text.lower()
    if re.search(r"\bmonthly\b|per month", t):
        return 12
    if re.search(r"\bquarterly\b|per quarter", t):
        return 4
    if re.search(r"semi-?annual(ly)?\b|per semi-?annual", t):
        return 2
    if re.search(r"\bannually\b|per year\b", t):
        return 1
    return None


ANNUAL_RE = re.compile(r"per annum|\bp\.\s?a\.?(?!\w)|\bper year\b|\bannual(ized|ised)? rate\b|\bannually\b", re.I)
FRACTION_WORDS = {"one-twelfth": 12, "one-fourth": 4, "one-quarter": 4, "one-half": 2}


def _aggregation(rec, v: View, flag) -> str:
    if len(rec.underlyings) <= 1:
        return "single"
    if re.search(r"least performing|lesser performing|worst performing|each underlying|any underlying",
                 v.doc.full_text, re.I):
        return "worst_of"
    flag("unsupported_term", "multiple underlyings without worst-of wording (basket?)", "underlyings")
    return "unknown"


def _coupon(rec, v: View, obs, flag):
    names = ["coupon_rate_pct", "coupon_frequency", "periodic_coupon_pct", "coupon_barrier_pct"]
    if rec.structure not in ("contingent_coupon", "autocallable_contingent_coupon"):
        for n in names:
            ev = [Evidence.of(l) for l, _, val in v.kv("coupon_payment") if re.match(r"\s*not applicable", val, re.I)]
            rec.fields[n] = Field(None, INAPPLICABLE, ev, "structure pays no coupon")
        return
    rate_hits = v.kv("coupon_rate")
    pay_hits = v.kv("coupon_payment")
    rate = None
    for line, _, value in rate_hits:
        if re.search(r"\bat least\b|\bminimum of\b", value, re.I) or TBD_RE.search(value):
            rec.fields["coupon_rate_pct"] = Field.unresolved("rate not final", Evidence.of(line))
            break
        if ANNUAL_RE.search(value) and parse_pct(value) is not None:
            rate = parse_pct(value)
            rec.fields["coupon_rate_pct"] = Field.ok(rate, Evidence.of(line), note="% per annum")
            break
    else:
        rec.fields["coupon_rate_pct"] = Field.unresolved("annual coupon rate not found",
                                                         *[Evidence.of(l) for l, _, _ in rate_hits])
    texts = [(l, val) for l, _, val in rate_hits + pay_hits]
    freq, fev = None, None
    for l, val in texts:
        freq = _freq(val)
        if freq:
            fev = l
            break
    rec.fields["coupon_frequency"] = Field.ok(freq, Evidence.of(fev), note="payments per year") if freq \
        else Field.unresolved("coupon frequency not stated")

    periodic, basis, pev = None, None, None
    statements = []  # every periodic-amount statement in the coupon rows, as % of principal
    for l, val in texts:
        for m in re.finditer(r"(\d+(?:\.\d+)?)%\s*(?:per (?:month|quarter|semi-annual period)|of the principal amount)", val, re.I):
            statements.append((float(m.group(1)), l))
        if "$1,000" in val:
            for m in re.finditer(r"\$(\d+(?:\.\d+)?)(?!,\d)\s*(?:\(|per \$1,000)", val):
                statements.append((float(m.group(1)) / 10.0, l))
    if statements:
        periodic, pev = statements[0]
        basis = "stated"
        distinct = sorted({round(x, 6) for x, _ in statements})
        if len(distinct) > 1:
            flag("document_conflict", f"periodic coupon stated inconsistently: {distinct} % of principal",
                 "periodic_coupon_pct", *[Evidence.of(l) for _, l in statements])
    if periodic is None and rate is not None and freq:
        for l, val in texts:
            for w, n in FRACTION_WORDS.items():
                if w in val.lower() and n == freq:
                    periodic, basis, pev = rate / freq, "document_convention", l
            if periodic is not None:
                break
    if periodic is not None:
        rec.fields["periodic_coupon_pct"] = Field.ok(round(periodic, 6), Evidence.of(pev),
                                                     note=f"% of principal per period ({basis})")
        if rate is not None and freq and abs(periodic * freq - rate) > 1e-6:
            flag("document_conflict", f"periodic coupon {periodic}% x {freq} != annual rate {rate}%",
                 "periodic_coupon_pct", Evidence.of(pev))
    else:
        rec.fields["periodic_coupon_pct"] = Field.unresolved("document does not state the periodic amount or convention")
        flag("missing_formula_evidence", "periodic coupon not supported by the document; not derived",
             "periodic_coupon_pct")

    barrier = _first(v, "coupon_barrier", parse_pct, flag, rec, name="coupon_barrier_pct")
    term = next((lab for _, lab, _ in v.kv("coupon_barrier")), "Coupon Barrier")
    op, oev = None, None
    for l, _, val in pay_hits:
        op = op_near(val, term, allowed=(">=", ">"))
        if op:
            oev = l
            break
    if not op:
        flag("missing_formula_evidence", f"comparison operator for {term} not stated", "coupon_barrier_pct")
    agg = _aggregation(rec, v, flag)
    _check_barrier_column(rec, term, barrier, flag)
    rule = CouponRule(annual_rate_pct=rate, frequency_per_year=freq, periodic_rate_pct=periodic,
                      periodic_basis=basis, barrier_pct=barrier, operator=op or "?", aggregation=agg,
                      observations=[o for o, _ in obs])
    if not obs:
        flag("missing_formula_evidence", "no coupon observation schedule found", "coupon_schedule")
    if freq and obs and rec.value("pricing_date") and rec.value("maturity"):
        pass  # schedule length is reported; tenor/frequency consistency is checked by the verifier report
    rec.rules["coupon"] = to_dict(rule)
    rec.rules["_coupon_operator_evidence"] = Evidence.of(oev).__dict__ if oev else None


def _check_barrier_column(rec, term, pct, flag):
    cols = rec.rules.get("_barrier_columns") or {}
    rows = rec.rules.get("_underlying_rows") or []
    ci = cols.get(norm_label(term))
    if ci is None or pct is None:
        return
    for u, row in zip(rec.underlyings, rows):
        lvl = parse_num(row[ci])
        if lvl is None or not u.initial_level:
            continue
        if abs(lvl / u.initial_level * 100 - pct) > 0.01:
            flag("document_conflict", f"{term} for {u.name}: {lvl} is {lvl / u.initial_level * 100:.3f}% of "
                                      f"initial, stated {pct}%", "barrier", *u.evidence)


def _call(rec, v: View, obs, flag):
    if rec.structure != "autocallable_contingent_coupon":
        ev = [Evidence.of(l) for l, _, val in v.kv("call_terms") if re.match(r"\s*not applicable", val, re.I)]
        rec.fields["call_trigger_pct"] = Field(None, INAPPLICABLE, ev, "not callable")
        rec.fields["call_schedule"] = Field(None, INAPPLICABLE, ev, "not callable")
        return
    trig = _first(v, "call_trigger", parse_pct, flag, rec, name="call_trigger_pct")
    term = next((lab for _, lab, _ in v.kv("call_trigger")), "Call Value")
    op = None
    for l, _, val in v.kv("call_terms"):
        op = op_near(val, term, allowed=(">=", ">"))
        if op:
            break
    if not op:
        flag("missing_formula_evidence", f"comparison operator for {term} not stated", "call_trigger_pct")
    calls = [(o, l) for o, l in obs if o.callable]
    if not calls:
        flag("missing_formula_evidence", "no call observation dates identified", "call_schedule")
        rec.fields["call_schedule"] = Field.unresolved("no callable dates")
    else:
        rec.fields["call_schedule"] = Field.ok([o.observation_date for o, _ in calls],
                                               *[Evidence.of(l) for _, l in calls[:3]],
                                               note=f"{len(calls)} call observation dates")
    agg = _aggregation(rec, v, lambda *a: None)
    rec.rules["call"] = to_dict(CallRule(trigger_pct=trig, operator=op or "?", aggregation=agg,
                                         observations=[o for o, _ in calls]))


def _payoff(rec, v: View, flag):
    lines = v.section_lines(P.PAYOFF_SECTIONS)
    agg = _aggregation(rec, v, lambda *a: None)
    if not lines:
        flag("missing_formula_evidence", "no maturity payoff section found", "maturity_payoff")
        rec.fields["maturity_payoff"] = Field.unresolved("payoff section missing")
        return
    joined = " ".join(l.text for l in lines)
    ev = [Evidence.of(l) for l in lines]
    if rec.structure == "buffered_participation":
        part = _first(v, "participation", parse_pct, flag, rec, name="participation_pct")
        buf = _first(v, "buffer", parse_pct, flag, rec, name="buffer_pct")
        cap = _first(v, "max_return", parse_pct, flag, rec, required=False, name="max_return_pct")
        bl = v.kv("buffer_level")
        if bl and buf is not None:
            blp = parse_pct(bl[0][2])
            if blp is not None and abs(blp - (100 - buf)) > 1e-6:
                flag("document_conflict", f"Buffer Level {blp}% inconsistent with Buffer Amount {buf}%",
                     "buffer_pct", Evidence.of(bl[0][0]))
        up_ok = re.search(r"lesser of", joined, re.I) and re.search(r"participation", joined, re.I)
        dn_ok = re.search(r"buffer amount\)|plus.*buffer|\+\s*buffer", joined, re.I)
        rate = 1.0 if re.search(r"lose 1% .{0,80}for every 1%", joined, re.I) else None
        if not (up_ok and dn_ok and rate):
            flag("missing_formula_evidence", "payoff section does not state the full buffered payoff",
                 "maturity_payoff", *ev)
            rec.fields["maturity_payoff"] = Field.unresolved("incomplete payoff text", *ev)
            return
        rule = PayoffRule(kind="buffered_participation", aggregation=agg, participation_pct=part,
                          max_return_pct=cap, buffer_pct=buf, downside_rate=rate)
    else:
        term = next((lab for _, lab, _ in v.kv("downside_barrier")), "Downside Barrier")
        bar = _first(v, "downside_barrier", parse_pct, flag, rec, name="downside_barrier_pct")
        _check_barrier_column(rec, term, bar, flag)
        loss_op = op_near(joined, term)
        if loss_op in (">=", ">"):  # the principal-protected branch was matched; find the loss branch
            loss_op = next((op for ph, op in OP_PHRASES if op in ("<", "<=")
                            and re.search(rf"(?:{ph})\s+(?:its\s+|the\s+)?{re.escape(term)}", joined, re.I)), None)
        loss_formula = re.search(r"final (level|value)\s*/\s*initial (level|value)|underlying return\)|"
                                 r"lose 1% .{0,120}for every 1%|for each 1% decline", joined, re.I)
        if not (loss_op and loss_formula):
            flag("missing_formula_evidence", f"payoff section does not state the loss rule relative to {term}",
                 "maturity_payoff", *ev)
            rec.fields["maturity_payoff"] = Field.unresolved("incomplete payoff text", *ev)
            return
        rule = PayoffRule(kind="barrier", aggregation=agg, downside_barrier_pct=bar, loss_operator=loss_op)
        for n in ("participation_pct", "buffer_pct", "max_return_pct"):
            rec.fields[n] = Field.na("not a participation note")
    rec.fields["maturity_payoff"] = Field.ok(rule.kind, *ev)
    rec.rules["payoff"] = to_dict(rule)
    if rec.structure == "buffered_participation":
        rec.fields["downside_barrier_pct"] = Field.na("buffered note: no barrier")


def _unsupported(rec, v: View, flag):
    for line in v.doc.lines:
        for pat, what in UNSUPPORTED_PATTERNS.items():
            if re.search(pat, line.text, re.I):
                if re.match(r"^[^|]*\|\s*not applicable", line.text, re.I):
                    continue
                flag("unsupported_term", f"{what} is not supported by parser {PARSER_VERSION}", None, Evidence.of(line))
                return


REQUIRED = {
    "contingent_coupon": ["issuer", "identifier", "currency", "pricing_date", "maturity", "coupon_rate_pct",
                          "coupon_frequency", "periodic_coupon_pct", "coupon_barrier_pct", "downside_barrier_pct",
                          "maturity_payoff"],
    "autocallable_contingent_coupon": ["issuer", "identifier", "currency", "pricing_date", "maturity",
                                       "coupon_rate_pct", "coupon_frequency", "periodic_coupon_pct",
                                       "coupon_barrier_pct", "downside_barrier_pct", "call_trigger_pct",
                                       "call_schedule", "maturity_payoff"],
    "buffered_participation": ["issuer", "identifier", "currency", "pricing_date", "maturity", "participation_pct",
                               "buffer_pct", "maturity_payoff"],
}


def _finalise(rec: Record, flag):
    rec.rules.pop("_barrier_columns", None)
    rec.rules.pop("_underlying_rows", None)
    flagged = {r.field for r in rec.review}
    for name in REQUIRED.get(rec.structure or "", []):
        f = rec.fields.get(name)
        if f is None:
            rec.fields[name] = f = Field.unresolved("not extracted")
        if f.status in (UNRESOLVED, ABSENT) and name not in flagged:
            f.status = UNRESOLVED
            flag("unresolved_field", f"{name}: {f.note or 'not found'}", name)
    for f in rec.fields.values():
        if f.status == EXTRACTED and not f.evidence:
            f.status = UNRESOLVED
            f.note = "extracted value without evidence"
    # formulas only from validated rules
    from .rules import from_dict
    c, k, p = from_dict("coupon", rec.rules.get("coupon")), from_dict("call", rec.rules.get("call")), \
        from_dict("payoff", rec.rules.get("payoff"))
    rec.formulas = {"CPN_FORMULA": F.coupon_formula(c) if c and c.operator != "?" else None,
                    "CALL_FORMULA": F.call_formula(k) if k and k.operator != "?" else None,
                    "PAYOFF_FORMULA": F.payoff_formula(p)}
