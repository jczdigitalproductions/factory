"""Structured coupon / call / maturity-payoff rules and a deterministic evaluator.

Levels are expressed as a fraction of each underlier's own Initial Level (S/I), so
worst-of aggregation is always min_i(S_i / I_i) — never min of raw levels.
Barriers are stored as percent of Initial Level (70.0 means 70%).
Cash amounts are per 100 units of principal (i.e. percent of principal).
"""
from __future__ import annotations

import operator as _op
from dataclasses import asdict, dataclass, field
from typing import Mapping, Sequence

OPS = {">=": _op.ge, ">": _op.gt, "<=": _op.le, "<": _op.lt}


@dataclass
class Observation:
    observation_date: str
    payment_date: str | None = None
    coupon: bool = True
    callable: bool = False


@dataclass
class CouponRule:
    kind: str = "contingent"
    annual_rate_pct: float | None = None       # 7.25 means 7.25% per annum
    frequency_per_year: int | None = None
    periodic_rate_pct: float | None = None     # % of principal paid per period if condition met
    periodic_basis: str | None = None          # "stated" | "document_convention" | None (not derived)
    barrier_pct: float | None = None           # coupon barrier, % of Initial Level
    operator: str = ">="
    aggregation: str = "single"                # single | worst_of
    observations: list[Observation] = field(default_factory=list)


@dataclass
class CallRule:
    kind: str = "automatic"
    trigger_pct: float | None = None
    operator: str = ">="
    aggregation: str = "single"
    redemption_pct: float = 100.0               # principal returned on call, plus that period's coupon
    observations: list[Observation] = field(default_factory=list)


@dataclass
class PayoffRule:
    kind: str = "barrier"   # barrier | buffered_participation
    aggregation: str = "single"
    # barrier
    downside_barrier_pct: float | None = None
    loss_operator: str = "<"          # loss applies when perf <op> barrier
    # buffered participation
    participation_pct: float | None = None   # 150 means 1.5x upside
    max_return_pct: float | None = None      # cap on return, % of principal
    buffer_pct: float | None = None          # 10 means first 10% decline absorbed
    downside_rate: float = 1.0               # loss per 1% decline beyond buffer

    def max_payoff(self) -> float | None:
        if self.kind == "barrier":
            return 100.0
        if self.kind == "buffered_participation":
            return None if self.max_return_pct is None else 100.0 + self.max_return_pct
        return None

    def min_payoff(self) -> float | None:
        if self.kind == "barrier":
            return 0.0
        if self.kind == "buffered_participation" and self.buffer_pct is not None:
            return max(0.0, 100.0 - self.downside_rate * (100.0 - self.buffer_pct))
        return None


# ---------------------------------------------------------------------------
def performance(levels: Mapping[str, float], initials: Mapping[str, float], aggregation: str) -> float:
    """Return the aggregated performance S/I as a fraction (1.0 = at Initial Level)."""
    ratios = {k: levels[k] / initials[k] for k in initials}  # each underlier's OWN S/I first
    if aggregation == "worst_of":
        return min(ratios.values())
    if len(ratios) != 1:
        raise ValueError("single-underlier rule with multiple underliers")
    return next(iter(ratios.values()))


def _meets(perf: float, op: str, pct: float) -> bool:
    # compare in percentage points rounded to avoid float noise at the exact barrier
    return OPS[op](round(perf * 100.0, 10), round(pct, 10))


def maturity_payment(rule: PayoffRule, perf: float) -> float:
    """Principal-repayment amount at maturity, % of principal (coupons excluded)."""
    if rule.kind == "barrier":
        if _meets(perf, rule.loss_operator, rule.downside_barrier_pct):
            return 100.0 * perf
        return 100.0
    if rule.kind == "buffered_participation":
        ret = perf - 1.0
        if ret > 0:
            gain = ret * 100.0 * rule.participation_pct / 100.0
            if rule.max_return_pct is not None:
                gain = min(gain, rule.max_return_pct)
            return 100.0 + gain
        decline = -ret * 100.0
        if decline <= rule.buffer_pct:
            return 100.0
        return max(0.0, 100.0 - rule.downside_rate * (decline - rule.buffer_pct))
    raise ValueError(f"unsupported payoff kind {rule.kind}")


@dataclass
class CashFlow:
    date: str
    amount_pct: float
    kind: str  # coupon | call_redemption | maturity_redemption


def evaluate(
    initials: Mapping[str, float],
    path: Mapping[str, Mapping[str, float]],
    coupon: CouponRule | None,
    call: CallRule | None,
    payoff: PayoffRule,
    final_date: str,
) -> list[CashFlow]:
    """Run a note over a price path {observation_date: {underlier: level}}.

    After an automatic call no later cash flows occur.
    """
    flows: list[CashFlow] = []
    dates = sorted(set(path) - {final_date})
    call_dates = {o.observation_date: o for o in (call.observations if call else [])}
    cpn_dates = {o.observation_date: o for o in (coupon.observations if coupon else [])}
    for d in dates:
        lv = path[d]
        if coupon and d in cpn_dates:
            perf = performance(lv, initials, coupon.aggregation)
            if _meets(perf, coupon.operator, coupon.barrier_pct):
                flows.append(CashFlow(cpn_dates[d].payment_date or d, _periodic(coupon), "coupon"))
        if call and d in call_dates:
            perf = performance(lv, initials, call.aggregation)
            if _meets(perf, call.operator, call.trigger_pct):
                flows.append(CashFlow(call_dates[d].payment_date or d, call.redemption_pct, "call_redemption"))
                return flows  # later cash flows terminate
    lv = path[final_date]
    if coupon and final_date in cpn_dates:
        perf = performance(lv, initials, coupon.aggregation)
        if _meets(perf, coupon.operator, coupon.barrier_pct):
            flows.append(CashFlow(cpn_dates[final_date].payment_date or final_date, _periodic(coupon), "coupon"))
    perf = performance(lv, initials, payoff.aggregation)
    flows.append(CashFlow(final_date, maturity_payment(payoff, perf), "maturity_redemption"))
    return flows


def _periodic(c: CouponRule) -> float:
    if c.periodic_rate_pct is None:
        raise ValueError("periodic coupon not supported by the document; cannot evaluate coupon cash flows")
    return c.periodic_rate_pct


def to_dict(rule) -> dict | None:
    return asdict(rule) if rule is not None else None


def from_dict(kind: str, d: dict | None):
    if d is None:
        return None
    d = dict(d)
    obs = [Observation(**o) for o in d.pop("observations", [])]
    cls = {"coupon": CouponRule, "call": CallRule, "payoff": PayoffRule}[kind]
    r = cls(**d)
    if hasattr(r, "observations"):
        r.observations = obs
    return r
