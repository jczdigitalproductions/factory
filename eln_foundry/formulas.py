"""Render human-readable formulas from validated rules. Units are explicit."""
from __future__ import annotations

from .rules import CallRule, CouponRule, PayoffRule

FREQ_WORD = {1: "year", 2: "semi-annual period", 4: "quarter", 12: "month"}


def _perf(agg: str, t: str) -> str:
    return f"MIN_i(S_i({t}) / I_i)" if agg == "worst_of" else f"S({t}) / I"


def _pct(x: float) -> str:
    return f"{x:.4f}".rstrip("0").rstrip(".") + "%"


def coupon_formula(c: CouponRule | None) -> str | None:
    if c is None or c.barrier_pct is None or c.annual_rate_pct is None:
        return None
    per = FREQ_WORD.get(c.frequency_per_year or 0, "period")
    if c.periodic_rate_pct is not None:
        pay = f"{_pct(c.periodic_rate_pct)} of Principal per {per} ({_pct(c.annual_rate_pct)} p.a.)"
    else:
        pay = f"coupon at {_pct(c.annual_rate_pct)} p.a. [periodic amount not stated in document]"
    return (f"On each Coupon Observation Date t (n={len(c.observations)}): "
            f"IF {_perf(c.aggregation, 't')} {c.operator} {_pct(c.barrier_pct)} THEN {pay} ELSE 0. "
            f"Units: S/I is a unitless ratio of the closing level to the Initial Level, expressed in %; "
            f"payment in % of Principal.")


def call_formula(c: CallRule | None) -> str | None:
    if c is None or c.trigger_pct is None:
        return None
    return (f"On each Call Observation Date t (n={len(c.observations)}): "
            f"IF {_perf(c.aggregation, 't')} {c.operator} {_pct(c.trigger_pct)} THEN redeem at "
            f"{_pct(c.redemption_pct)} of Principal plus that period's coupon; no later payments.")


def payoff_formula(p: PayoffRule | None) -> str | None:
    if p is None:
        return None
    x = _perf(p.aggregation, "T")
    if p.kind == "barrier" and p.downside_barrier_pct is not None:
        return (f"At maturity T, with X = {x}: IF X {p.loss_operator} {_pct(p.downside_barrier_pct)} "
                f"THEN 100% x X of Principal ELSE 100% of Principal. Units: X in % of Initial Level; payment in % of Principal.")
    if p.kind == "buffered_participation" and None not in (p.participation_pct, p.buffer_pct):
        cap = f"MIN({_pct(p.participation_pct)} x (X - 100%), {_pct(p.max_return_pct)})" if p.max_return_pct is not None \
            else f"{_pct(p.participation_pct)} x (X - 100%)"
        dr = "" if p.downside_rate == 1.0 else f"{p.downside_rate:g} x "
        return (f"At maturity T, with X = {x}: IF X > 100% THEN 100% + {cap}; "
                f"IF {_pct(100 - p.buffer_pct)} <= X <= 100% THEN 100%; "
                f"IF X < {_pct(100 - p.buffer_pct)} THEN 100% - {dr}({_pct(100 - p.buffer_pct)} - X). "
                f"Units: X in % of Initial Level; payment in % of Principal.")
    return None
