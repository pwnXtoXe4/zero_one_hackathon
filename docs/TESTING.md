# Testing

Two layers of verification: the unit/contract test suite (`pytest`) and a
walk-forward procurement **backtest** that measures whether the agent's decisions
would actually have saved money on real EUA price history.

## Unit / contract tests

```sh
pip install -e .      # makes `src` and `carbonedge` importable from any cwd
pytest                # 20 tests; config (testpaths, addopts) lives in pyproject.toml
```

The suite lives in `carbonedge/tests/` (`test_contracts.py`) and is what CI runs
(`.github/workflows/ci.yml`, alongside the frontend build and a gitleaks secret
scan). All 20 tests pass.

## Procurement backtest

The harness is `carbonedge/backtest.py`; run it via:

```sh
python scripts/run_savings_backtest.py [naive|oracle] [step] [n_paths]
```

- **`naive`** (default) — honest out-of-sample forecast (random-walk-with-drift,
  no look-ahead leakage). This is the **floor**: what the tool does with a
  no-skill forecast.
- **`oracle`** — near-perfect forecast (actual future + small noise). This is the
  **ceiling**: the most the optimizer could ever extract *given* a great forecast.
  It is NOT evidence of skill — it's an upper bound.
- `step` — months between evaluation windows. **Use `step=12`** (8 windows,
  ~5s). See the known limitation below.
- `n_paths` — Monte-Carlo paths for the CVaR optimizer (default 4000; production
  default is 10k, but the allocation is stable well below that).

It runs a walk-forward backtest over the real EUA monthly price history
(`eu_ets_monthly_prices.json`, 134 months, 2015-04 .. 2026-05), 48-month warmup,
8 windows, and writes a machine-readable result to
`data/prepared/savings_backtest_<mode>.json`.

### Baselines

Each window prices the agent's realized cost against five non-skill strategies:

| Baseline | What it does |
|----------|--------------|
| `buy_all_at_spot` | Buy the entire deficit now at spot (the "buy-all-now" reference) |
| `equal_thirds_dca` | Uniform dollar-cost-averaging across the horizon |
| `random_walk` | Random-walk forecast strategy |
| `mean_reversion` | Mean-reversion forecast strategy |
| `always_horizon_6` | Always defer to the 6-month horizon |

Significance is assessed with the **Diebold-Mariano** test on per-window savings.

## Results (walk-forward, 8 windows, 2015–2026)

### Floor vs ceiling (pooled % savings, agent vs each baseline)

| Baseline | NAIVE (floor) | ORACLE (ceiling) |
|----------|--------------:|-----------------:|
| Buy-all-now (spot) | **−2.4%** (DM significant, p≈9e-11) | **+1.5%** (p≈0.48, not significant) |
| Uniform DCA | ≈ flat (−0.8%, p≈0.72) | +3.8% (p≈0.10, not significant) |
| Random-walk | ≈ flat (−0.3%, p≈0.94) | +3.6% (p≈0.28, not significant) |
| Mean-reversion | ≈ flat (−1.4%, p≈0.66) | +2.5% (p≈0.16, not significant) |
| Always-6mo | ≈ flat (−0.9%, p≈0.79) | +3.6% (p≈0.18, not significant) |
| **Win rate vs spot** | **0 / 8** | **4 / 8** |

With a no-skill forecast the agent **slightly loses** to buying everything now
(−2.4%, and that loss is statistically significant). With a near-perfect forecast
it beats every baseline by a few percent — but at n=8 windows **none of the oracle
gains are statistically significant** (p ≈ 0.10–0.48).

### Per-company annual savings at the ORACLE ceiling

Savings = pooled % × (annual deficit × mean spot price). These are the *upper
bound*, not expected, savings.

| Company | vs buy-all-now | vs uniform DCA |
|---------|---------------:|---------------:|
| Salzgitter (steel) | +€0.82M | +€2.06M |
| Lengerich (cement) | +€0.11M | +€0.28M |
| Deuna (cement) | +€39k | +€99k |
| Uxheim (cement) | +€5.7k | +€14k |
| **Total (4 short firms)** | **≈ +€0.97M** | **≈ +€2.46M** |

(Nordzucker is LONG / surplus — no procurement, so it's excluded.)

### The honest verdict

**The tool's value comes from FORECAST SKILL, not the optimizer.** Given a great
forecast, the CVaR allocator converts it into real euros (the oracle column).
Given no skill, the optimizer slightly *loses* to just buying now (the naive
column) — timing alone is not enough.

The bar a forecast vendor must clear is an independently-verified naive
random-walk forecast with **MAPE = 15.5%** (all history). A forecast must beat
that to add value over the floor.

### Sybilion caveat (unverified)

The Sybilion vendor backtest metrics shipped with the forecast artifacts look
like placeholders — identical `MAE == RMSE` across windows, which is not how those
two metrics behave on real data. Treat the vendor's reported accuracy as
**unverified** until reproduced. The grant is also financially dead (€0 balance,
trial expired 2026-06-13), so live forecasts are unavailable until refunded.

## Known limitation: backtest step size

`step=3` and `step=6` runs hit pathological windows and **stall** (a known perf
issue in the harness, not yet fixed). Only `step=12` (8 windows, ~5s) runs
reliably today. Until the stall is fixed, use `step=12`.
