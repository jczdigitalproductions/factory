# Dispatch competition run — runbook

The participant guide governs. This runbook only orders the steps. Run everything inside WSL2 on Windows.

## 0. One-time setup
```bash
cd band-factory/factory/scripts
./setup-layout.sh ~/band                    # kickoff, factory, band-work/result, eln-foundry
cd ~/band/tlv-buildathon-2026
python3.12 -m venv .venv && . .venv/bin/activate
python -m pip install -r harness/requirements.txt
python -m playwright install --with-deps chromium
cp ~/band/factory/cognee/cognee.env.example ~/.cognee.env   # then put the real key in it
~/band/factory/scripts/preflight.sh ~/band/tlv-buildathon-2026
```

## 1. Seats (BAND Desktop)
Create four seats with their own identities: Coordinator, Builder, Verifier, Release reviewer.
Paste each file from `factory/mandates/` as the seat mandate and fill in its Harness/Model/Effort lines with the exact names BAND Desktop and the model provider use.
```bash
python ~/band/factory/scripts/lint_mandates.py ~/band/factory/mandates --strict --workdir ~/band/band-work/result
```
Read every WARN about inherited instruction files (`~/.claude/CLAUDE.md`, `AGENTS.md` …) and remove anything track-specific.

**@handle round-trip:** in the room, Coordinator sends `@<builder-handle> ping: reply with your harness and model`. Builder replies `@<coordinator-handle> …`. Both directions must appear in the room log (Gate 2).

## 2. Shared memory
```bash
~/band/factory/cognee/start-cognee.sh smoke 8799            # disposable
# from seat A's runtime:
python ~/band/factory/cognee/smoke_test.py write --url http://localhost:8799/mcp --token T1
# from seat B's runtime:
python ~/band/factory/cognee/smoke_test.py read  --url http://localhost:8799/mcp --token T1
docker rm -f cognee-smoke
~/band/factory/cognee/start-cognee.sh                       # real store, port 8765, empty
~/band/factory/cognee/register-mcp.sh http://localhost:8765/mcp   # in each seat runtime
```

## 3. Rehearsal (toy example)
Use a throwaway room and a throwaway result repo. Dispatch the kickoff repository's toy example with `factory/templates/dispatch.md`. Afterwards:
- delete the rehearsal result repo,
- `docker rm -f cognee && ~/band/factory/cognee/start-cognee.sh` (empty memory),
- check the mandates were not edited with anything learned from the toy (re-run the lint).

## 4. Submitted run
1. Fresh room. Fresh result repo: `rm -rf ~/band/band-work/result && git init -b main ~/band/band-work/result`.
2. Fresh Cognee store (above).
3. Stage N: paste the official stage-N spec into `templates/dispatch.md` and send it to the Coordinator. **That message is the only human input for the stage.** Do not send anything else until the Coordinator posts the outcome.
4. Confirm the stage is final (Release reviewer ACCEPT, harness host-mode check):
   ```bash
   cd ~/band/tlv-buildathon-2026 && . .venv/bin/activate
   python -m harness run --track dispatch --repo ~/band/band-work/result --stage N --out ~/band/band-work/checks/sN-01
   ```
   Look for `claimed stage: N`. Only then open the next spec.
5. Repeat for each stage you attempt. Never re-dispatch a stage.

Service constraints to keep in the dispatched spec context (from the guide, not the mandates): single Docker image, HTTP only, no outbound network at runtime, 2 vCPU / 3 GiB, responses within 1 s. Cognee stays on the factory side and must not be a runtime dependency of the service.

## 5. Assemble and check
1. Room export: BAND Desktop → room ⋮ → **Open in Band** → Sessions → ⋮ → **Download → Download full session** → save unchanged as `room.json` at the repo root. Read it; redact any credential as `[REDACTED]` and rotate it.
2. Usage: `python -m harness usage <WORKSPACE> --out ~/band/band-work/result/usage.json` (`--exclude <id>` for non-seat sessions).
3. Fill `FACTORY.md` run-log sections (elapsed time from first to last seat message, model usage from `usage.json`, recovery events from the room log).
4. `~/band/factory/scripts/assemble_submission.sh ~/band/band-work/result ~/band/tlv-buildathon-2026`
5. Presentation and video go through the event's submission channel.
