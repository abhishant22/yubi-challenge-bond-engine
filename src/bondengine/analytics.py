"""Risk analytics: duration, convexity, DV01 and price elasticity (analytic, Decimal)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .bond import HUNDRED, MIN_YIELD_PCT, Bond, cash_flows, precise
from .daycount import day_count
from .pricing import dirty_price
from .schedule import surrounding_coupons

BP = Decimal("0.0001")


@dataclass(frozen=True)
class Analytics:
    dirty_price: Decimal
    macaulay_duration: Decimal    # years
    modified_duration: Decimal    # years: -(dP/dy)/P
    convexity: Decimal            # (d2P/dy2)/P
    dv01: Decimal                 # price change per 1 bp, per 100 face
    yield_elasticity: Decimal     # (dP/P)/(dy/y) = -ModDur * y


@precise
def price_and_derivatives(bond: Bond, settlement: date, ytm_pct: Decimal):
    """(P, dP/dy, d2P/dy2) per 100 face, with y as a decimal (0.05 = 5%)."""
    prev, nxt = surrounding_coupons(bond.schedule, settlement)
    f = Decimal(bond.frequency)
    y = Decimal(ytm_pct) / HUNDRED
    g = 1 + y / f
    if Decimal(ytm_pct) <= MIN_YIELD_PCT:
        raise ValueError(f"yield must be above {MIN_YIELD_PCT}%")
    w = Decimal(day_count(settlement, nxt, bond.day_count)) / Decimal(day_count(prev, nxt, bond.day_count))
    scale = HUNDRED / bond.face_value
    v = 1 / g
    df = g ** (-w)                 # single fractional power; rest by running product
    p = d1 = d2 = Decimal(0)
    for k, cf in enumerate(cash_flows(bond, settlement)):
        e = w + k
        base = cf.total * scale * df
        p += base
        d1 -= base * e / f * v
        d2 += base * e * (e + 1) / (f * f) * v * v
        df *= v
    return p, d1, d2


@precise
def analytics(bond: Bond, settlement: date, ytm_pct: Decimal) -> Analytics:
    p, d1, d2 = price_and_derivatives(bond, settlement, ytm_pct)
    y = Decimal(ytm_pct) / HUNDRED
    g = 1 + y / Decimal(bond.frequency)
    mod = -d1 / p
    return Analytics(
        dirty_price=p,
        macaulay_duration=mod * g,
        modified_duration=mod,
        convexity=d2 / p,
        dv01=-d1 * BP,
        yield_elasticity=d1 * y / p,
    )


def price_curve(bond: Bond, settlement: date, yields_pct: list[Decimal]) -> list[tuple[Decimal, Decimal]]:
    """[(yield %, dirty price)] - handy for the price/yield chart."""
    return [(Decimal(y), dirty_price(bond, settlement, Decimal(y))) for y in yields_pct]
