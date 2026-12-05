"""Coupon schedule generation (backward from maturity, end-of-month aware)."""
from __future__ import annotations

import calendar
from bisect import bisect_right
from datetime import date

VALID_FREQ = (1, 2, 4, 12)


def _is_eom(d: date) -> bool:
    return d.day == calendar.monthrange(d.year, d.month)[1]


def add_months(d: date, months: int, keep_eom: bool = False) -> date:
    """Add (or subtract) months; clamp the day to the target month's length."""
    total = d.year * 12 + (d.month - 1) + months
    y, m = divmod(total, 12)
    m += 1
    last = calendar.monthrange(y, m)[1]
    day = last if keep_eom else min(d.day, last)
    return date(y, m, day)


def coupon_dates(issue: date, maturity: date, freq: int) -> list[date]:
    """All schedule dates from the last date on/before `issue` up to maturity (inclusive).

    Generated backward from maturity so the final period is always regular.
    The first element is the period start (<= issue); the rest are payment dates.
    """
    if freq not in VALID_FREQ:
        raise ValueError(f"freq must be one of {VALID_FREQ}")
    if maturity <= issue:
        raise ValueError("maturity must be after issue date")
    step = 12 // freq
    eom = _is_eom(maturity)
    dates = [maturity]
    i = 1
    while dates[-1] > issue:
        dates.append(add_months(maturity, -step * i, keep_eom=eom))
        i += 1
    return sorted(dates)


def surrounding_coupons(schedule: list[date], settlement: date) -> tuple[date, date]:
    """(previous coupon date <= settlement, next coupon date > settlement)."""
    if settlement < schedule[0] or settlement >= schedule[-1]:
        raise ValueError("settlement must be within the bond's life (before maturity)")
    i = bisect_right(schedule, settlement)   # schedule is sorted: O(log n)
    return schedule[i - 1], schedule[i]
