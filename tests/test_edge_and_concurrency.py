import random
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from bondengine.analytics import analytics
from bondengine.bond import Bond, accrued_interest, cash_flows
from bondengine.daycount import DayCount
from bondengine.pricing import clean_price, dirty_price
from bondengine.schedule import add_months, coupon_dates
from bondengine.solver import yield_from_clean_price


def bond(c="5", issue=date(2020, 1, 15), mat=date(2030, 1, 15), f=2, dc=DayCount.THIRTY_360_US):
    return Bond(D(c), issue, mat, f, dc)


# ---------------- concurrency / determinism ----------------
def test_results_identical_across_threads():
    """Decimal precision is per-thread: a worker thread must give bit-identical results."""
    b, s = bond("6.5"), date(2023, 4, 3)
    ref = (dirty_price(b, s, D("5.25")), analytics(b, s, D("5.25")), yield_from_clean_price(b, s, D("101.5")))

    def work(_):
        return (dirty_price(b, s, D("5.25")), analytics(b, s, D("5.25")), yield_from_clean_price(b, s, D("101.5")))

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(work, range(64)))
    assert all(r == ref for r in results)


def test_engine_is_deterministic_run_to_run():
    b, s = bond("4.2", f=4, dc=DayCount.ACT_ACT_ISDA), date(2024, 2, 29)
    assert {str(dirty_price(b, s, D("3.3"))) for _ in range(20)} == {str(dirty_price(b, s, D("3.3")))}


def test_outputs_are_decimal_never_float():
    b, s = bond(), date(2023, 4, 3)
    a = analytics(b, s, D(5))
    assert all(isinstance(x, D) for x in (dirty_price(b, s, D(5)), clean_price(b, s, D(5)), accrued_interest(b, s),
                                          a.modified_duration, a.convexity, a.dv01))


# ---------------- calendar edge cases ----------------
def test_leap_day_maturity_stays_end_of_month():
    s = coupon_dates(date(2024, 1, 1), date(2028, 2, 29), 2)
    assert date(2027, 8, 31) in s and date(2027, 2, 28) in s and date(2026, 8, 31) in s


def test_settlement_on_coupon_date_has_zero_accrued_and_par_price():
    b = bond("5")
    assert accrued_interest(b, date(2025, 7, 15)) == 0
    assert abs(clean_price(b, date(2025, 7, 15), D(5)) - 100) < D("1e-30")


def test_settlement_on_issue_date_and_day_before_maturity():
    b = bond()
    assert dirty_price(b, b.issue_date, D(5)) > 0
    p = dirty_price(b, date(2030, 1, 14), D(5))       # one day left: ~ face + coupon
    assert D(100) < p < D(103)


def test_one_day_bond_and_hundred_year_bond():
    one = Bond(D(5), date(2024, 1, 1), date(2024, 1, 2), 1, DayCount.ACT_365F)
    assert dirty_price(one, date(2024, 1, 1), D(5)) > 100
    century = Bond(D(4), date(2020, 1, 1), date(2120, 1, 1), 2, DayCount.ACT_ACT_ISDA)
    a = analytics(century, date(2020, 1, 1), D(4))
    assert abs(dirty_price(century, date(2020, 1, 1), D(4)) - 100) < D("1e-25") and a.macaulay_duration < 100


def test_monthly_bond_with_360_flows():
    b = Bond(D(6), date(2020, 1, 31), date(2050, 1, 31), 12, DayCount.ACT_360)
    flows = cash_flows(b, date(2020, 1, 31))
    assert len(flows) == 360 and abs(dirty_price(b, date(2020, 1, 31), D(6)) - 100) < D("1e-25")


@pytest.mark.parametrize("y", ["-50", "-5", "0", "0.0001", "25", "500"])
def test_extreme_yields_price_finitely_and_positive(y):
    p = dirty_price(bond(), date(2023, 4, 3), D(y))
    assert p.is_finite() and p > 0


def test_tiny_and_zero_coupon():
    assert dirty_price(bond("0.0001"), date(2023, 4, 3), D(5)) > 0
    assert analytics(bond("0"), date(2023, 4, 3), D(5)).dv01 > 0


# ---------------- randomised invariants ----------------
def _random_bond(rng):
    issue = date(2012, 1, 1) + timedelta(days=rng.randrange(0, 4000))
    mat = issue + timedelta(days=rng.randrange(30, 365 * 40))
    b = Bond(D(str(round(rng.uniform(0, 15), 3))), issue, mat, rng.choice([1, 2, 4, 12]), rng.choice(list(DayCount)))
    settle = issue + timedelta(days=rng.randrange(0, (mat - issue).days))
    return b, settle


def test_random_schedule_and_pricing_invariants():
    rng = random.Random(2024)
    for _ in range(300):
        b, settle = _random_bond(rng)
        sch = b.schedule
        assert sch == sorted(set(sch)) and sch[-1] == b.maturity_date and sch[0] <= b.issue_date
        step = 12 // b.frequency
        months = [(sch[i + 1].year - sch[i].year) * 12 + sch[i + 1].month - sch[i].month for i in range(len(sch) - 1)]
        assert set(months) == {step}
        acc = accrued_interest(b, settle)
        assert 0 <= acc <= b.coupon_per_period
        y = D(str(round(rng.uniform(0.1, 15), 3)))
        dp = dirty_price(b, settle, y)
        assert abs(clean_price(b, settle, y) + acc / b.face_value * 100 - dp) < D("1e-28")
        assert dp > dirty_price(b, settle, y + D("0.5"))                       # monotone in yield
        a = analytics(b, settle, y)
        assert a.modified_duration > 0 and a.convexity > 0 and a.dv01 > 0
        last = len(cash_flows(b, settle))
        assert a.macaulay_duration <= D(last) / D(b.frequency) + D("1e-12")     # cannot exceed time to last flow


def test_face_value_scaling_invariance():
    """Price per 100 face must not depend on the face amount."""
    s = date(2023, 4, 3)
    p1 = dirty_price(Bond(D(6), date(2020, 1, 15), date(2030, 1, 15), 2, face_value=D(100)), s, D(5))
    p2 = dirty_price(Bond(D(6), date(2020, 1, 15), date(2030, 1, 15), 2, face_value=D(1_000_000)), s, D(5))
    assert abs(p1 - p2) < D("1e-28")
