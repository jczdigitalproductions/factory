# ELN Foundry

Extracts equity-linked note terms from a final pricing supplement (PDF or saved SEC HTML), with a page or section and a supporting excerpt for every term. It exports JSON, Excel, and reviewable SQL Server INSERT statements. This is the reuse demonstration for the BAND + Cognee software factory (see `../factory`).

**Scope (v0.1):** text-readable final supplements from two issuer profiles. Supported structures: contingent coupon, autocallable contingent coupon, and buffered participation. Live CUSIP lookup, OCR, and more issuers are follow-on work.

> All fixtures are **synthetic**. The issuers "Aldermoor Bank N.A." and "Kestrel Financial Corp." are fictional, and their identifiers are made up (they do have valid check digits). Do not load the generated SQL into a production database.

## Setup
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt        # or requirements.txt for runtime only
```

## Demo
```bash
python -m eln_foundry demo --out out/demo           # reviewed + negative fixtures
python -m eln_foundry analyze fixtures/reviewed/B-AC-001.html --id 48812KCD2 --out out/one
python -m eln_foundry batch fixtures/manifest.csv --out out/batch
streamlit run app.py                                # review interface
python -m pytest -q                                 # 57 tests
python scripts/benchmark.py --repo . --out out/bench.json   # benchmark (docs/benchmark)
python scripts/verify.py                            # dev metrics (held-back note excluded)
python scripts/verify.py --holdout --md out/verify.md   # final verification only
```
Outputs in `--out`: `eln_records.json` (records + review queue), `eln_records.xlsx` (sheets: terms, underlyings, coupon_schedule, call_schedule, evidence, exceptions), `eln_inserts.sql` (validated records only, wrapped in a transaction that ends in `ROLLBACK`), and `registry.json` (identifier/hash history).

## Memory (Cognee)
```bash
../factory/cognee/start-cognee.sh eln 8766          # separate store from the Dispatch run
export ELN_COGNEE_URL=http://localhost:8766/mcp
python -m eln_foundry demo                          # or --memory-url / --no-memory
```
Memory supplies **label hints only**: reviewed issuer terminology aliases (`[alias] issuer=… field=… label=…`) and earlier parser failures. Every exported value is read from the note's own text and carries evidence from that note, and a hint for a label that isn't in the note changes nothing. If Cognee is unreachable, extraction still runs on the built-in profiles. The record then says `memory_status: unavailable`, and any failure records go to `memory_outbox.jsonl`.

## How it works
| Step | Module |
|---|---|
| PDF pages / HTML sections → located lines | `ingest.py` |
| Document status (final / preliminary), CUSIP/ISIN check digits and match | `extract.py`, `identifiers.py` |
| Terms via issuer label profiles (+ memory hints) | `profiles.py`, `extract.py` |
| Coupon, call, and payoff as separate structured rules (operator, schedule, aggregation) | `rules.py` |
| Formulas rendered from validated rules, with units | `formulas.py` |
| Single document + batch share one pipeline; hash registry | `pipeline.py` |
| JSON / Excel / SQL | `export.py` |
| CLI / Streamlit | `cli.py`, `app.py` |

**Field status:** `extracted` (value + evidence) · `absent` (optional, not stated, e.g. ISIN or cap) · `inapplicable` (doesn't apply to the structure, e.g. call terms on a non-callable note) · `unresolved` (required but not determinable, which sends the record to review).

**Review queue (no SQL):** preliminary documents, identifier mismatch or uncertain identifier, document conflicts (including a different hash for an already-processed identifier with changed terms), unreadable text, unsupported terms (memory coupon, daily barrier, lookback, issuer call, digital), missing formula evidence, and unresolved required fields.

**Worst-of:** each underlier's own `S_i/I_i` is computed before taking the minimum. **Coupon barrier and downside barrier** are separate fields and separate rules. **Periodic coupon** is taken only when the document states it, or states the convention (for example "one-fourth of the Contingent Coupon Rate"). Otherwise it stays unresolved and isn't derived.

## SQL mapping
| Column | Source |
|---|---|
| CUSIP | confirmed identifier |
| NAME | `<issuer> <structure> Note on <tickers> due <maturity>` |
| CRNCY, SECURITY_PRICING_DATE, MATURITY | extracted (ISO dates) |
| CPN | annual rate in percentage points (7.25% → 7.25); NULL when the note pays no coupon |
| CPN_FREQ | payments per year; NULL when no coupon |
| NUMBER_OF_INDEX | number of underlyings |
| LINKED_TYPE | `Single/Worst-of` + `Index/Equity/Mixed` |
| CPN_FORMULA, PAYOFF_FORMULA | rendered from validated rules |
| MAXPAYOFF, MINPAYOFF | maturity payment bounds, % of principal, coupons excluded |

ISSUE_PRICE, MIN_INCREMENT, and ISSUE_DT are omitted. Call schedules are kept in JSON and Excel. All string literals are `N'…'` with `'` doubled, and the table name is validated and bracket-quoted.
