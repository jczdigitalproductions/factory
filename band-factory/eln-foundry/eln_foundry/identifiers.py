"""CUSIP / ISIN validation (check digits) and normalisation."""
from __future__ import annotations

import re

CUSIP_RE = re.compile(r"\b([0-9A-Z]{6}[0-9A-Z*@#]{2}[0-9])\b")
ISIN_RE = re.compile(r"\b([A-Z]{2}[0-9A-Z]{9}[0-9])\b")


def _char_value(c: str) -> int:
    if c.isdigit():
        return int(c)
    if c.isalpha():
        return ord(c) - ord("A") + 10
    return {"*": 36, "@": 37, "#": 38}[c]


def cusip_check_digit(base8: str) -> str:
    total = 0
    for i, c in enumerate(base8.upper()):
        v = _char_value(c)
        if i % 2 == 1:
            v *= 2
        total += v // 10 + v % 10
    return str((10 - total % 10) % 10)


def is_valid_cusip(s: str) -> bool:
    s = (s or "").strip().upper()
    return bool(re.fullmatch(r"[0-9A-Z]{6}[0-9A-Z*@#]{2}[0-9]", s)) and cusip_check_digit(s[:8]) == s[8]


def isin_check_digit(base11: str) -> str:
    digits = "".join(str(_char_value(c)) for c in base11.upper())
    total = 0
    for i, d in enumerate(reversed(digits)):
        v = int(d)
        if i % 2 == 0:
            v *= 2
        total += v // 10 + v % 10
    return str((10 - total % 10) % 10)


def is_valid_isin(s: str) -> bool:
    s = (s or "").strip().upper()
    return bool(re.fullmatch(r"[A-Z]{2}[0-9A-Z]{9}[0-9]", s)) and isin_check_digit(s[:11]) == s[11]


def kind_of(identifier: str) -> str | None:
    s = (identifier or "").strip().upper()
    if len(s) == 9 and is_valid_cusip(s):
        return "CUSIP"
    if len(s) == 12 and is_valid_isin(s):
        return "ISIN"
    return None


def cusip_from_isin(isin: str) -> str | None:
    """US/CA ISINs embed the CUSIP in characters 3-11."""
    isin = isin.upper()
    if is_valid_isin(isin) and isin[:2] in ("US", "CA") and is_valid_cusip(isin[2:11]):
        return isin[2:11]
    return None


def isin_from_cusip(cusip: str, country: str = "US") -> str:
    base = country + cusip.upper()
    return base + isin_check_digit(base)
