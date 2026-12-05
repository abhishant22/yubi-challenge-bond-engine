# Problem 1 – High-Precision Bond Pricing Engine

**Candidate Name:** Abhishant Kumar
**Institution & Roll Identifier:** [Vellore Institute Of Technology | 23BCE2245]
**GitHub Repository Link:** https://github.com/abhishant22/yubi-challenge-bond-engine
**Target Commit Hash:** 
b3f58ef63d36f189cc16797b0aafcd3fe22f9476

## 1. Problem Definition
Build a deterministic engine that turns a bond term sheet plus a market quote into a price or yield, using real conventions: day-counts, cash-flow schedules, accrued interest. It must be exact, fast and safe on bad input. I read "price elasticity" as elasticity of price to yield, −ModifiedDuration × y, reported with duration, convexity and DV01.

## 2. Solution Approach with usecase
1. A trader enters coupon, issue/maturity/settlement dates, frequency, day-count, face value.
2. They give a yield (get price) or a clean price (get yield).
3. The engine returns clean/dirty price, accrued interest, yield, risk numbers, remaining cash flows and a price-yield curve.

Trade-offs: `Decimal` over float (exact and reproducible, but slower); regular coupon periods only (no stubs, business-day rolls or optionality), because correctness is weighted highest.

## 3. User Interface Design
One web page (`make serve`, port 8000): term-sheet form on the left; result cards, risk cards, SVG price-yield chart and cash-flow table on the right. Bad input shows an inline error. The engine never imports the UI.

## 4. System Architecture & Technical Approach
Dirty price P = Σₖ CFₖ · g^−(w+k), with g = 1 + y/f and w = days(settlement→next coupon) / days(period) under the chosen convention. Clean = dirty − accrued.

- **Schedules** run backward from maturity with an end-of-month rule, so the last period is regular.
- **Analytics** use closed-form dP/dy and d²P/dy²; Macaulay = ModDur × g.
- **Solver:** price is strictly decreasing and convex in yield, so one root exists in a bracket. Newton steps stay inside it; bisection takes over otherwise, so it always converges.
- **Speed:** one fractional power per price, then a running product; cached schedule; bisect lookup.

## 5. Invariants, Concurrency & Edge Conditions
Tested (71 tests):
- Par bond on a coupon date prices at exactly 100; matches an independent annuity formula to 1e-30.
- Price strictly decreasing in yield; clean + accrued = dirty; 0 ≤ accrued ≤ coupon.
- Price→yield→price error at most 5.2e-25 yield-% over 2,000 bonds.
- Price per 100 independent of face amount; outputs always `Decimal`.
- **Concurrency:** 64 jobs on 8 threads match the main thread bit for bit.
- **Edge cases:** leap-day and month-end maturities, settlement on a coupon date, one day to maturity, 100-year bond, 360-flow monthly bond, yields −50% to 500%.
- **Adversarial input:** maturity before issue, settlement outside the bond's life, unknown day-count, bad frequency, negative coupon or face, unreachable prices, yields below −99.9%, malformed JSON. All are rejected with a reason.

## 6. Empirical Benchmarks & Performance Metrics
Environment: Python 3.13, 2 vCPU cloud sandbox, one process, 2,000 seeded random bonds (coupon 0–12%, 1–40 years, all frequencies and day-counts). Re-run `make run` for your machine.

| Operation | p50 | p95 | p99 |
|---|---|---|---|
| Clean price | 127 µs | 511 µs | 780 µs |
| Analytics | 110 µs | 533 µs | 932 µs |
| Yield solve | 1,224 µs | 6,883 µs | 12,866 µs |

End-to-end: about 410–450 bonds/s per process; 741/s with 4 workers on 2 cores. Optimisation: one 10-year bond price fell from 819 µs to 53 µs (15×).

## 7. Trade-Off Analysis & Scalability Limits
- Exactness costs speed: Decimal is far slower than float64.
- **At 10× volume the yield solver dominates** (about 1.2 ms against 0.13 ms per price); 20,000 bonds take roughly 50 s on one process. *Proposed, not implemented:* seed Newton with a float64 estimate and polish with 1–2 Decimal steps, shard batches across processes (1.8× measured on 2 cores), compile the hot loop.
- **Not modelled:** business-day calendars, irregular coupons, floating-rate, callable or amortising bonds.

## 8. AI Assistance Audit Log
Tool: Claude (Anthropic) for code and test drafting; I ran every test myself.
1. **Wrong expectation.** The AI said 30/360 US and 30E/360 both give 61 days for 29 Jan→31 Mar. By hand it is 62 (US) and 61 (30E). The code was right; I fixed the test.
2. **Absurd prices accepted.** The solver priced 10,000,000 using a yield near −200%. A test exposed it; I added a −99.9% floor.
3. **Floor in the wrong place.** The API priced a −150% yield at 111 billion, since the floor lived only in the solver. I moved it into pricing and analytics.
4. **Silent precision loss.** Precision was set once via `getcontext().prec`, but Decimal context is per-thread, so server worker threads used 28 digits. A probe showed differing results; every public function now runs in an explicit context, with a thread-parity test.
5. **Vacuous assertion.** One AI-written test ended in `or True`; I removed it.
