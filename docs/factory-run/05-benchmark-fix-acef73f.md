## Benchmark finding → fix → verification → release: `acef73f32ee33fc8f5169988892ab80ecb7de54a`

1. **Benchmark** (`49b9ec7`, committed before any fix) added operator scoring and fresh variants V1–V8. On `dbbc585` it found:
   - **B1**: U8 "at least equal to its Coupon Barrier" was exported with coupon operator `<`. The operator came from the non-payment sentence. The baseline had the same defect.
   - **B2**: U4 "14 March 2025" was unparsed, so the note went to review.
2. **Builder** `acef73f`:
   - Payment-condition operators (coupon and call) are accepted only from `>=`/`>` phrases, and "at least equal to", "not less than" and "no less than" were added. A lone "less than" now leaves `?`, which sends the note to review.
   - Day-month-year dates are parsed.
   - 3 regression tests added. 57 tests pass.
3. **Verifier**, fresh clone `/tmp/verify-3` with a fresh venv:
   - 57 passed.
   - Probes 7/7.
   - `verify.py --holdout`: 85/85 fields, 0/4 incorrect cleared.
   - Benchmark: 0/25 wrong exports, 0/16 false reviews, U 10/10, V 8/8.
4. **Release reviewer**: ACCEPT `acef73f`. The SHA matches the verification, the evidence is complete, and the secret scan is clean.
