# ELN Foundry — verification report

**Accepted revision:** `acef73f32ee33fc8f5169988892ab80ecb7de54a` (parser 0.1.2). The numbers below were measured at `dbbc585` (0.1.1). For 0.1.2 and the three-way benchmark see `docs/benchmark/BENCHMARK.md` and `docs/factory-run/05-benchmark-fix-acef73f.md`.
**Verified from:** a fresh clone and a fresh virtualenv built only from `requirements-dev.txt` (Linux, Python 3.13)
**Run records:** `docs/factory-run/01…04` (verification → fix → re-verification → release decision)

## How this run was carried out (read this first)
This run used the factory's roles, handoff templates, and SHA discipline. It was executed by **one agent session playing all four seats in sequence**, not by four BAND Desktop seats, and there is no BAND room log for it. The Verifier steps ran against fresh clones (`/tmp/verify-1`, `/tmp/verify-2`) using independent probes derived from the requirement text. Re-run the dispatch in a BAND room (see `../factory/THIRD-APP.md`) to get a room log and `usage.json`.

**The held-back note is not blind.** `B-AC-002` was produced by the same fixture generator as the reviewed Kestrel note, so it shares that note's wording. It was excluded from development runs (`scripts/verify.py` without `--holdout`) and first run at the final verification of `f7027fd`. A truly held-back test needs a public pricing supplement that the Builder has never seen.

## Results at `dbbc585`
| Metric | Value | Denominator |
|---|---|---|
| Field accuracy | **85/85** | applicable fields compared across 4 notes (3 reviewed + 1 held back) |
| Field accuracy, held-back note only | **22/22** | B-AC-002 |
| Evidence coverage | **58/58** | extracted fields carrying a locator and an excerpt |
| Incorrect records cleared for export | **0/4** | SQL-eligible records with ≥1 wrong field |
| Review routing | **6/6** | negative cases routed with the expected code and **0** INSERTs |
| Independent verifier probes | **7/7** (were 4/7 at `f7027fd`) | wording-variant probes |
| Unit/integration tests | **54 passed** | `python -m pytest -q` |
| Runtime | **0.13 s total**, 0.004–0.074 s per note | 4 notes, extraction only |
| Model cost of extraction | **0 LLM calls** | extraction is deterministic. Factory model cost: not measured in this session (use `harness usage` on a BAND run). |

Coverage per supported structure: contingent coupon worst-of (A-CC-001, HTML), buffered participation single index (A-BUF-001, **PDF**), autocallable contingent coupon worst-of (B-AC-001 with 3 underliers monthly, and B-AC-002 held back with 2 underliers quarterly). Issuer profiles: Aldermoor (`Pricing Date` / `Coupon Barrier` / `Downside Barrier`) and Kestrel (`Trade Date` / `Interest Barrier` / `Trigger Value` / `Call Value`).

## Required checks → evidence
| Check (from the brief) | Where |
|---|---|
| Exact barrier, just below, just above (coupon `>=`, downside `<`, buffer level) | `tests/test_rules.py::test_coupon_barrier_boundaries`, `test_downside_barrier_boundaries`, `test_buffered_payoff` |
| Strict vs non-strict operator at the exact barrier | `test_strict_operator_differs_at_exact_barrier`; probes P2 and P7 |
| Coupon scaling ($18.125 per $1,000 = 1.8125%/qtr = 7.25% p.a.; 0.75%/month = 9% p.a.) | `test_coupon_scaling_quarterly_and_monthly`, `test_cpn_in_percentage_points…` |
| Periodic coupon only when the document supports it | `test_periodic_coupon_stated_not_derived`, `test_no_periodic_coupon_means_no_evaluation`, probe P4 |
| Multiple underlyings; each S/I before the minimum | `test_worst_of_uses_ratio_not_raw_level`; reviewed truth for 2- and 3-underlier notes |
| Coupon vs downside barrier kept distinct | `test_coupon_and_downside_barriers_are_distinct` |
| Later cash flows terminate after an autocall | `test_autocall_terminates_later_flows`, `test_autocall_not_on_non_callable_date` |
| Preliminary supplement, mismatched identifier, missing formula evidence → review, no SQL | `test_negative_cases_go_to_review_and_produce_no_sql` (plus unreadable, unsupported term, corrected document) |
| Repeat processing of the same document + identifier | `test_repeat_processing_is_deduplicated` (also across a registry restart; 1 INSERT for 3 runs) |
| Corrected document distinguished by hash | `test_corrected_document_distinguished_by_hash` |
| SQL literals escaped; no DB connection; omitted columns | `test_sql_literal_escaping`, `test_sql_escapes_document_text`, `test_sql_module_never_connects`, `test_sql_columns_and_reviewability` |
| Cognee unavailable → still usable, recorded | `tests/test_memory.py::test_unavailable_memory_keeps_extraction_usable` |
| Memory recalls reviewed terminology; values still from the note | `test_reviewed_alias_from_memory_is_used`, `test_memory_cannot_inject_values`, `test_cognee_round_trip_via_mcp` (stub MCP server, SSE) |
| CLI and UI share the extraction logic | `tests/test_app_cli.py` |

## Parser discrepancy used to demonstrate the factory
| Step | Revision | Evidence |
|---|---|---|
| Verifier finding | `f7027fd` | Probe P6: a note stating both `$8.50` per $1,000 and `0.75% per month` was **VALIDATED and exported (1 INSERT)**. Probes P1 (final note referencing its preliminary supplement) and P3 ("p.a.") also failed. `01-verification-f7027fd.md` |
| Builder fix | `dbbc585` | Collect all periodic statements → `document_conflict`; line-anchored preliminary markers; `ANNUAL_RE`; 4 regression tests. `02-builder-fix-dbbc585.md` |
| Independent re-verification | `dbbc585` | Fresh clone + venv: 54 tests, 7/7 probes, holdout PASS. `03-verification-dbbc585.md` |
| Corrected export | `dbbc585` | Same P6 document: NEEDS_REVIEW `document_conflict`, **0 INSERTs** |
| Release | `dbbc585` | ACCEPT. `04-release-decision-dbbc585.md` |

## Remaining limitations
- Fixtures are synthetic, from two fictional issuer profiles. Real EDGAR filings vary more: nested tables, footnote markers, split cells, and inline XBRL. The next step is a set of 5–10 public 424B2s per issuer, reviewed by hand.
- Payoff rules are matched to supported templates and confirmed against the payoff text. Free-form payoff prose is not parsed into arbitrary rules. Anything outside the templates goes to review.
- Unsupported, and routed to review: memory coupons, daily or continuous barriers, lookbacks, issuer calls, digitals, baskets, and leveraged downside.
- Coupon frequency comes from wording ("quarterly", "per month"). It is not checked against the length of the observation schedule.
- No OCR (scanned PDFs go to review), and no live CUSIP lookup.
- `LINKED_TYPE` and `NAME` follow conventions defined here (see README). Confirm them against the target table's conventions before loading.
