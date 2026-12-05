# Yubi Challenge – Problem 1: High-Precision Bond Pricing Engine

A deterministic bond pricing engine (exact `Decimal` arithmetic, five day-count conventions, price⇄yield,
duration / convexity / DV01 / elasticity) with a small web UI. Write-up: see [SUBMISSION.md](SUBMISSION.md).

## One-command run (builds and runs end-to-end on the sample data in ~5 seconds)

    make run            # or:  docker build -t bond-engine . && docker run --rm bond-engine

No `make` (e.g. Windows)? Equivalent:

    pip install -r requirements.txt
    set PYTHONPATH=src            (PowerShell: $env:PYTHONPATH="src"; Mac/Linux: export PYTHONPATH=src)
    python -m bondengine.evaluate

This prices `data/sample_bonds.csv` (2,000 generated bonds), verifies the price→yield→price invariant on
every row, writes `results/results.csv`, `results/benchmark.json` and `results/rejected.txt`, and prints
latency percentiles and throughput. Use `--input your.csv` for other data and `--workers N` for a
multi-process batch. Input columns: `coupon_rate, issue_date, maturity_date, settlement_date, frequency,
day_count, face_value, ytm_pct`.

## Other commands

| Command | What it does |
|---|---|
| `make test` | 71 automated tests (unit, edge-case, invariant, concurrency, API) |
| `make serve` | Web UI at http://localhost:8000 (term-sheet form, price/yield, cash-flow table, price-vs-yield chart) |
| `python -m bondengine.samplegen 2000 7` | Regenerate sample data (count, seed) |

## Architecture / execution flow

    CSV row / HTTP request
        └─ Bond (validated term sheet)                       src/bondengine/bond.py
             ├─ schedule.py   backward-from-maturity coupon dates, end-of-month aware
             ├─ daycount.py   30/360 US, 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA
             ├─ pricing.py    dirty / clean price from yield (street convention)
             ├─ analytics.py  analytic duration, convexity, DV01, yield elasticity
             └─ solver.py     price → yield (Newton inside a bisection bracket)
        precision.py: every public entry point runs in one fixed 40-digit Decimal context (thread-safe)
        evaluate.py: batch runner + self-verification + benchmark      api.py + static/index.html: web UI

## Layout

    README.md  SUBMISSION.md  Dockerfile  Makefile  requirements.txt (all versions pinned)
    src/bondengine/   engine, evaluation runner, API, UI
    tests/            unit, edge-case, invariant, concurrency, API, evaluation tests
    data/             sample_bonds.csv (generated, seed 7)
