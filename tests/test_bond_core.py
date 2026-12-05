from datetime import date
from decimal import Decimal as D

import pytest

from bondengine.bond import Bond, accrued_interest, cash_flows
from bondengine.daycount import DayCount, day_count, year_fraction
from bondengine.pricing import clean_price, dirty_price
from bondengine.schedule import add_months, coupon_dates


# ---------- day counts ----------
def test_30_360_us_month_end_rules():
    assert day_count(date(2023, 1, 31), date(2023, 3, 31), DayCount.THIRTY_360_US) == 60
    assert day_count(date(2023, 2, 28), date(2023, 3, 31), DayCount.THIRTY_360_US) == 30
    assert day_count(date(2023, 1, 30), date(2023, 3, 31), DayCount.THIRTY_360_US) == 60


def test_30e_360_differs_from_us_when_start_is_before_30th_and_end_is_31st():
    d1, d2 = date(2023, 1, 29), date(2023, 3, 31)
    assert day_count(d1, d2, DayCount.THIRTY_E_360) == 61   # 31st always becomes 30th
    assert day_count(d1, d2, DayCount.THIRTY_360_US) == 62  # 31st stays 31 when start day < 30
    d1 = date(2023, 1, 30)  # start on the 30th: both conventions agree
    assert day_count(d1, d2, DayCount.THIRTY_E_360) == day_count(d1, d2, DayCount.THIRTY_360_US) == 60


def test_act_conventions():
    d1, d2 = date(2024, 1, 1), date(2025, 1, 1)  # 366 actual days
    assert year_fraction(d1, d2, DayCount.ACT_360) == D(366) / D(360)
    assert year_fraction(d1, d2, DayCount.ACT_365F) == D(366) / D(365)
    assert year_fraction(d1, d2, DayCount.ACT_ACT_ISDA) == D(1)


def test_act_act_isda_spans_leap_year_exactly():
    assert year_fraction(date(2019, 7, 1), date(2021, 7, 1), DayCount.ACT_ACT_ISDA) == D(2)


def test_day_count_rejects_reversed_dates():
    with pytest.raises(ValueError):
        year_fraction(date(2024, 5, 1), date(2024, 4, 1), DayCount.ACT_360)


# ---------- schedules ----------
def test_add_months_clamps_day():
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2023, 3, 31), -1) == date(2023, 2, 28)


def test_schedule_semiannual_regular():
    s = coupon_dates(date(2020, 1, 15), date(2025, 1, 15), 2)
    assert s[0] == date(2020, 1, 15) and s[-1] == date(2025, 1, 15)
    assert len(s) == 11  # start + 10 coupons
    assert s == sorted(set(s))


def test_schedule_end_of_month_rule():
    s = coupon_dates(date(2028, 1, 1), date(2030, 2, 28), 2)
    assert date(2029, 8, 31) in s and date(2029, 2, 28) in s


def test_schedule_rejects_bad_inputs():
    with pytest.raises(ValueError):
        coupon_dates(date(2025, 1, 1), date(2024, 1, 1), 2)
    with pytest.raises(ValueError):
        coupon_dates(date(2020, 1, 1), date(2025, 1, 1), 3)


# ---------- bond / cash flows / accrued ----------
def make_bond(c="6", freq=2, dc=DayCount.THIRTY_360_US, issue=date(2020, 1, 15), mat=date(2030, 1, 15)):
    return Bond(D(c), issue, mat, freq, dc)


def test_cash_flows_sum_and_principal_at_maturity_only():
    b = make_bond()
    flows = cash_flows(b, date(2020, 1, 15) )
    assert len(flows) == 20
    assert sum(f.principal for f in flows) == D(100)
    assert flows[-1].principal == D(100) and flows[0].principal == 0
    assert all(f.interest == D(3) for f in flows)


def test_accrued_zero_on_coupon_date_and_below_one_coupon_otherwise():
    b = make_bond()
    assert accrued_interest(b, date(2025, 7, 15)) == 0
    a = accrued_interest(b, date(2025, 9, 15))  # 2 of 6 months on 30/360
    assert a == D(3) * D(60) / D(180)
    assert 0 < accrued_interest(b, date(2025, 12, 14)) < b.coupon_per_period


def test_bond_validation():
    with pytest.raises(ValueError):
        Bond(D(-1), date(2020, 1, 1), date(2030, 1, 1))
    with pytest.raises(ValueError):
        Bond(D(5), date(2020, 1, 1), date(2030, 1, 1), face_value=D(0))


# ---------- pricing invariants ----------
def test_par_bond_prices_at_par_on_coupon_date():
    b = make_bond("6")
    assert abs(dirty_price(b, date(2022, 7, 15), D(6)) - D(100)) < D("1e-30")


def test_matches_independent_closed_form_annuity():
    b = make_bond("6")
    y, f, n = D("0.05"), D(2), 20
    i = y / f
    closed = D(3) * (1 - (1 + i) ** (-n)) / i + D(100) * (1 + i) ** (-n)
    assert abs(dirty_price(b, date(2020, 1, 15), D(5)) - closed) < D("1e-30")


def test_off_coupon_par_yield_closed_form():
    # at ytm == coupon, dirty price = 100 * (1 + c/f)^(1-w)
    b = make_bond("6")
    settle = date(2022, 9, 15)  # 2 months into a 6-month period -> w = 120/180
    w = D(120) / D(180)
    expected = D(100) * (1 + D("0.03")) ** (1 - w)
    assert abs(dirty_price(b, settle, D(6)) - expected) < D("1e-25")


def test_price_strictly_decreasing_in_yield():
    b = make_bond("5")
    prices = [dirty_price(b, date(2023, 3, 10), D(y)) for y in range(0, 16)]
    assert all(p1 > p2 for p1, p2 in zip(prices, prices[1:]))


def test_clean_plus_accrued_equals_dirty():
    b = make_bond("7.25", freq=4, dc=DayCount.ACT_ACT_ISDA)
    s = date(2024, 5, 20)
    acc = accrued_interest(b, s)
    assert abs(clean_price(b, s, D("6.1")) + acc - dirty_price(b, s, D("6.1"))) < D("1e-30")


def test_zero_coupon_bond():
    b = Bond(D(0), date(2020, 1, 1), date(2025, 1, 1), 2, DayCount.THIRTY_360_US)
    p = dirty_price(b, date(2020, 1, 1), D(4))
    assert abs(p - D(100) / (D("1.02") ** 10)) < D("1e-30")


def test_zero_yield_returns_sum_of_cash_flows():
    b = make_bond("6")
    assert dirty_price(b, date(2020, 1, 15), D(0)) == D(100) + D(3) * 20


def test_pricing_is_deterministic():
    b = make_bond("5.5")
    assert dirty_price(b, date(2023, 4, 3), D("4.7")) == dirty_price(b, date(2023, 4, 3), D("4.7"))


def test_settlement_outside_life_raises():
    b = make_bond()
    with pytest.raises(ValueError):
        dirty_price(b, date(2030, 1, 15), D(5))
    with pytest.raises(ValueError):
        dirty_price(b, date(2019, 1, 1), D(5))
