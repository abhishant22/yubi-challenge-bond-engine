"""End-to-end evaluation: price a CSV of bonds, self-verify invariants, report latency/throughput.

    python -m bondengine.evaluate                       # data/sample_bonds.csv
    python -m bondengine.evaluate --input my_bonds.csv  # any out-of-sample file
    python -m bondengine.evaluate --workers 4           # multi-process batch throughput

Input columns: coupon_rate, issue_date, maturity_date, settlement_date, frequency,
               day_count, face_value, ytm_pct   (dates ISO yyyy-mm-dd)
Nothing is looked up or hard-coded: every output is computed from the row's term sheet.
Rows that violate the engine's rules are rejected with a reason, never silently priced.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path

from .analytics import analytics
from .bond import HUNDRED, Bond, accrued_interest
from .daycount import DayCount
from .pricing import clean_price
from .solver import yield_from_clean_price

ROUND_TRIP_TOL = Decimal("1e-12")   # yield %, price -> yield -> price consistency
FIELDS = ["coupon_rate", "issue_date", "maturity_date", "settlement_date", "frequency", "day_count",
          "face_value", "ytm_pct"]
OUT_FIELDS = FIELDS + ["clean_price", "dirty_price", "accrued_interest", "modified_duration",
                       "macaulay_duration", "convexity", "dv01", "yield_elasticity", "round_trip_error"]


def price_row(row: dict) -> dict:
    """Price one input row. Returns the output row, or {'error': reason} if rejected."""
    try:
        bond = Bond(Decimal(row["coupon_rate"]), date.fromisoformat(row["issue_date"]),
                    date.fromisoformat(row["maturity_date"]), int(row["frequency"]),
                    DayCount(row["day_count"]), Decimal(row["face_value"]))
        settle, ytm = date.fromisoformat(row["settlement_date"]), Decimal(row["ytm_pct"])
        if not bond.issue_date <= settle < bond.maturity_date:
            raise ValueError("settlement must be on/after issue and before maturity")
        t = [time.perf_counter_ns()]
        cp = clean_price(bond, settle, ytm);                         t.append(time.perf_counter_ns())
        stats = analytics(bond, settle, ytm);                        t.append(time.perf_counter_ns())
        back = yield_from_clean_price(bond, settle, cp);             t.append(time.perf_counter_ns())
        acc = accrued_interest(bond, settle) / bond.face_value * HUNDRED
        return {**{k: row[k] for k in FIELDS}, "clean_price": f"{cp:.8f}",
                "dirty_price": f"{stats.dirty_price:.8f}", "accrued_interest": f"{acc:.8f}",
                "modified_duration": f"{stats.modified_duration:.8f}",
                "macaulay_duration": f"{stats.macaulay_duration:.8f}",
                "convexity": f"{stats.convexity:.8f}", "dv01": f"{stats.dv01:.8f}",
                "yield_elasticity": f"{stats.yield_elasticity:.8f}",
                "round_trip_error": f"{abs(back - ytm):.3E}",
                "_ns": (t[1] - t[0], t[2] - t[1], t[3] - t[2]), "_rt": abs(back - ytm)}
    except (KeyError, ValueError, ArithmeticError, TypeError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def _pct(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def run(input_path: Path, out_dir: Path, workers: int) -> dict:
    with open(input_path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    t0 = time.perf_counter()
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(price_row, rows, chunksize=64))
    else:
        results = [price_row(r) for r in rows]
    wall = time.perf_counter() - t0

    ok = [r for r in results if "error" not in r]
    bad = [(i + 2, r["error"]) for i, r in enumerate(results) if "error" in r]
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "results.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=OUT_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(ok)
    with open(out_dir / "rejected.txt", "w") as fh:
        fh.writelines(f"line {ln}: {why}\n" for ln, why in bad)

    summary = {
        "input": str(input_path), "rows": len(rows), "priced": len(ok), "rejected": len(bad),
        "max_round_trip_error_yield_pct": f"{max((r['_rt'] for r in ok), default=Decimal(0)):.3E}",
        "invariant_round_trip_ok": all(r["_rt"] < ROUND_TRIP_TOL for r in ok),
        "workers": workers, "wall_seconds": round(wall, 3),
        "throughput_bonds_per_sec_end_to_end": round(len(ok) / wall, 1) if wall else None,
    }
    if ok:
        for i, name in enumerate(("clean_price", "analytics", "yield_solve")):
            us = [r["_ns"][i] / 1000 for r in ok]
            summary[f"latency_us_{name}"] = {"p50": round(statistics.median(us), 1),
                                              "p95": round(_pct(us, 0.95), 1), "p99": round(_pct(us, 0.99), 1)}
    (out_dir / "benchmark.json").write_text(json.dumps(summary, indent=2))
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    root = Path(__file__).resolve().parents[2]
    ap.add_argument("--input", type=Path, default=root / "data" / "sample_bonds.csv")
    ap.add_argument("--out", type=Path, default=root / "results")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args(argv)
    if not args.input.exists():
        from .samplegen import generate
        generate(args.input)
        print(f"generated sample data -> {args.input}")
    s = run(args.input, args.out, args.workers)
    print(json.dumps(s, indent=2))
    print(f"\nWrote {args.out/'results.csv'} ({s['priced']} rows), rejected: {s['rejected']}")
    return 0 if s["invariant_round_trip_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
