# FACTORY.md — BAND + Cognee software factory

A reusable four-seat factory. Mandates are generic. Each dispatch carries the project-specific spec. One shared Cognee MCP store per application acts as factory-side memory.

## Seats
| Seat | Mandate | Harness / model / effort |
|---|---|---|
| Coordinator | `mandates/coordinator.md`: splits the spec into work items, routes full handoffs, resolves scope inside the room, reports the outcome | *fill from BAND Desktop, e.g. Claude Code / `claude-opus-5-5` / high* |
| Builder | `mandates/builder.md`: implements one work item, runs local checks, posts the full SHA | *fill* |
| Verifier | `mandates/verifier.md`: fresh checkout of the stated SHA, clean environment, requirement-derived checks, reproduction steps | *fill* |
| Release reviewer | `mandates/release-reviewer.md`: accepts the exact verified SHA or returns numbered discrepancies | *fill* |

Each mandate file starts with `Harness:` / `Model:` / `Effort:` lines. `scripts/lint_mandates.py --strict` refuses unfilled placeholders, endpoint-like paths, CONSTANT_CASE field/error tokens, test IDs, and any distinctive term from a spec passed with `--spec`. It also warns about inherited instruction files (`CLAUDE.md`, `AGENTS.md`, `~/.claude/CLAUDE.md`, `.mcp.json`) that could make a mandate project-specific.

### Design choices
- **Four seats, not three.** Separating the Release reviewer from the Verifier means the seat that accepts a revision never produced the evidence for it. It checks that the SHA matches, that the evidence is complete, the deliverables, and the secrets scan.
- **SHA discipline.** Every handoff names a full 40-character SHA. The Verifier never looks at the Builder's working tree. A fix always arrives as a new SHA, and reported SHAs are never amended.
- **Verifier checks come from requirements, not from the Builder's tests.** In the ELN run, the Builder's 50 tests and the held-back note all passed at `f7027fd`. Independent wording-variant probes still found three defects, one of which exported a conflicting note.
- **Full handoffs.** Every handoff pastes the task and the applicable spec text (`templates/handoff.md`). No seat depends on scrollback.
- **Memory is context, not truth.** Recall happens before planning, building, and verifying. Every recalled item is confirmed against the active spec and the repository at the current SHA. Records are short (`templates/memory-record.md`).

## Workflow
```
human ──dispatch (only input)──▶ @coordinator
@coordinator ──handoff WI-n (task+spec+dir+base SHA+outputs+criteria)──▶ @builder
@builder ──full SHA + commands + outcomes──▶ @coordinator ──▶ @verifier
@verifier ──PASS/FAIL per criterion + repro──▶ @coordinator
   FAIL ─▶ @builder (full report) ─▶ new SHA ─▶ @verifier          (repeat)
   PASS ─▶ @release-reviewer ── ACCEPT <SHA> | RETURN <SHA> + discrepancies ─▶ @coordinator
@coordinator ──outcome: accepted SHA, items, blockers, fix cycles, first/last timestamps──▶ room
```
Gate check before real work: Coordinator → `@builder ping` and Builder → `@coordinator` reply, so both directions appear in the room log.

## Recovery behaviour
| Situation | Action |
|---|---|
| Verifier FAIL | Coordinator forwards the full report to the Builder. The Builder reproduces, fixes the cause, adds a regression test, and posts a new SHA. The new SHA is verified from a fresh clone again. |
| Release reviewer RETURN | Coordinator scopes each discrepancy against the spec and opens a new work item. |
| Scope question | Coordinator resolves it in the room from the spec text. Seats never ask the human after a dispatch. |
| Fixes exhausted (same criterion fails after repeated attempts, or no viable approach) | Coordinator records a **blocker**: what failed, what was tried, the **last verified SHA**, and what would unblock it. A blocker is a valid stage outcome. |
| Seat runtime can't reach memory | Work continues. The seat records "memory unavailable" in its reply. (ELN Foundry does the same in its records.) |

## Shared memory (Cognee MCP)
- `cognee/start-cognee.sh [suffix] [port]` runs one HTTP server per application. It always starts empty (`--rm`, no volume) and uses `TRANSPORT_MODE=http`, `COGNEE_MCP_AGENT_SCOPED=false`, and host port 8765 → container 8000 (ELN: `eln 8766`).
- The key lives in `~/.cognee.env`, outside every repository (`cognee/cognee.env.example`).
- `cognee/register-mcp.sh` registers `http://localhost:8765/mcp` at **user scope** in Claude Code / Codex and checks reachability *from that seat's runtime* (WSL2 and containers can see a different `localhost`).
- `cognee/smoke_test.py write` in seat A's runtime and `… read` in seat B's runtime, against a disposable instance (`start-cognee.sh smoke 8799`). The stdlib-only MCP client (`cognee/mcp_client.py`) is exercised in `eln-foundry/tests/test_memory.py` against a stub streamable-HTTP server.
- The submitted Dispatch run starts with an empty store. ELN uses a separate instance. Cognee is never a runtime dependency of a delivered service.

## Run log
### Dispatch (competition), to fill from the real BAND run
| Item | Value |
|---|---|
| Room | *name / id* |
| Stages completed | *1…N* |
| Accepted SHA per stage | *…* |
| Fix cycles per stage | *…* |
| Elapsed (first → last seat message) | *from room.json* |
| Model usage / cost | *from usage.json (`harness usage`)* |
| Blockers | *…* |

### ELN Foundry (reuse demonstration)
Executed by one agent session playing the four seats in sequence. **No BAND room, so no room log or `usage.json` for this run.** Records are in `eln-foundry/docs/factory-run/`.

| Item | Value |
|---|---|
| Work items | WI-1..4 (extraction + JSON → Excel, SQL → review UI), WI-5 (fix F1–F3) |
| Revisions | `f7027fd` (Builder) → FAIL 4/7 probes → `dbbc585` (fix) → PASS → ACCEPT |
| Fix cycles | 1 |
| Elapsed | ~18 min wall clock, brief received to accepted SHA (16:42 → 17:00 PT, 2026-11-28) |
| Model usage | not measured in-session. Extraction itself makes 0 LLM calls. |
| Result | fields 85/85, evidence 58/58, incorrect cleared 0/4, review routing 6/6 (`eln-foundry/VERIFICATION.md`) |

## Costs
Seat model cost comes from `usage.json` (model IDs, tokens, times), produced by `python -m harness usage <WORKSPACE> --out usage.json`. Use `--exclude <session>` for non-seat sessions. Cognee's own LLM calls bill to the key in `~/.cognee.env`. Report them separately.

## Reproducing this factory
1. `scripts/setup-layout.sh ~/band` creates separate locations for the kickoff checkout, factory, Dispatch results, and ELN.
2. `scripts/preflight.sh` checks Git, Docker, Python ≥ 3.12 for the harness, WSL2, the key file, and secret patterns.
3. Create four seats in BAND Desktop, paste the mandates, fill the header lines, then run `scripts/lint_mandates.py --strict`.
4. Start Cognee, register it in each seat runtime, and run the smoke test.
5. Dispatch with `templates/dispatch.md`, the spec, and nothing else (`../dispatch/RUNBOOK.md`).
6. Before publishing: `scripts/assemble_submission.sh` runs the strict mandate lint, checks the layout, runs the secret scan (room.json included) and the offline harness check, and runs the isolated-mode check from a fresh clone.
