"""Turn a PDF or saved SEC HTML filing into located lines of text.

Every line carries a locator ("page 3" or "section 'Key Terms'") so each extracted
term can point back to its source.
"""
from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

MIN_READABLE_CHARS = 200


@dataclass
class Line:
    locator: str
    text: str
    cells: list[str] | None = None  # table row cells when the line came from a table


@dataclass
class Document:
    sha256: str
    kind: str  # "pdf" | "html"
    filename: str
    lines: list[Line] = field(default_factory=list)
    readable: bool = True
    note: str = ""

    @property
    def full_text(self) -> str:
        return "\n".join(l.text for l in self.lines)

    def sections(self) -> dict[str, list[Line]]:
        out: dict[str, list[Line]] = {}
        for l in self.lines:
            out.setdefault(l.locator, []).append(l)
        return out


def clean(s: str) -> str:
    s = s.replace("\xa0", " ").replace(" ", " ").replace("​", "")
    s = s.replace("’", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-")
    return re.sub(r"[ \t]+", " ", s).strip()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(path_or_bytes: str | Path | bytes, filename: str | None = None) -> Document:
    if isinstance(path_or_bytes, (str, Path)):
        p = Path(path_or_bytes)
        data = p.read_bytes()
        filename = filename or p.name
    else:
        data = path_or_bytes
        filename = filename or "upload"
    digest = sha256_bytes(data)
    is_pdf = data[:5] == b"%PDF-" or filename.lower().endswith(".pdf")
    doc = _load_pdf(data, digest, filename) if is_pdf else _load_html(data, digest, filename)
    if sum(len(l.text) for l in doc.lines) < MIN_READABLE_CHARS:
        doc.readable = False
        doc.note = doc.note or "too little machine-readable text (scanned or image-only?)"
    return doc


# --- PDF -------------------------------------------------------------------
def _load_pdf(data: bytes, digest: str, filename: str) -> Document:
    import pdfplumber

    doc = Document(digest, "pdf", filename)
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for i, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                for raw in text.splitlines():
                    t = clean(raw)
                    if not t:
                        continue
                    cells = [clean(c) for c in t.split(" | ")] if " | " in t else None
                    doc.lines.append(Line(f"page {i}", t, cells))
    except Exception as e:  # corrupt / encrypted PDFs go to review, never crash
        doc.readable = False
        doc.note = f"PDF could not be read: {type(e).__name__}: {e}"
    return doc


# --- HTML ------------------------------------------------------------------
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5"}


def _load_html(data: bytes, digest: str, filename: str) -> Document:
    from bs4 import BeautifulSoup

    doc = Document(digest, "html", filename)
    try:
        soup = BeautifulSoup(data, "lxml")
    except Exception as e:
        doc.readable = False
        doc.note = f"HTML could not be parsed: {e}"
        return doc
    for t in soup(["script", "style", "head"]):
        t.decompose()
    section = "document start"
    body = soup.body or soup
    for el in body.find_all(list(HEADING_TAGS) + ["p", "tr", "li", "div"]):
        name = el.name
        if name == "div" and el.find(["p", "tr", "table", "div", "li"] + list(HEADING_TAGS)):
            continue  # container div: its children are visited
        if name in ("p", "li", "div") and el.find_parent("tr"):
            continue
        if name in HEADING_TAGS or _is_bold_heading(el):
            title = clean(el.get_text(" "))
            if title:
                section = title[:80]
            continue
        if name == "tr":
            cells = [clean(c.get_text(" ")) for c in el.find_all(["td", "th"])]
            cells = [c for c in cells if c]
            if cells:
                doc.lines.append(Line(f"section '{section}'", " | ".join(cells), cells))
            continue
        text = clean(el.get_text(" "))
        if text:
            doc.lines.append(Line(f"section '{section}'", text))
    return doc


def _is_bold_heading(el) -> bool:
    """EDGAR filings often use <p><b>Heading</b></p> instead of <h*>."""
    if el.name != "p":
        return False
    text = clean(el.get_text(" "))
    if not text or len(text) > 80 or text.endswith(".") or ":" in text:
        return False
    bold = el.find(["b", "strong"])
    return bool(bold) and clean(bold.get_text(" ")) == text
