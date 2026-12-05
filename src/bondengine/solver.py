"""Yield-to-maturity solver: safeguarded Newton-Raphson inside a maintained bracket.

Dirty price is strictly decreasing and convex in yield on (-100*f %, +inf), so a unique
root exists whenever the target lies between the limits. Bisection is the fallback
whenever a Newton step leaves the bracket, so convergence is guaranteed.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from .analytics import price_and_derivatives
from .bond import HUNDRED, MIN_YIELD_PCT, Bond, accrued_interest, precise

TOL = Decimal("1e-25")     # absolute price tolerance (per 100 face)
MAX_ITER = 200


class SolverError(ValueError):
    pass


@precise
def yield_from_dirty_price(bond: Bond, settlement: date, dirty: Decimal) -> Decimal:
    """YTM in percent such that dirty_price(bond, settlement, ytm) == dirty."""
    target = Decimal(dirty)
    if target <= 0:
        raise SolverError("price must be positive")
    floor = MIN_YIELD_PCT + Decimal("1e-6")   # strictly inside the valid domain

    lo, hi = Decimal(-50), Decimal(100)               # price(lo) > price(hi)
    if lo < floor:
        lo = floor
    if price_and_derivatives(bond, settlement, lo)[0] < target:
        lo = floor
        if price_and_derivatives(bond, settlement, lo)[0] < target:
            raise SolverError("price unreachable: above the maximum for any valid yield")
    while price_and_derivatives(bond, settlement, hi)[0] > target:
        hi *= 2
        if hi > Decimal(10) ** 7:
            raise SolverError("price unreachable: below the minimum for any valid yield")

    y = (lo + hi) / 2
    for _ in range(MAX_ITER):
        p, d1, _ = price_and_derivatives(bond, settlement, y)
        diff = p - target
        if abs(diff) < TOL:
            return y
        if diff > 0:
            lo = y       # price too high -> need larger yield
        else:
            hi = y
        step = y - diff / (d1 / HUNDRED)    # d1 is per unit yield; y is in percent
        y = step if lo < step < hi else (lo + hi) / 2
    raise SolverError("did not converge")        # not expected: bracket halves every fallback


@precise
def yield_from_clean_price(bond: Bond, settlement: date, clean: Decimal) -> Decimal:
    acc = accrued_interest(bond, settlement) / bond.face_value * HUNDRED
    return yield_from_dirty_price(bond, settlement, Decimal(clean) + acc)
