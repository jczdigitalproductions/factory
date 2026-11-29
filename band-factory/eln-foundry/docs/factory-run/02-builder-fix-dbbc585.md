@coordinator

## WI-5 fix for verifier findings F1–F3 — `dbbc585081af47652cbe54115fae2b8f3350ed7a`

Base: `f7027fd602b846bf84177b0966061b32b5fc9b05`. Parser version 0.1.0 → 0.1.1.

| Finding | Root cause | Fix | Regression test |
|---|---|---|---|
| F1 final note marked preliminary | "preliminary pricing supplement" matched anywhere in the text | preliminary markers matched per line, and the title marker only at line start | `test_f1_final_supplement_referring_to_preliminary_is_final`, `test_f1_real_preliminary_still_detected` |
| F2 "p.a." rate unparsed | only "per annum" accepted | `ANNUAL_RE`: per annum / p.a. / per year / annual(ized) rate / annually | `test_f2_rate_written_pa` |
| F3 conflicting periodic coupon cleared for export | first periodic statement won; others ignored | collect every %-per-period and $-per-$1,000 statement; more than one distinct value → `document_conflict` | `test_f3_conflicting_periodic_statements_go_to_review` |

Commands: `python -m pytest -q` → 54 passed. `python scripts/verify.py` → PASS (held-back note not run).
