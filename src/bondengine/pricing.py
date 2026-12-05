"""Price from yield (street convention). Prices are per 100 of face value."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from .bond import HUNDRED, MIN_YIELD_PCT, Bond, accrued_interest, cash_flows, precise
from .daycount import day_count
from .schedule import surrounding_coupons


@precise
def dirty_price(bond: Bond, settlement: date, ytm_pct: Decimal) -> Decimal:
    """Full (dirty) price per 100 face for a yield quoted in percent, compounded `frequency`x/year.

    PV = sum_k CF_k * g^-(w + k),  g = 1 + y/f,  w = (days settlement->next coupon) / (days in period).
    Only ONE fractional power is evaluated (g^-w); the rest is a running product by 1/g,
    which is both faster and exact to the context precision.
    """
    if Decimal(ytm_pct) <= MIN_YIELD_PCT:
        raise ValueError(f"yield must be above {MIN_YIELD_PCT}%")
    prev, nxt = surrounding_coupons(bond.schedule, settlement)
    g = 1 + Decimal(ytm_pct) / HUNDRED / Decimal(bond.frequency)
    w = Decimal(day_count(settlement, nxt, bond.day_count)) / Decimal(day_count(prev, nxt, bond.day_count))
    v = 1 / g
    df = g ** (-w)
    pv = Decimal(0)
    for cf in cash_flows(bond, settlement):
        pv += cf.total * df
        df *= v
    return pv / bond.face_value * HUNDRED


@precise
def clean_price(bond: Bond, settlement: date, ytm_pct: Decimal) -> Decimal:
    """Quoted (clean) price per 100 face = dirty price - accrued interest."""
    acc = accrued_interest(bond, settlement) / bond.face_value * HUNDRED
    return dirty_price(bond, settlement, ytm_pct) - acc
