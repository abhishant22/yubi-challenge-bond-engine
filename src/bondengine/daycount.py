"""Day-count conventions. All results are exact Decimals (no float drift)."""
from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
from enum import Enum

from .precision import precise


class DayCount(str, Enum):
    THIRTY_360_US = "30/360 US"      # US (Bond Basis) 30/360
    THIRTY_E_360 = "30E/360"         # Eurobond basis
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ISDA = "ACT/ACT ISDA"


def _is_last_day_of_feb(d: date) -> bool:
    return d.month == 2 and d.day == calendar.monthrange(d.year, 2)[1]


def days_30_360_us(d1: date, d2: date) -> int:
    """NASD / US 30/360 with the February end-of-month rules."""
    dd1, dd2 = d1.day, d2.day
    if _is_last_day_of_feb(d1) and _is_last_day_of_feb(d2):
        dd2 = 30
    if _is_last_day_of_feb(d1):
        dd1 = 30
    if dd2 == 31 and dd1 >= 30:
        dd2 = 30
    if dd1 == 31:
        dd1 = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (dd2 - dd1)


def days_30e_360(d1: date, d2: date) -> int:
    dd1, dd2 = min(d1.day, 30), min(d2.day, 30)
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (dd2 - dd1)


def day_count(d1: date, d2: date, conv: DayCount) -> int:
    """Number of days between d1 and d2 according to the convention's counting rule."""
    if d2 < d1:
        raise ValueError("d2 must not be before d1")
    if conv is DayCount.THIRTY_360_US:
        return days_30_360_us(d1, d2)
    if conv is DayCount.THIRTY_E_360:
        return days_30e_360(d1, d2)
    return (d2 - d1).days  # ACT/*


def _year_days(y: int) -> int:
    return 366 if calendar.isleap(y) else 365


@precise
def year_fraction(d1: date, d2: date, conv: DayCount) -> Decimal:
    """Year fraction between d1 and d2 under the given convention."""
    if d2 < d1:
        raise ValueError("d2 must not be before d1")
    if conv in (DayCount.THIRTY_360_US, DayCount.THIRTY_E_360, DayCount.ACT_360):
        return Decimal(day_count(d1, d2, conv)) / Decimal(360)
    if conv is DayCount.ACT_365F:
        return Decimal((d2 - d1).days) / Decimal(365)
    # ACT/ACT ISDA: split the period at calendar-year boundaries
    if d1 == d2:
        return Decimal(0)
    if d1.year == d2.year:
        return Decimal((d2 - d1).days) / Decimal(_year_days(d1.year))
    first = Decimal((date(d1.year + 1, 1, 1) - d1).days) / Decimal(_year_days(d1.year))
    last = Decimal((d2 - date(d2.year, 1, 1)).days) / Decimal(_year_days(d2.year))
    return first + Decimal(d2.year - d1.year - 1) + last
