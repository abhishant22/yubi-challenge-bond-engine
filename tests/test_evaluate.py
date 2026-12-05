import csv
import json

from bondengine.evaluate import FIELDS, run
from bondengine.samplegen import generate


def test_evaluate_end_to_end_on_fresh_out_of_sample_data(tmp_path):
    src = tmp_path / "bonds.csv"
    generate(src, n=150, seed=999)                      # a seed the code was never tuned on
    s = run(src, tmp_path / "out", workers=1)
    assert s["priced"] == 150 and s["rejected"] == 0 and s["invariant_round_trip_ok"]
    assert (tmp_path / "out" / "results.csv").exists()
    assert json.loads((tmp_path / "out" / "benchmark.json").read_text())["rows"] == 150


def test_invalid_rows_are_rejected_not_priced(tmp_path):
    good = dict(zip(FIELDS, ["5", "2020-01-01", "2030-01-01", "2023-01-01", "2", "30/360 US", "100", "5"]))
    bad_rows = [
        {**good, "maturity_date": "2019-01-01"},        # maturity before issue
        {**good, "settlement_date": "2031-01-01"},      # settlement after maturity
        {**good, "frequency": "5"},                     # unsupported frequency
        {**good, "day_count": "BOGUS"},                 # unknown convention
        {**good, "coupon_rate": "abc"},                 # not a number
        {**good, "ytm_pct": "-300"},                    # below yield floor
        {**good, "face_value": "-5"},                   # negative face
        {**good, "issue_date": "not-a-date"},           # unparseable date
    ]
    p = tmp_path / "in.csv"
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows([good] + bad_rows)
    s = run(p, tmp_path / "out", workers=1)
    assert s["priced"] == 1 and s["rejected"] == len(bad_rows)


def test_multiprocess_results_match_single_process(tmp_path):
    src = tmp_path / "bonds.csv"
    generate(src, n=60, seed=5)
    run(src, tmp_path / "a", workers=1)
    run(src, tmp_path / "b", workers=2)
    assert (tmp_path / "a" / "results.csv").read_text() == (tmp_path / "b" / "results.csv").read_text()
