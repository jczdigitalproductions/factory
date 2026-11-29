# BAND + Cognee software factory

| Folder | What it is |
|---|---|
| `factory/` | The reusable factory: 4 generic seat mandates, FACTORY.md, handoff/verification/release/memory templates, Cognee MCP scripts and smoke test, preflight, mandate linter, secret scan, submission assembly |
| `dispatch/` | Competition runbook, submission README template, and the filled ELN dispatch message |
| `eln-foundry/` | ELN Foundry, the reuse demonstration. Its own git repo (accepted SHA `acef73f`), with VERIFICATION.md and factory run records in `docs/factory-run/` |

## Start here
1. `dispatch/RUNBOOK.md` covers setup, seats, memory, rehearsal, the submitted Dispatch run, and assembly. The official participant guide governs.
2. `factory/FACTORY.md` covers seats, workflow, recovery, memory, and the run log.
3. `eln-foundry/README.md` and `eln-foundry/VERIFICATION.md` cover the second application and its verified results.
4. `factory/THIRD-APP.md` explains how to dispatch a third application with the same mandates.

## What is done here, and what needs your environment
**Done and tested:** factory configuration and scripts, and ELN Foundry (57 tests, verified from a fresh clone, two recorded fix cycles: one from Verifier probes, one from the benchmark; see eln-foundry/docs/benchmark).

**Needs your machine and BAND Desktop** (not possible from this workspace):
- creating the four seats and the `@handle` round-trip,
- running the Cognee container with your key,
- receiving the official Dispatch stage specs and running the competition stages,
- `room.json`, `usage.json`, the presentation, and the video.

`FACTORY.md` has placeholders for those run-log values.

## Quick check
```bash
cd eln-foundry && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q && python scripts/verify.py --holdout && python -m eln_foundry demo
streamlit run app.py
```
