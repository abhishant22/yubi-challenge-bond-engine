from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from bondengine.api import app

client = TestClient(app)

BASE = {"coupon_rate": "6", "issue_date": "2020-01-15", "maturity_date": "2030-01-15",
        "settlement_date": "2022-07-15", "frequency": 2, "day_count": "30/360 US", "face_value": "100"}


def post(**extra):
    return client.post("/api/price", json={**BASE, **extra})


def test_health_and_index_page():
    assert client.get("/api/health").json() == {"status": "ok"}
    r = client.get("/")
    assert r.status_code == 200 and "Bond Pricing Engine" in r.text


def test_par_bond_via_api():
    r = post(ytm_pct="6")
    assert r.status_code == 200
    d = r.json()
    assert D(d["clean_price"]) == D("100.000000") and D(d["accrued_interest"]) == 0
    assert len(d["cash_flows"]) == 15 and len(d["price_curve"]) == 49


def test_price_to_yield_round_trip_via_api():
    d1 = post(ytm_pct="4.4").json()
    d2 = post(clean_price=d1["clean_price"]).json()
    assert abs(D(d2["ytm_pct"]) - D("4.4")) < D("0.0001")


def test_curve_is_decreasing():
    prices = [D(p["clean_price"]) for p in post(ytm_pct="5").json()["price_curve"]]
    assert all(a > b for a, b in zip(prices, prices[1:]))


def test_must_supply_exactly_one_quote():
    assert post().status_code == 422
    assert post(ytm_pct="5", clean_price="100").status_code == 422


@pytest.mark.parametrize("bad", [
    {"maturity_date": "2019-01-01", "ytm_pct": "5"},             # maturity before issue
    {"settlement_date": "2031-01-01", "ytm_pct": "5"},           # settlement after maturity
    {"settlement_date": "2019-01-01", "ytm_pct": "5"},           # settlement before issue
    {"frequency": 3, "ytm_pct": "5"},                            # unsupported frequency
    {"day_count": "NOPE/999", "ytm_pct": "5"},                   # unknown convention
    {"coupon_rate": "-1", "ytm_pct": "5"},                       # negative coupon
    {"face_value": "0", "ytm_pct": "5"},                         # zero face
    {"clean_price": "0"},                                        # impossible price
    {"clean_price": "99999999"},                                 # unreachable price
    {"ytm_pct": "-150"},                                         # absurd yield
    {"ytm_pct": "abc"},                                          # not a number
])
def test_bad_input_is_rejected_cleanly(bad):
    r = post(**bad)
    assert r.status_code == 422, (bad, r.text)


def test_malformed_json_does_not_crash():
    assert client.post("/api/price", content="{not json", headers={"Content-Type": "application/json"}).status_code == 422


def test_engine_rejects_yield_below_floor_directly():
    from datetime import date
    from bondengine.bond import Bond
    from bondengine.pricing import dirty_price
    b = Bond(D(5), date(2020, 1, 1), date(2030, 1, 1))
    with pytest.raises(ValueError):
        dirty_price(b, date(2021, 1, 1), D(-99.9))
