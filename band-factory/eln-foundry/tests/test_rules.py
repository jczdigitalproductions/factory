"""Payoff-rule semantics: barriers at / just below / just above, worst-of S/I, coupon scaling, autocall."""
import pytest

from eln_foundry.rules import (CallRule, CouponRule, Observation, PayoffRule, evaluate, maturity_payment,
                               performance)

EPS = 1e-6
INIT = {"SPX": 5000.0, "RTY": 2000.0}


def cc_rule(op=">=", barrier=70.0, n=4):
    return CouponRule(annual_rate_pct=7.25, frequency_per_year=4, periodic_rate_pct=1.8125, periodic_basis="stated",
                      barrier_pct=barrier, operator=op, aggregation="worst_of",
                      observations=[Observation(f"2025-0{i}-01", f"2025-0{i}-05") for i in range(1, n + 1)])


# ---------------------------------------------------------------- worst-of uses each underlier's own S/I
def test_worst_of_uses_ratio_not_raw_level():
    # RTY has the lower raw level but SPX has the worse performance
    lv = {"SPX": 3000.0, "RTY": 1900.0}   # SPX 60%, RTY 95%
    assert performance(lv, INIT, "worst_of") == pytest.approx(0.60)
    assert min(lv.values()) / INIT["RTY"] != pytest.approx(0.60)  # a naive min(level) would be wrong


# ---------------------------------------------------------------- coupon barrier (>=)
@pytest.mark.parametrize("pct, paid", [(70.0, True), (70.0 - EPS, False), (70.0 + EPS, True)])
def test_coupon_barrier_boundaries(pct, paid):
    c = cc_rule()
    path = {o.observation_date: {"SPX": 5000 * pct / 100, "RTY": 2000.0} for o in c.observations}
    flows = evaluate(INIT, path, c, None, PayoffRule("barrier", "worst_of", 60.0, "<"), c.observations[-1].observation_date)
    coupons = [f for f in flows if f.kind == "coupon"]
    assert (len(coupons) == 4) is paid and (len(coupons) == 0) is (not paid)


def test_strict_operator_differs_at_exact_barrier():
    c = cc_rule(op=">")
    path = {o.observation_date: {"SPX": 3500.0, "RTY": 2000.0} for o in c.observations}  # exactly 70%
    flows = evaluate(INIT, path, c, None, PayoffRule("barrier", "worst_of", 60.0, "<"), c.observations[-1].observation_date)
    assert not [f for f in flows if f.kind == "coupon"]


# ---------------------------------------------------------------- downside barrier (< triggers loss)
@pytest.mark.parametrize("pct, expected", [(60.0, 100.0), (60.0 - EPS, 60.0 - EPS), (60.0 + EPS, 100.0)])
def test_downside_barrier_boundaries(pct, expected):
    rule = PayoffRule("barrier", "worst_of", downside_barrier_pct=60.0, loss_operator="<")
    assert maturity_payment(rule, pct / 100) == pytest.approx(expected, abs=1e-9)


def test_coupon_and_downside_barriers_are_distinct():
    # 65% of initial: below the 70% coupon barrier, above the 60% downside barrier
    c = cc_rule()
    path = {o.observation_date: {"SPX": 3250.0, "RTY": 2000.0} for o in c.observations}
    flows = evaluate(INIT, path, c, None, PayoffRule("barrier", "worst_of", 60.0, "<"), c.observations[-1].observation_date)
    assert [f.kind for f in flows] == ["maturity_redemption"] and flows[0].amount_pct == 100.0


# ---------------------------------------------------------------- coupon scaling
def test_coupon_scaling_quarterly_and_monthly():
    assert 7.25 / 4 == pytest.approx(1.8125)          # $18.125 per $1,000
    assert 9.00 / 12 == pytest.approx(0.75)           # $7.50 per $1,000
    c = cc_rule()
    path = {o.observation_date: {"SPX": 5000.0, "RTY": 2000.0} for o in c.observations}
    flows = evaluate(INIT, path, c, None, PayoffRule("barrier", "worst_of", 60.0, "<"), c.observations[-1].observation_date)
    assert sum(f.amount_pct for f in flows if f.kind == "coupon") == pytest.approx(7.25)  # 4 x 1.8125 = one year


def test_no_periodic_coupon_means_no_evaluation():
    c = cc_rule()
    c.periodic_rate_pct = None
    path = {o.observation_date: {"SPX": 5000.0, "RTY": 2000.0} for o in c.observations}
    with pytest.raises(ValueError):
        evaluate(INIT, path, c, None, PayoffRule("barrier", "worst_of", 60.0, "<"), c.observations[-1].observation_date)


# ---------------------------------------------------------------- autocall terminates later cash flows
def test_autocall_terminates_later_flows():
    obs = [Observation(f"2025-{m:02d}-01", f"2025-{m:02d}-05", True, m >= 2) for m in range(1, 7)]
    c = CouponRule(annual_rate_pct=9.0, frequency_per_year=12, periodic_rate_pct=0.75, barrier_pct=65.0,
                   aggregation="worst_of", observations=obs)
    k = CallRule(trigger_pct=100.0, aggregation="worst_of", observations=[o for o in obs if o.callable])
    path = {o.observation_date: {"SPX": 4000.0, "RTY": 2000.0} for o in obs}   # 80%: coupons, no call
    path["2025-03-01"] = {"SPX": 5000.0, "RTY": 2100.0}                        # worst 100%: call
    flows = evaluate(INIT, path, c, k, PayoffRule("barrier", "worst_of", 55.0, "<"), obs[-1].observation_date)
    assert [f.kind for f in flows] == ["coupon", "coupon", "coupon", "call_redemption"]
    assert flows[-1].date == "2025-03-05"
    assert not [f for f in flows if f.date > "2025-03-05"]


def test_autocall_not_on_non_callable_date():
    obs = [Observation(f"2025-{m:02d}-01", None, True, m >= 3) for m in range(1, 5)]
    c = CouponRule(annual_rate_pct=9.0, frequency_per_year=12, periodic_rate_pct=0.75, barrier_pct=65.0,
                   aggregation="worst_of", observations=obs)
    k = CallRule(trigger_pct=100.0, aggregation="worst_of", observations=[o for o in obs if o.callable])
    path = {o.observation_date: {"SPX": 5500.0, "RTY": 2200.0} for o in obs}
    flows = evaluate(INIT, path, c, k, PayoffRule("barrier", "worst_of", 55.0, "<"), obs[-1].observation_date)
    assert flows[-1].kind == "call_redemption" and flows[-1].date == "2025-03-01"


# ---------------------------------------------------------------- buffered participation
@pytest.mark.parametrize("perf, expected", [
    (1.10, 115.0),          # 150% x 10%
    (1.30, 132.0),          # capped at 32%
    (1.00, 100.0),
    (0.85, 100.0),          # exactly at buffer level
    (0.85 - EPS, 100.0 - EPS * 100),
    (0.60, 75.0),           # 1:1 beyond 15% buffer
])
def test_buffered_payoff(perf, expected):
    r = PayoffRule("buffered_participation", "single", participation_pct=150.0, max_return_pct=32.0, buffer_pct=15.0)
    assert maturity_payment(r, perf) == pytest.approx(expected, abs=1e-6)
    assert r.max_payoff() == 132.0 and r.min_payoff() == 15.0
