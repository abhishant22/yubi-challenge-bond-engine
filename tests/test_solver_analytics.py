import random
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from bondengine.analytics import analytics, price_curve
from bondengine.bond import Bond
from bondengine.daycount import DayCount
from bondengine.pricing import clean_price, dirty_price
from bondengine.solver import SolverError, yield_from_clean_price, yield_from_dirty_price

BOND = Bond(D("6"), date(2020, 1, 15), date(2030, 1, 15), 2, DayCount.THIRTY_360_US)
SETTLE = date(2023, 4, 3)


def test_par_bond_yield_equals_coupon():
    assert abs(yield_from_dirty_price(BOND, date(2022, 7, 15), D(100)) - D(6)) < D("1e-15")


def test_round_trip_known_yield():
    p = clean_price(BOND, SETTLE, D("4.35"))
    assert abs(yield_from_clean_price(BOND, SETTLE, p) - D("4.35")) < D("1e-15")


def test_round_trip_randomised_bonds():
    rng = random.Random(1234)
    convs = list(DayCount)
    for _ in range(150):
        issue = date(2015, 1, 1) + timedelta(days=rng.randrange(0, 1500))
        mat = issue + timedelta(days=rng.randrange(400, 365 * 30))
        b = Bond(D(str(round(rng.uniform(0, 14), 3))), issue, mat,
                 rng.choice([1, 2, 4, 12]), rng.choice(convs))
        settle = issue + timedelta(days=rng.randrange(0, (mat - issue).days - 1))
        y = D(str(round(rng.uniform(-1, 25), 4)))
        p = dirty_price(b, settle, y)
        assert abs(yield_from_dirty_price(b, settle, p) - y) < D("1e-12"), (b, settle, y)


def test_discount_and_premium_bonds_move_in_the_right_direction():
    assert yield_from_clean_price(BOND, SETTLE, D(90)) > D(6)    # discount -> yield above coupon
    assert yield_from_clean_price(BOND, SETTLE, D(110)) < D(6)   # premium  -> yield below coupon


def test_unreachable_or_invalid_prices_raise():
    with pytest.raises(SolverError):
        yield_from_dirty_price(BOND, SETTLE, D(0))
    with pytest.raises(SolverError):
        yield_from_dirty_price(BOND, SETTLE, D(-5))
    with pytest.raises(SolverError):
        yield_from_dirty_price(BOND, SETTLE, D(10_000_000))


def test_extreme_prices_still_solve():
    y_low = yield_from_dirty_price(BOND, SETTLE, D("5"))        # deeply distressed
    assert y_low > D(50)
    assert abs(dirty_price(BOND, SETTLE, y_low) - D(5)) < D("1e-20")


# ---------- analytics ----------
def _bump(y, h):
    return (dirty_price(BOND, SETTLE, y + h) - dirty_price(BOND, SETTLE, y - h)) / (2 * h / 100)


def test_modified_duration_matches_numerical_derivative():
    y = D("5")
    a = analytics(BOND, SETTLE, y)
    numeric = -_bump(y, D("0.0001")) / a.dirty_price
    assert abs(a.modified_duration - numeric) < D("1e-8")


def test_convexity_matches_numerical_second_derivative():
    y, h = D("5"), D("0.001")
    p0, pu, pd = (dirty_price(BOND, SETTLE, v) for v in (y, y + h, y - h))
    numeric = (pu - 2 * p0 + pd) / (h / 100) ** 2 / p0
    assert abs(analytics(BOND, SETTLE, y).convexity - numeric) / numeric < D("1e-6")


def test_macaulay_vs_modified_relationship_and_bounds():
    a = analytics(BOND, SETTLE, D("5"))
    assert abs(a.macaulay_duration - a.modified_duration * (1 + D("0.05") / 2)) < D("1e-30")
    assert 0 < a.macaulay_duration < D((BOND.maturity_date - SETTLE).days) / D(365)


def test_zero_coupon_macaulay_duration_equals_time_to_maturity():
    z = Bond(D(0), date(2020, 1, 1), date(2030, 1, 1), 2, DayCount.THIRTY_360_US)
    a = analytics(z, date(2020, 1, 1), D(5))
    assert abs(a.macaulay_duration - D(10)) < D("1e-25")


def test_dv01_and_elasticity_signs_and_consistency():
    a = analytics(BOND, SETTLE, D("5"))
    assert a.dv01 > 0 and a.yield_elasticity < 0
    assert abs(a.yield_elasticity + a.modified_duration * D("0.05")) < D("1e-30")
    drop = dirty_price(BOND, SETTLE, D("5")) - dirty_price(BOND, SETTLE, D("5.01"))
    assert abs(drop - a.dv01) / a.dv01 < D("0.01")        # 1 bp ~ DV01 (within convexity)


def test_price_curve_is_decreasing_and_convex():
    ys = [D(x) for x in range(1, 16)]
    ps = [p for _, p in price_curve(BOND, SETTLE, ys)]
    assert all(a > b for a, b in zip(ps, ps[1:]))
    diffs = [a - b for a, b in zip(ps, ps[1:])]
    assert all(d1 > d2 for d1, d2 in zip(diffs, diffs[1:]))   # slope flattens -> convex
