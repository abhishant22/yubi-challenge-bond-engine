"""Reproducible sample evaluation data (seeded). `python -m bondengine.samplegen [n] [seed]`"""
from __future__ import annotations

import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from .daycount import DayCount
from .evaluate import FIELDS


def generate(path: Path, n: int = 2000, seed: int = 7) -> None:
    rng = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for _ in range(n):
            issue = date(2010, 1, 1) + timedelta(days=rng.randrange(0, 5500))
            mat = issue + timedelta(days=rng.randrange(120, 365 * 40))
            settle = issue + timedelta(days=rng.randrange(0, (mat - issue).days))
            w.writerow({
                "coupon_rate": f"{rng.uniform(0, 12):.3f}", "issue_date": issue, "maturity_date": mat,
                "settlement_date": settle, "frequency": rng.choice([1, 2, 2, 2, 4, 12]),
                "day_count": rng.choice(list(DayCount)).value, "face_value": rng.choice([100, 1000, 100000]),
                "ytm_pct": f"{rng.uniform(-0.5, 18):.4f}",
            })


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 7
    root = Path(__file__).resolve().parents[2]
    generate(root / "data" / "sample_bonds.csv", n, seed)
    print(f"wrote {n} bonds (seed {seed})")
