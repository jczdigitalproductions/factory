"""CLI and Streamlit entry points share the extraction pipeline."""
import json
import subprocess
import sys
from pathlib import Path

from conftest import FX, ROOT, expected


def test_cli_analyze_and_batch(tmp_path):
    t = expected("B-AC-001")
    out = subprocess.run([sys.executable, "-m", "eln_foundry", "--no-memory", "analyze", str(FX / t["file"]),
                          "--id", t["identifier"], "--out", str(tmp_path / "a")], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "VALIDATED" in out.stdout
    data = json.loads((tmp_path / "a/eln_records.json").read_text())
    assert data["records"][0]["fields"]["call_trigger_pct"]["value"] == 100.0
    out = subprocess.run([sys.executable, "-m", "eln_foundry", "--no-memory", "batch", str(FX / "manifest.csv"),
                          "--out", str(tmp_path / "b")], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout.count("NEEDS_REVIEW") == 6


def test_streamlit_app_renders_records():
    from streamlit.testing.v1 import AppTest

    from eln_foundry.pipeline import Registry, analyze
    t = expected("A-CC-001")
    rec = analyze(FX / t["file"], t["identifier"])
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.session_state["records"] = [rec]
    at.session_state["registry"] = Registry()
    at.session_state["current"] = rec.record_id
    at.run()
    assert not at.exception
    assert any("Validated" in s.value for s in at.subheader)
    assert len(at.dataframe) >= 3
