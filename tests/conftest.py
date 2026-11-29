import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FX = ROOT / "fixtures"


@pytest.fixture
def fx():
    return FX


def expected(name: str) -> dict:
    return json.loads((FX / "expected" / f"{name}.json").read_text())
