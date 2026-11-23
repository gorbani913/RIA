# Synthetic RIA market data — DEVELOPMENT ONLY

**Every observation is fabricated**, including prices, benchmarks, returns, distributions, holdings, fund attributes, and risk-free rates. No real historical market prices are represented. Never use for actual investment recommendations, regulatory reporting, or performance claims.

## Coverage
- 100 fictional instruments: 40 ETFs, 30 mutual funds, 20 equities, 10 benchmark proxies.
- Business-day observations 2016-11-21 through 2026-11-20 (~10 years); synthetic weekday calendar excludes exchange holidays.
- USD only. No splits, ticker changes, currency conversions, delistings, or missing observations in the clean baseline.
- Synthetic factor-correlated returns; artificial cash distributions; fund fundamentals monthly; fund holdings are placeholder constituents, not realistic look-through exposures.

## File dictionary
- `securities.csv`: security_id, symbol, name, security_type, asset_class, currency, inception_date, exchange, is_synthetic.
- `security_identifiers.csv`: effective-dated vendor identifier mapping (one identifier per instrument in this baseline).
- `daily_prices.csv`: unadjusted OHLCV and source; `close` reflects distribution price drops.
- `daily_total_returns.csv`: synthetic **total** return and indexed wealth level (100 at inception); the first daily return is blank.
- `corporate_actions.csv`: cash distributions on ex-date; split_ratio=1 means no split.
- `fundamentals_monthly.csv`: synthetic expense_ratio_decimal (0.002 = 0.2%), AUM, asset_class, yield_percent, duration_years. Yield/duration are artificial placeholders, not necessarily economically consistent with the price process.
- `fund_holdings_sample.csv`: 10 fictional constituents per fund, one snapshot date; holdings weights sum to 1 for each fund.
- `risk_free_daily.csv`: synthetic annualized decimal risk-free rate; do not use in production.
- `model_portfolios.csv`: example target-weight models.

## Reconciliation contract
For every security after the first day: `daily_total_return[t] = (close[t] + distribution[t]) / close[t-1] - 1` within rounding tolerance. `total_return_index[t] = total_return_index[t-1] * (1 + daily_total_return[t])`.

## Suggested build order
1. Import securities and security identifiers; enforce unique `security_id` and `(security_id,date)`.
2. Stage original CSVs unchanged; attach ingestion batch ID and checksum.
3. Load prices and actions; recompute total returns and compare to `daily_total_returns.csv`.
4. Build monthly return series, rolling volatility, drawdown, correlation, beta, R-squared and Sharpe; record benchmark and rate conventions.
5. Apply model weights and explicit rebalancing rules; report portfolio performance.
6. Test data-quality rules with deliberately corrupted *copies* of these files (missing days, duplicate keys, incorrect dividends, negative prices).

`starter_analytics.py` calculates return reconciliation and example metrics with pandas and numpy.
