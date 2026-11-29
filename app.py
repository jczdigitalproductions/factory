"""ELN Foundry review interface.   streamlit run app.py"""
from __future__ import annotations

import io
import json
import os
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from eln_foundry import PARSER_VERSION
from eln_foundry.export import sql_row, to_excel, to_json, to_sql
from eln_foundry.memory import CogneeMemory, NoMemory
from eln_foundry.pipeline import Registry, analyze

st.set_page_config(page_title="ELN Foundry", layout="wide")
st.title("ELN Foundry")
st.caption(f"Parser {PARSER_VERSION} · evidence-backed extraction of equity-linked note terms · "
           "SQL is generated for review only; no database connection is made.")

STATUS_ICON = {"extracted": "✅ extracted", "absent": "◻️ absent", "inapplicable": "➖ inapplicable",
               "unresolved": "⚠️ unresolved"}

with st.sidebar:
    st.header("Memory")
    url = st.text_input("Cognee MCP URL", os.environ.get("ELN_COGNEE_URL", "http://localhost:8766/mcp"))
    use_mem = st.checkbox("Use Cognee memory", value=bool(os.environ.get("ELN_COGNEE_URL")))
    table = st.text_input("SQL target table", "dbo.ELN_TERMS")
    if st.button("Clear session records"):
        st.session_state.clear()

if "records" not in st.session_state:
    st.session_state.records = []
    st.session_state.registry = Registry()


def memory():
    return CogneeMemory(url, timeout=4) if use_mem else NoMemory()


def run(file_bytes: bytes, name: str, ident: str, src: str | None):
    mem = memory()
    rec = analyze(file_bytes, ident, filename=name, source_url=src or None, memory=mem,
                  registry=st.session_state.registry)
    st.session_state.records.append(rec)
    return rec


tab1, tab2, tab3 = st.tabs(["Single document", "Batch intake", "Review queue & exports"])

with tab1:
    c1, c2 = st.columns([2, 1])
    up = c1.file_uploader("Final pricing supplement (PDF or saved SEC HTML)", type=["pdf", "htm", "html"])
    ident = c2.text_input("Expected CUSIP or ISIN")
    src = c2.text_input("Source URL (optional)")
    if st.button("Analyze", disabled=not (up and ident)):
        rec = run(up.getvalue(), up.name, ident.strip(), src)
        st.session_state.current = rec.record_id
    cur = next((r for r in st.session_state.records if r.record_id == st.session_state.get("current")), None)
    if cur:
        badge = "🟢 Validated — eligible for SQL" if cur.eligible_for_sql else "🟠 Needs review"
        st.subheader(f"{cur.filename} — {badge}")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Structure", cur.structure or "unrecognised")
        m2.metric("Document status", cur.document_status)
        m3.metric("Underlyings", len(cur.underlyings))
        m4.metric("Memory", cur.memory_status)
        st.code(f"sha256 {cur.document_sha256}\nparser {cur.parser_version}\nsource {cur.source_url or '-'}"
                + (f"\nduplicate of {cur.duplicate_of}" if cur.duplicate_of else "")
                + (f"\nsupersedes {cur.supersedes[:16]}" if cur.supersedes else ""))
        if cur.review:
            st.error("\n".join(f"**{i.code}** — {i.detail}" for i in cur.review))
        rows = []
        for name, f in cur.fields.items():
            e = f.evidence[0] if f.evidence else None
            rows.append({"field": name, "status": STATUS_ICON.get(f.status, f.status),
                         "value": json.dumps(f.value) if isinstance(f.value, list) else f.value,
                         "note": f.note, "location": e.locator if e else "", "evidence": e.excerpt if e else ""})
        st.markdown("#### Terms and evidence")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        st.markdown("#### Underlyings")
        st.dataframe(pd.DataFrame([{"underlying": u.name, "ticker": u.ticker, "initial level": u.initial_level,
                                    "location": u.evidence[0].locator if u.evidence else "",
                                    "evidence": u.evidence[0].excerpt if u.evidence else ""}
                                   for u in cur.underlyings]), use_container_width=True, hide_index=True)
        st.markdown("#### Rules and rendered formulas")
        for k, f in cur.formulas.items():
            if f:
                st.markdown(f"**{k}**")
                st.code(f, language=None)
        with st.expander("Structured rules (JSON)"):
            st.json(cur.rules)

with tab2:
    st.write("Upload several documents and a manifest CSV with columns `file,expected_identifier,source_url`.")
    files = st.file_uploader("Documents", type=["pdf", "htm", "html"], accept_multiple_files=True, key="batch")
    man = st.file_uploader("Manifest CSV", type=["csv"], key="manifest")
    if st.button("Run batch", disabled=not (files and man)):
        by_name = {f.name: f.getvalue() for f in files}
        mf = pd.read_csv(man, dtype=str).fillna("")
        prog = st.progress(0.0)
        for i, row in mf.iterrows():
            fname = Path(row["file"]).name
            if fname not in by_name:
                st.warning(f"{fname} listed in manifest but not uploaded")
                continue
            run(by_name[fname], fname, row["expected_identifier"].strip(), row.get("source_url"))
            prog.progress((i + 1) / len(mf))
        st.success(f"processed {len(mf)} manifest rows")

with tab3:
    recs = st.session_state.records
    if not recs:
        st.info("No records yet.")
    else:
        st.dataframe(pd.DataFrame([{
            "record": r.record_id, "file": r.filename, "identifier": r.expected_identifier,
            "structure": r.structure, "status": "duplicate" if r.duplicate_of else r.review_status,
            "issues": "; ".join(f"{i.code}: {i.detail}" for i in r.review)} for r in recs]),
            use_container_width=True, hide_index=True)
        ok = [r for r in recs if r.eligible_for_sql and not r.duplicate_of]
        if ok:
            st.markdown("#### SQL preview (validated records)")
            st.dataframe(pd.DataFrame([sql_row(r) for r in ok]), use_container_width=True, hide_index=True)
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            j = to_json(recs, td / "eln_records.json").read_bytes()
            x = to_excel(recs, td / "eln_records.xlsx").read_bytes()
            s = to_sql(recs, td / "eln_inserts.sql", table)[0].read_bytes()
        c1, c2, c3 = st.columns(3)
        c1.download_button("JSON", j, "eln_records.json", "application/json")
        c2.download_button("Excel", x, "eln_records.xlsx")
        c3.download_button("SQL (for review)", s, "eln_inserts.sql", "text/plain")
