"""JSON, Excel and reviewable SQL Server exports."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

from . import PARSER_VERSION
from .models import Record

STRUCT_LABEL = {"contingent_coupon": "Contingent Coupon", "autocallable_contingent_coupon": "Autocallable Contingent Coupon",
                "buffered_participation": "Buffered Participation"}
SQL_COLUMNS = ["CUSIP", "NAME", "CRNCY", "SECURITY_PRICING_DATE", "MATURITY", "CPN", "CPN_FREQ", "NUMBER_OF_INDEX",
               "LINKED_TYPE", "CPN_FORMULA", "PAYOFF_FORMULA", "MAXPAYOFF", "MINPAYOFF"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def unique(records: list[Record]) -> list[Record]:
    """Drop repeat processing of the same document + identifier."""
    return [r for r in records if not r.duplicate_of]


# --------------------------------------------------------------------------- JSON
def to_json(records: list[Record], path: Path) -> Path:
    payload = {"parser_version": PARSER_VERSION, "generated_at": _now(),
               "records": [r.to_dict() for r in records],
               "review_queue": [{"record_id": r.record_id, "file": r.filename, "expected_identifier": r.expected_identifier,
                                 "items": [vars(i) | {"evidence": [vars(e) for e in i.evidence]} for i in r.review]}
                                for r in records if r.review]}
    path.write_text(json.dumps(payload, indent=2, default=lambda o: vars(o)))
    return path


# --------------------------------------------------------------------------- derived columns
def linked_type(r: Record) -> str | None:
    if not r.underlyings:
        return None
    kinds = {"Index" if "index" in u.name.lower() else "Equity" for u in r.underlyings}
    kind = kinds.pop() if len(kinds) == 1 else "Mixed"
    return ("Worst-of " if len(r.underlyings) > 1 else "Single ") + kind


def name(r: Record) -> str:
    tick = "/".join(u.ticker or u.name for u in r.underlyings)
    return f"{r.value('issuer')} {STRUCT_LABEL.get(r.structure, r.structure)} Note on {tick} due {r.value('maturity')}"


def payoff_bounds(r: Record) -> tuple[float | None, float | None]:
    from .rules import from_dict
    p = from_dict("payoff", r.rules.get("payoff"))
    return (p.max_payoff(), p.min_payoff()) if p else (None, None)


def sql_row(r: Record) -> dict:
    mx, mn = payoff_bounds(r)
    return {
        "CUSIP": r.value("identifier"), "NAME": name(r), "CRNCY": r.value("currency"),
        "SECURITY_PRICING_DATE": r.value("pricing_date"), "MATURITY": r.value("maturity"),
        "CPN": r.value("coupon_rate_pct"),  # percentage points: 7.25% -> 7.25
        "CPN_FREQ": r.value("coupon_frequency"), "NUMBER_OF_INDEX": len(r.underlyings),
        "LINKED_TYPE": linked_type(r), "CPN_FORMULA": r.formulas.get("CPN_FORMULA"),
        "PAYOFF_FORMULA": r.formulas.get("PAYOFF_FORMULA"), "MAXPAYOFF": mx, "MINPAYOFF": mn,
    }


# --------------------------------------------------------------------------- Excel
def to_excel(records: list[Record], path: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    terms = wb.active
    terms.title = "terms"
    field_names = sorted({k for r in records for k in r.fields})
    head = ["record_id", "file", "expected_identifier", "review_status", "document_status", "structure",
            "document_sha256", "parser_version", "source_url", "memory_status", "duplicate_of", "supersedes"] + \
           SQL_COLUMNS + [f"{f}__status" for f in field_names] + ["CALL_FORMULA"]
    terms.append(head)
    for r in records:
        row = sql_row(r) if r.structure else {c: None for c in SQL_COLUMNS}
        terms.append([r.record_id, r.filename, r.expected_identifier, r.review_status, r.document_status, r.structure,
                      r.document_sha256, r.parser_version, r.source_url, r.memory_status, r.duplicate_of, r.supersedes]
                     + [row[c] for c in SQL_COLUMNS] + [r.fields[f].status if f in r.fields else "" for f in field_names]
                     + [r.formulas.get("CALL_FORMULA")])

    ws = wb.create_sheet("underlyings")
    ws.append(["record_id", "identifier", "underlying", "ticker", "initial_level", "evidence_locator", "evidence_excerpt"])
    for r in records:
        for u in r.underlyings:
            e = u.evidence[0] if u.evidence else None
            ws.append([r.record_id, r.value("identifier"), u.name, u.ticker, u.initial_level,
                       e.locator if e else None, e.excerpt if e else None])

    for kind, sheet in (("coupon", "coupon_schedule"), ("call", "call_schedule")):
        ws = wb.create_sheet(sheet)
        ws.append(["record_id", "identifier", "observation_date", "payment_date", "barrier_or_trigger_pct", "operator",
                   "aggregation", "amount_pct_of_principal"])
        for r in records:
            rule = r.rules.get(kind)
            if not rule:
                continue
            lvl = rule.get("barrier_pct") if kind == "coupon" else rule.get("trigger_pct")
            amt = rule.get("periodic_rate_pct") if kind == "coupon" else rule.get("redemption_pct")
            for o in rule["observations"]:
                ws.append([r.record_id, r.value("identifier"), o["observation_date"], o["payment_date"], lvl,
                           rule["operator"], rule["aggregation"], amt])

    ws = wb.create_sheet("evidence")
    ws.append(["record_id", "field", "status", "value", "note", "locator", "excerpt"])
    for r in records:
        for fname, f in r.fields.items():
            val = json.dumps(f.value) if isinstance(f.value, (list, dict)) else f.value
            if f.evidence:
                for e in f.evidence:
                    ws.append([r.record_id, fname, f.status, val, f.note, e.locator, e.excerpt])
            else:
                ws.append([r.record_id, fname, f.status, val, f.note, None, None])

    ws = wb.create_sheet("exceptions")
    ws.append(["record_id", "file", "expected_identifier", "code", "field", "detail", "locator", "excerpt"])
    for r in records:
        for i in r.review:
            e = i.evidence[0] if i.evidence else None
            ws.append([r.record_id, r.filename, r.expected_identifier, i.code, i.field, i.detail,
                       e.locator if e else None, e.excerpt if e else None])

    bold, fill = Font(bold=True), PatternFill("solid", fgColor="DDE7F0")
    for s in wb.worksheets:
        for c in s[1]:
            c.font, c.fill = bold, fill
        s.freeze_panes = "A2"
        for col in s.columns:
            width = max(len(str(c.value or "")) for c in col[:50])
            s.column_dimensions[col[0].column_letter].width = min(60, max(10, width + 2))
    wb.save(path)
    return path


# --------------------------------------------------------------------------- SQL
def sql_literal(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            raise ValueError("non-finite number in SQL export")
        return format(v, ".10g")
    s = str(v).replace("\x00", "")
    return "N'" + s.replace("'", "''") + "'"


def sql_ident(name: str) -> str:
    parts = name.split(".")
    if not all(p.replace("_", "").isalnum() for p in parts):
        raise ValueError(f"unsafe table name {name!r}")
    return ".".join(f"[{p}]" for p in parts)


def to_sql(records: list[Record], path: Path, table: str = "dbo.ELN_TERMS") -> tuple[Path, int]:
    ok = [r for r in unique(records) if r.eligible_for_sql]
    excluded = [r for r in records if r not in ok]
    lines = [
        f"-- ELN Foundry {PARSER_VERSION} | generated {_now()}",
        "-- FOR REVIEW ONLY. Generated without any database connection.",
        f"-- {len(ok)} validated record(s); {len(excluded)} excluded (review queue or duplicate; see exceptions).",
        "-- CPN is in percentage points (7.25% -> 7.25). CPN/CPN_FREQ are NULL for notes that pay no coupon.",
        "-- Call schedules are not representable in this schema; see the JSON/Excel call_schedule.",
        "-- ISSUE_PRICE, MIN_INCREMENT and ISSUE_DT are intentionally omitted.",
        "SET XACT_ABORT ON;", "BEGIN TRANSACTION;", "",
    ]
    cols = ", ".join(f"[{c}]" for c in SQL_COLUMNS)
    for r in ok:
        row = sql_row(r)
        lines.append(f"-- record {r.record_id} | {r.filename} | sha256 {r.document_sha256[:16]} | parser {r.parser_version}")
        lines.append(f"INSERT INTO {sql_ident(table)} ({cols})\nVALUES ({', '.join(sql_literal(row[c]) for c in SQL_COLUMNS)});")
        lines.append("")
    lines += ["-- Reviewer: replace ROLLBACK with COMMIT after checking every row.", "ROLLBACK TRANSACTION;", ""]
    path.write_text("\n".join(lines))
    return path, len(ok)


def write_all(records: list[Record], out_dir: Path, table: str = "dbo.ELN_TERMS") -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sql_path, _ = to_sql(records, out_dir / "eln_inserts.sql", table)
    return {"json": to_json(records, out_dir / "eln_records.json"),
            "excel": to_excel(records, out_dir / "eln_records.xlsx"),
            "sql": sql_path}
