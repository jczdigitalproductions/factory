@<coordinator-handle>

## Verification of <work item ID> at `<full SHA>`

**Verdict:** PASS | FAIL

**Environment:** <OS>, <runtime + version>, clean clone at <path>, fresh <venv/container>

**Commands and outcomes:**
| # | Command | Outcome |
|---|---------|---------|
| 1 | `git clone <repo> /tmp/verify-<id> && git -C /tmp/verify-<id> checkout <SHA>` | ok |
| 2 | `<setup command from RUN.md / README>` | ok |
| 3 | `<check>` | PASS / FAIL (<detail>) |

**Per acceptance criterion:**
1. <criterion> — PASS / FAIL

**Failures (reproduction):**
- F1: steps `...`; expected `...`; actual `...`

**Remaining discrepancies:** <none / list>
