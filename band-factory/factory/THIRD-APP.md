# Dispatching a third application to the same factory

The mandates do not change. Only the dispatch changes.

1. **New locations.** `git init -b main ~/band/<app>` and a new BAND room. Add the same four seats (or four new identities using the same mandate files).
2. **New memory store.** `factory/cognee/start-cognee.sh <app> <free port>`, then `register-mcp.sh http://localhost:<port>/mcp` in each seat runtime. Never point a new application at the Dispatch or ELN store.
3. **Check for leakage.** `python factory/scripts/lint_mandates.py factory/mandates --strict --spec <new-spec.md> --workdir ~/band/<app>`. Fix any term from an earlier project that shows up in a mandate or an inherited instruction file.
4. **Write the dispatch.** Copy `templates/dispatch.md`. Fill in the absolute repository path, starting revision (`empty repository`), deliverables, the memory endpoint/dataset, and paste the spec verbatim. Put acceptance expectations in the spec (or an appended "Acceptance" paragraph), not in the mandates.
5. **Send it once** to the Coordinator's `@handle`. Do not send anything else until the outcome is posted.
6. **Collect evidence.** Use the room export (Download full session), `harness usage` (or your harness's usage export), the accepted SHA, and the Verifier's reports. Fill a run-log table like the one in `FACTORY.md`.

What makes a spec work well with this factory:
- Order the deliverables ("start with X, then add Y"). The Coordinator turns that order into work items.
- State checkable behaviour (inputs → outputs, boundaries, error routing) so the Verifier can derive probes.
- Name what is out of scope ("follow-on work") so scope questions resolve inside the room.
- Ask for fixtures and a held-back case. The Verifier holds the held-back case until final verification.
