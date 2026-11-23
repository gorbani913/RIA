from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
prices = pd.read_csv(ROOT / "daily_prices.csv", parse_dates=["date"])
returns = pd.read_csv(ROOT / "daily_total_returns.csv", parse_dates=["date"])
actions = pd.read_csv(ROOT / "corporate_actions.csv", parse_dates=["ex_date"])

# Independently reconstruct total returns from unadjusted close and distributions.
dividends = actions.groupby(["security_id", "ex_date"])["cash_amount_per_share"].sum()
prices = prices.sort_values(["security_id", "date"])
prices["previous_close"] = prices.groupby("security_id")["close"].shift(1)
prices["dividend"] = [dividends.get((sid, date), 0.0) for sid, date in zip(prices.security_id, prices.date)]
prices["computed_return"] = (prices.close + prices.dividend) / prices.previous_close - 1
comparison = prices.merge(returns, on=["security_id", "date"], validate="one_to_one")
error = (comparison.computed_return - comparison.daily_total_return).abs().max()
print(f"Max absolute daily return reconciliation error: {error:.10f}")
assert error < 1e-6

matrix = returns.pivot(index="date", columns="security_id", values="daily_total_return").sort_index()
benchmark = matrix["SEC00091"]  # synthetic benchmark proxy
rf = pd.read_csv(ROOT / "risk_free_daily.csv", parse_dates=["date"]).set_index("date")
rf_daily = (1 + rf.annualized_risk_free_rate_decimal).pow(1 / 252) - 1

for sid in ["SEC00001", "SEC00002", "SEC00003"]:
    x = matrix[sid].dropna()
    b = benchmark.reindex(x.index).dropna()
    x = x.reindex(b.index)
    volatility = x.std(ddof=1) * np.sqrt(252)
    beta = x.cov(b) / b.var(ddof=1)
    r_squared = x.corr(b) ** 2
    excess = x - rf_daily.reindex(x.index)
    sharpe = excess.mean() / excess.std(ddof=1) * np.sqrt(252)
    cumulative = (1 + x).cumprod()
    drawdown = (cumulative / cumulative.cummax() - 1).min()
    print(sid, {"annualized_volatility": round(volatility, 4), "beta": round(beta, 4),
                "r_squared": round(r_squared, 4), "sharpe": round(sharpe, 4),
                "max_drawdown": round(drawdown, 4)})
