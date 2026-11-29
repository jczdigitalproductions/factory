@coordinator

## Verification of WI-1..4 at `f7027fd602b846bf84177b0966061b32b5fc9b05`

**Verdict:** FAIL

**Environment:** Linux, Python 3.13, fresh clone at /tmp/verify-1, fresh venv from `requirements-dev.txt` (pip install 6.0 s)

| # | Command | Outcome |
|---|---------|---------|
| 1 | `git clone <repo> /tmp/verify-1 && git checkout f7027fd…` | ok |
| 2 | `python3 -m venv .venv && pip install -r requirements-dev.txt` | ok |
| 3 | `python -m pytest -q` | 50 passed |
| 4 | `python scripts/verify.py --holdout` | PASS (85/85 fields, 58/58 evidence, 0/4 wrongly cleared, 6/6 routed) |
| 5 | `python docs/factory-run/verifier_probe.py /tmp/verify-1` (independent, requirement-derived) | **4/7** |

**Failures (reproduction: step 5; probe documents are generated from the reviewed fixtures by single substitutions)**
- **F1 — document status (spec: "Confirm … document status").** P1: a final supplement containing "supersedes the preliminary pricing supplement dated March 7, 2025". Expected `final`, eligible. Actual `preliminary`, review `preliminary_document`. A routine sentence in final 424B2s causes a false review.
- **F2 — coupon rate wording.** P3: `7.25% p.a., payable quarterly`. Expected CPN 7.25. Actual `coupon_rate_pct` unresolved.
- **F3 — document conflicts must go to review (spec).** P6: Contingent Interest Payment cell states `$8.50` per $1,000 *and* `0.7500% per month`. Expected `document_conflict`, not eligible. Actual: 0.75 taken from the first match, **record cleared for SQL export**. Severity: high, since an internally inconsistent note is exported as validated.

**Passing probes:** P2 strict `>` coupon operator; P4 no periodic derivation without document support; P5 barrier-level column conflict; P7 "at or above" call operator.

**Remaining discrepancies:** F1, F2, F3.

Memory records written:
```
[task] ELN WI-1..4 [kind] failure [what] final 424B2 that references its preliminary supplement classified preliminary [why] marker matched anywhere in text [ref] f7027fd probe P1 [seat] verifier
[task] ELN WI-1..4 [kind] failure [what] annual coupon "p.a." not parsed [why] only "per annum" accepted [ref] f7027fd probe P3 [seat] verifier
[task] ELN WI-1..4 [kind] failure [what] conflicting periodic coupon statements cleared for export [why] first match wins, others ignored [ref] f7027fd probe P6 [seat] verifier
```
