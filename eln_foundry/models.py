"""Record model. Every field carries a status and, when extracted, evidence."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field as dc_field
from typing import Any

EXTRACTED = "extracted"      # value found in this document, with evidence
ABSENT = "absent"            # applicable but optional, and the document does not state it
INAPPLICABLE = "inapplicable"  # does not apply to this structure
UNRESOLVED = "unresolved"    # required/expected but could not be determined reliably -> review


@dataclass
class Evidence:
    locator: str   # "page 2" | "section 'Key Terms'"
    excerpt: str   # supporting text, trimmed

    @staticmethod
    def of(line, limit: int = 300) -> "Evidence":
        t = line.text
        return Evidence(line.locator, t if len(t) <= limit else t[: limit - 1] + "…")


@dataclass
class Field:
    value: Any = None
    status: str = UNRESOLVED
    evidence: list[Evidence] = dc_field(default_factory=list)
    note: str = ""

    @classmethod
    def ok(cls, value, *ev: Evidence, note: str = "") -> "Field":
        return cls(value, EXTRACTED, list(ev), note)

    @classmethod
    def absent(cls, note: str = "") -> "Field":
        return cls(None, ABSENT, [], note)

    @classmethod
    def na(cls, note: str = "") -> "Field":
        return cls(None, INAPPLICABLE, [], note)

    @classmethod
    def unresolved(cls, note: str, *ev: Evidence) -> "Field":
        return cls(None, UNRESOLVED, list(ev), note)


@dataclass
class Underlying:
    name: str
    ticker: str | None
    initial_level: float | None
    evidence: list[Evidence] = dc_field(default_factory=list)


@dataclass
class ReviewItem:
    code: str      # e.g. identifier_mismatch, preliminary_document, missing_formula_evidence
    detail: str
    field: str | None = None
    evidence: list[Evidence] = dc_field(default_factory=list)


@dataclass
class Record:
    record_id: str
    expected_identifier: str
    document_sha256: str
    parser_version: str
    filename: str
    source_url: str | None = None
    document_status: str = "unknown"   # final | preliminary | unknown
    issuer_profile: str | None = None
    structure: str | None = None       # contingent_coupon | autocallable_contingent_coupon | buffered_participation
    fields: dict[str, Field] = dc_field(default_factory=dict)
    underlyings: list[Underlying] = dc_field(default_factory=list)
    rules: dict[str, Any] = dc_field(default_factory=dict)   # coupon / call / payoff rule dicts
    formulas: dict[str, str | None] = dc_field(default_factory=dict)
    review: list[ReviewItem] = dc_field(default_factory=list)
    memory_status: str = "not_used"    # available | unavailable | disabled
    memory_hints_used: list[str] = dc_field(default_factory=list)
    duplicate_of: str | None = None
    supersedes: str | None = None
    processed_at: str = ""

    @property
    def eligible_for_sql(self) -> bool:
        return not self.review and self.document_status == "final"

    @property
    def review_status(self) -> str:
        return "validated" if self.eligible_for_sql else "needs_review"

    def value(self, name: str):
        f = self.fields.get(name)
        return f.value if f else None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["review_status"] = self.review_status
        d["eligible_for_sql"] = self.eligible_for_sql
        return d
