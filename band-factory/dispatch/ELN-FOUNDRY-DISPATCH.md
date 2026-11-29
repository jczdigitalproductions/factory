@<coordinator-handle>

Build the following. This message is the only input you will receive. Do not ask for clarification or approval; resolve scope questions in the room and record any blocker as the outcome.

**Result repository (absolute path):** /home/<you>/band/eln-foundry
**Starting revision:** empty repository
**Deliverables:** as listed in the specification
**Memory:** shared Cognee MCP at http://localhost:8766/mcp (separate ELN instance), dataset eln-foundry

**Specification (verbatim):**
Build a Python application with a Streamlit interface and a repeatable command-line entry point. Accept an uploaded final PDF or saved SEC filing HTML plus an expected CUSIP or ISIN. Begin with text-readable final supplements from two issuers. Cover contingent coupon, autocallable, and buffered participation notes. Separate analysis of a single document from batch intake so the same extraction logic works in both entry points.

Confirm identifier and document status before marking a record eligible for SQL export. Extract issuer, currency, pricing date, maturity, coupon rate and frequency, underlyings and initial levels, coupon and downside barriers, call terms, and maturity payoff where applicable. Store the document hash, identifier, parser version, source URL when known, and a page or HTML section plus supporting excerpt for each extracted term. Distinguish absent, inapplicable, and unresolved fields. Route document conflicts, uncertain identifiers, unreadable text, and unsupported terms to review.

Represent coupon, call, and maturity payoff as separate structured rules, including comparison operators, observation schedules, and underlier aggregation. For a worst-of note, evaluate each underlier's own S/I before taking the minimum. Preserve the distinction between coupon and downside barriers. Render formulas from the validated rules and label the units explicitly. Derive periodic coupon from an annual rate only when the document supports that convention.

Provide field evidence and review status in the interface. Export JSON and Excel with separate terms, underlyings, and exceptions. Generate reviewable SQL Server INSERT statements for validated records using CUSIP, NAME, CRNCY, SECURITY_PRICING_DATE, MATURITY, CPN, CPN_FREQ, NUMBER_OF_INDEX, and LINKED_TYPE, plus CPN_FORMULA, PAYOFF_FORMULA, MAXPAYOFF, and MINPAYOFF where supported. Store CPN in percentage points (7.25% becomes 7.25) and omit ISSUE_PRICE, MIN_INCREMENT, and ISSUE_DT. Escape SQL literals. Preserve call schedules in JSON and Excel where the SQL schema cannot represent them. Generate SQL files for review without connecting to the production database.

Use Cognee to recall reviewed issuer terminology and earlier parser failures. Every value exported for a new CUSIP must be supported by that note's source. Keep extraction usable when Cognee is unavailable and record that memory was unavailable.

Deliver runnable code, setup and demo commands, pinned dependencies, a small reviewed fixture set, and a verification report. Start with evidence-backed extraction and JSON, then add Excel, SQL, and the review interface. Treat live CUSIP lookup, OCR, and additional issuers as follow-on work.
