# <Team name> — Dispatch track

**Team:** <names>
**Track:** Dispatch

## How to read this repository
| Path | What it is |
|------|------------|
| `FACTORY.md` | Seats, design choices, costs, failure handling |
| `mandates/` | Generic seat mandates (coordinator, builder, verifier, release-reviewer) |
| `room.json` | Full BAND session export (unfiltered) |
| `usage.json` | Token usage per model (`harness usage`) |
| `stage-1/` … `stage-N/` | Each stage: self-contained service with `Dockerfile`, `RUN.md`, source |

Each stage was produced by the seats from a single dispatched spec; the dispatch message is the only human input for that stage.
