"""HTTP API + single-page UI on top of the pricing engine (the engine never imports this)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator

from .analytics import analytics
from .bond import Bond, accrued_interest, cash_flows
from .daycount import DayCount
from .pricing import clean_price, dirty_price
from .solver import SolverError, yield_from_clean_price

STATIC = Path(__file__).parent / "static"
HUNDRED = Decimal(100)

app = FastAPI(title="Bond Pricing Engine", version="1.0")


class PriceRequest(BaseModel):
    coupon_rate: Decimal = Field(ge=0, le=100, description="annual coupon, percent")
    issue_date: date
    maturity_date: date
    settlement_date: date
    frequency: int = Field(default=2)
    day_count: DayCount = DayCount.THIRTY_360_US
    face_value: Decimal = Field(default=Decimal(100), gt=0)
    ytm_pct: Decimal | None = Field(default=None, description="quote a yield ...")
    clean_price: Decimal | None = Field(default=None, description="... or a clean price")

    @model_validator(mode="after")
    def exactly_one_quote(self):
        if (self.ytm_pct is None) == (self.clean_price is None):
            raise ValueError("provide exactly one of ytm_pct or clean_price")
        return self


def _fmt(x: Decimal, places: int = 6) -> str:
    return f"{x:.{places}f}"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/price")
def price(req: PriceRequest):
    try:
        bond = Bond(req.coupon_rate, req.issue_date, req.maturity_date,
                    req.frequency, req.day_count, req.face_value)
        if not bond.issue_date <= req.settlement_date < bond.maturity_date:
            raise ValueError("settlement_date must be on/after issue date and before maturity")
        ytm = req.ytm_pct if req.ytm_pct is not None else yield_from_clean_price(
            bond, req.settlement_date, req.clean_price)
        stats = analytics(bond, req.settlement_date, ytm)
        acc_per_100 = accrued_interest(bond, req.settlement_date) / bond.face_value * HUNDRED
        flows = cash_flows(bond, req.settlement_date)

        centre = float(ytm)
        lo, hi = max(centre - 6.0, -5.0), centre + 6.0
        curve = []
        for i in range(49):
            y = Decimal(str(round(lo + (hi - lo) * i / 48, 6)))
            curve.append({"yield_pct": _fmt(y, 4),
                          "clean_price": _fmt(clean_price(bond, req.settlement_date, y), 6)})
    except (ValueError, SolverError) as exc:   # SolverError subclasses ValueError
        raise HTTPException(status_code=422, detail=str(exc))

    return {
        "ytm_pct": _fmt(ytm, 8),
        "clean_price": _fmt(stats.dirty_price - acc_per_100, 6),
        "dirty_price": _fmt(stats.dirty_price, 6),
        "accrued_interest": _fmt(acc_per_100, 6),
        "analytics": {
            "macaulay_duration": _fmt(stats.macaulay_duration, 6),
            "modified_duration": _fmt(stats.modified_duration, 6),
            "convexity": _fmt(stats.convexity, 6),
            "dv01": _fmt(stats.dv01, 6),
            "yield_elasticity": _fmt(stats.yield_elasticity, 6),
        },
        "cash_flows": [{"date": f.pay_date.isoformat(), "interest": _fmt(f.interest, 4),
                        "principal": _fmt(f.principal, 4), "total": _fmt(f.total, 4)} for f in flows],
        "price_curve": curve,
    }
