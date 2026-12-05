"""Bond term sheet, cash flows and accrued interest. Decimal arithmetic throughout."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from functools import cached_property

from .daycount import DayCount, day_count
from .precision import CONTEXT, precise
from .schedule import coupon_dates, surrounding_coupons

HUNDRED = Decimal(100)
MIN_YIELD_PCT = Decimal("-99.9")   # financial sanity floor, enforced by every pricing entry point


@dataclass(frozen=True)
class Bond:
    coupon_rate: Decimal            # annual rate in percent, e.g. Decimal("6.5")
    issue_date: date
    maturity_date: date
    frequency: int = 2              # coupons per year: 1, 2, 4 or 12
    day_count: DayCount = DayCount.THIRTY_360_US
    face_value: Decimal = HUNDRED

    def __post_init__(self) -> None:
        if self.coupon_rate < 0:
            raise ValueError("coupon_rate must be >= 0")
        if self.face_value <= 0:
            raise ValueError("face_value must be > 0")
        coupon_dates(self.issue_date, self.maturity_date, self.frequency)  # validates

    @cached_property
    def schedule(self) -> list[date]:
        return coupon_dates(self.issue_date, self.maturity_date, self.frequency)

    @cached_property
    def coupon_per_period(self) -> Decimal:
        with localcontext(CONTEXT):
            return self.face_value * self.coupon_rate / HUNDRED / Decimal(self.frequency)


@dataclass(frozen=True)
class CashFlow:
    pay_date: date
    interest: Decimal
    principal: Decimal

    @property
    def total(self) -> Decimal:
        return self.interest + self.principal


@precise
def cash_flows(bond: Bond, settlement: date) -> list[CashFlow]:
    """Remaining cash flows strictly after settlement (principal repaid at maturity)."""
    surrounding_coupons(bond.schedule, settlement)  # validates settlement is within the bond's life
    cpp, zero = bond.coupon_per_period, Decimal(0)
    return [CashFlow(d, cpp, bond.face_value if d == bond.maturity_date else zero)
            for d in bond.schedule if d > settlement]


@precise
def accrued_interest(bond: Bond, settlement: date) -> Decimal:
    """Accrued interest per `face_value`: coupon * (days accrued / days in period)."""
    prev, nxt = surrounding_coupons(bond.schedule, settlement)
    accrued_days = day_count(prev, settlement, bond.day_count)
    period_days = day_count(prev, nxt, bond.day_count)
    return bond.coupon_per_period * Decimal(accrued_days) / Decimal(period_days)
