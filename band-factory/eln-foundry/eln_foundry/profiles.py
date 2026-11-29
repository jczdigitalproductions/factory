"""Issuer terminology profiles.

A profile maps canonical field names to the labels an issuer uses. Labels only tell the
parser WHERE to look; every value still has to be read from the note's own text.
Reviewed aliases recalled from Cognee are merged in at runtime (see memory.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field

GENERIC_LABELS: dict[str, list[str]] = {
    "issuer": ["Issuer"],
    "identifier": ["CUSIP / ISIN", "CUSIP/ISIN", "CUSIP", "ISIN", "CUSIP Number"],
    "currency": ["Currency", "Settlement Currency", "Denomination Currency", "Denominations", "Principal Amount"],
    "pricing_date": ["Pricing Date", "Trade Date", "Strike Date"],
    "maturity": ["Maturity Date", "Stated Maturity Date", "Maturity"],
    "coupon_rate": ["Contingent Coupon Rate", "Contingent Interest Rate", "Coupon Rate", "Interest Rate"],
    "coupon_payment": ["Contingent Coupon", "Contingent Interest Payment", "Contingent Coupon Payment",
                       "Coupon Payment"],
    "coupon_barrier": ["Coupon Barrier", "Interest Barrier", "Coupon Threshold", "Coupon Barrier Level"],
    "downside_barrier": ["Downside Barrier", "Trigger Value", "Downside Threshold", "Barrier Level",
                         "Knock-In Level", "Trigger Level"],
    "call_trigger": ["Call Value", "Autocall Level", "Call Threshold", "Call Barrier", "Autocall Barrier"],
    "call_terms": ["Automatic Call", "Early Redemption", "Automatic Early Redemption", "Autocall"],
    "participation": ["Upside Participation Rate", "Participation Rate", "Leverage Factor"],
    "max_return": ["Maximum Return", "Cap", "Maximum Payment at Maturity"],
    "buffer": ["Buffer Amount", "Buffer Percentage", "Buffer"],
    "buffer_level": ["Buffer Level"],
    "underlying": ["Underlying", "Reference Asset", "Underlier"],
    "initial_level": ["Initial Level", "Initial Value", "Starting Level", "Initial Underlying Level"],
    "memory_coupon": ["Memory Coupon", "Memory Feature"],
}

# Section headings that hold the maturity-payoff description
PAYOFF_SECTIONS = ["Payment at Maturity", "Payment upon Maturity", "Redemption Amount", "Cash Settlement Amount"]
SCHEDULE_DATE_HEADERS = ["Coupon Observation Date", "Review Date", "Observation Date", "Valuation Date",
                         "Call Observation Date"]
CALL_FLAG_HEADERS = ["Autocall eligible", "Callable", "Call Observation"]


@dataclass
class IssuerProfile:
    key: str
    names: list[str]
    labels: dict[str, list[str]] = field(default_factory=dict)
    supported: bool = True

    def labels_for(self, canonical: str) -> list[str]:
        own = self.labels.get(canonical, [])
        return own + [l for l in GENERIC_LABELS.get(canonical, []) if l not in own]


PROFILES = [
    IssuerProfile("aldermoor", ["Aldermoor Bank N.A.", "Aldermoor Bank"], {
        "pricing_date": ["Pricing Date"],
        "coupon_barrier": ["Coupon Barrier"],
        "downside_barrier": ["Downside Barrier"],
    }),
    IssuerProfile("kestrel", ["Kestrel Financial Corp.", "KESTREL FINANCIAL CORP."], {
        "pricing_date": ["Trade Date"],
        "coupon_barrier": ["Interest Barrier"],
        "downside_barrier": ["Trigger Value"],
        "call_trigger": ["Call Value"],
    }),
]


def detect(text: str) -> IssuerProfile | None:
    low = text.lower()
    for p in PROFILES:
        if any(n.lower() in low for n in p.names):
            return p
    return None


def generic() -> IssuerProfile:
    return IssuerProfile("generic", [], {}, supported=False)
