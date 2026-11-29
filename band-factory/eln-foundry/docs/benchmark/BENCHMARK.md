# ELN Foundry benchmark

`python scripts/benchmark.py --repo <checkout> --out results.json`, run on clean clones of each revision. Raw output: `results.json`.

| Metric | Baseline `f7027fd` (0.1.0) | `dbbc585` (0.1.1) | **`acef73f` (0.1.2)** |
|---|---|---|---|
| Field accuracy, 4 notes | 85/85 | 85/85 | **85/85** |
| Evidence coverage | 58/58 | 58/58 | **58/58** |
| Review routing (must not export) | 6/6 | 6/6 | **6/6** |
| Seen verifier probes P1–P7 | 4/7 | 7/7 | **7/7** |
| Unseen variants U1–U10 | 7/10 | 8/10 | **10/10** |
| Fresh variants V1–V8 (written before the 0.1.2 fix) | 8/8 | 8/8 | **8/8** |
| **Wrong records exported** (25 variant cases) | **2/25** | **1/25** | **0/25** |
| Correct notes sent to review anyway (16 cases) | 4/16 | 1/16 | **0/16** |
| Memory ablation: relabelled note, no memory → reviewed alias | review → export | review → export | review → export |
| Runtime, whole benchmark | 0.28 s | 0.28 s | 0.28 s |
| LLM calls during extraction | 0 | 0 | 0 |

Wrong exports at the baseline:
- **P6**: `$8.50` and `0.75% per month` disagree, but the note was exported as validated.
- **U8**: "at least equal to its Coupon Barrier" got operator `<`, taken from the *no-coupon* sentence, so the coupon formula paid below the barrier. Present in 0.1.0 and 0.1.1. Found only after operator scoring was added to the benchmark.

Caveats:
- All cases are synthetic single-substitution variants of four synthetic notes from two fictional issuers.
- The U set was written after 0.1.1, and U4 and U8 then drove the 0.1.2 fix, so from 0.1.2 on U is *seen*.
- V1–V8 were committed (`49b9ec7`) before the 0.1.2 fix. They passed on every revision, so they show no regression, but they discriminated nothing.
- A real benchmark needs public 424B2 filings reviewed by hand.
