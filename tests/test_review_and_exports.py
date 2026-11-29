"""Review queue, no executable SQL for exceptions, dedupe/hash, SQL escaping, Excel sheets."""
import json
import re

import pytest
from conftest import FX, expected
from openpyxl import load_workbook

from eln_foundry.export import sql_literal, to_excel, to_json, to_sql, write_all
from eln_foundry.models import Evidence, Field
from eln_foundry.pipeline import Registry, analyze, batch

NEG = json.loads((FX / "negative/expected_review.json").read_text())


def inserts(sql_text: str) -> list[str]:
    return re.findall(r"^INSERT INTO .*?;$", sql_text, re.M | re.S)


@pytest.mark.parametrize("case", NEG, ids=[c["expected_code"] for c in NEG])
def test_negative_cases_go_to_review_and_produce_no_sql(case, tmp_path):
    reg = Registry()
    if case["expected_code"] == "document_conflict":   # needs the original processed first
        analyze(FX / "reviewed/A-CC-001.html", case["expected_identifier"], registry=reg)
    rec = analyze(FX / case["file"], case["expected_identifier"], registry=reg)
    assert not rec.eligible_for_sql
    assert case["expected_code"] in {i.code for i in rec.review}
    path, n = to_sql([rec], tmp_path / "x.sql")
    assert n == 0 and not inserts(path.read_text())


def test_preliminary_supplement_specifics():
    rec = analyze(FX / "negative/A-CC-001-PRELIM.html", expected("A-CC-001")["identifier"])
    assert rec.document_status == "preliminary"
    assert rec.fields["coupon_rate_pct"].status == "unresolved"   # "at least 7.00%" is not a final rate
    assert all(u.initial_level is None for u in rec.underlyings)


def test_repeat_processing_is_deduplicated(tmp_path):
    reg = Registry(tmp_path / "registry.json")
    t = expected("A-CC-001")
    r1 = analyze(FX / t["file"], t["identifier"], registry=reg)
    r2 = analyze(FX / t["file"], t["identifier"], registry=reg)
    assert r2.duplicate_of == r1.record_id and r1.document_sha256 == r2.document_sha256
    reg.save()
    # survives restart
    r3 = analyze(FX / t["file"], t["identifier"], registry=Registry(tmp_path / "registry.json"))
    assert r3.duplicate_of == r1.record_id
    _, n = to_sql([r1, r2, r3], tmp_path / "x.sql")
    assert n == 1


def test_corrected_document_distinguished_by_hash():
    reg = Registry()
    t = expected("A-CC-001")
    orig = analyze(FX / t["file"], t["identifier"], registry=reg)
    corr = analyze(FX / "negative/A-CC-001-CORRECTED.html", t["identifier"], registry=reg)
    assert orig.document_sha256 != corr.document_sha256
    assert corr.supersedes == orig.document_sha256 and corr.duplicate_of is None
    conflict = [i for i in corr.review if i.code == "document_conflict"]
    assert conflict and "maturity" in conflict[0].detail


def test_sql_literal_escaping():
    assert sql_literal("O'Neil; DROP TABLE x;--") == "N'O''Neil; DROP TABLE x;--'"
    assert sql_literal(None) == "NULL" and sql_literal(7.25) == "7.25" and sql_literal(4) == "4"
    assert sql_literal("a\x00b") == "N'ab'"
    with pytest.raises(ValueError):
        sql_literal(float("nan"))


def test_sql_escapes_document_text(tmp_path):
    t = expected("B-AC-001")
    rec = analyze(FX / t["file"], t["identifier"])
    rec.fields["issuer"] = Field.ok("Kestrel O'Brien & Co.", Evidence("section 'x'", "Issuer | Kestrel O'Brien & Co."))
    text = to_sql([rec], tmp_path / "x.sql")[0].read_text()
    assert "N'Kestrel O''Brien & Co. Autocallable" in text


def test_sql_columns_and_reviewability(tmp_path):
    recs = batch(FX / "manifest.csv", registry=Registry())
    path, n = to_sql(recs, tmp_path / "x.sql")
    text = path.read_text()
    assert n == 3 and len(inserts(text)) == 3
    for banned in ("ISSUE_PRICE", "MIN_INCREMENT", "ISSUE_DT"):
        assert f"[{banned}]" not in text
    assert "ROLLBACK TRANSACTION;" in text and "COMMIT TRANSACTION" not in text.replace("with COMMIT", "")
    assert "VALUES (N'01458XAB8'" in text and ", 7.25, 4, 2," in text


def test_sql_module_never_connects():
    import eln_foundry.export as e
    src = open(e.__file__).read()
    assert not re.search(r"pyodbc|pymssql|sqlalchemy|\.connect\(", src)


def test_json_and_excel_have_separate_sheets(tmp_path):
    recs = batch(FX / "manifest.csv", registry=Registry())
    paths = write_all(recs, tmp_path)
    wb = load_workbook(paths["excel"])
    assert {"terms", "underlyings", "exceptions", "call_schedule", "coupon_schedule", "evidence"} <= set(wb.sheetnames)
    b_id = next(r.record_id for r in recs if r.filename == "B-AC-001.html")
    rows = [r for r in wb["call_schedule"].iter_rows(min_row=2, values_only=True) if r[0] == b_id]
    assert len(rows) == 18 and rows[0][4] == 100.0 and rows[0][5] == ">="   # call schedule preserved
    assert wb["exceptions"].max_row > 1
    data = json.loads(paths["json"].read_text())
    assert len(data["records"]) == len(recs) and data["review_queue"]
    b = next(r for r in data["records"] if r["filename"] == "B-AC-001.html")
    assert len(b["rules"]["call"]["observations"]) == 18
