"""Verify application access to the entire published research universe over HTTP."""

from __future__ import annotations

import json
import os
from collections import Counter
from typing import Any

from ria_app.market_data import MarketDataClient, MarketDataContractError

REQUIRED_METRICS = set(
    """
daily_price_return daily_total_return total_return_index mtd qtd ytd
trailing_1m trailing_3m trailing_6m trailing_1y trailing_3y_annualized
trailing_5y_annualized trailing_10y_annualized since_inception_return
since_inception_annualized volatility sharpe_ratio sortino_ratio downside_deviation
max_drawdown value_at_risk_95 expected_shortfall_95 beta r_squared correlation
jensens_alpha tracking_error information_ratio excess_return relative_wealth
relative_max_drawdown upside_capture downside_capture
""".split()
)


def verify(client: MarketDataClient) -> dict[str, Any]:
    reference = client.resolve_latest()
    expected = reference["data"]["security_count"]
    ids: list[str] = []
    offset = 0
    while True:
        page = client.search(limit=100, offset=offset)
        ids.extend(row["security_id"] for row in page["data"])
        following = page.get("next_offset")
        if following is None:
            break
        if not isinstance(following, int) or following <= offset:
            raise MarketDataContractError("Invalid research pagination")
        offset = following
    if len(ids) != expected or len(set(ids)) != expected:
        raise MarketDataContractError("Published security universe is incomplete")
    available: Counter[str] = Counter()
    records = 0
    for sid in ids:
        profile = client.profile(sid)["data"]
        metrics = profile["metrics"]
        if not REQUIRED_METRICS <= metrics.keys() or len(profile["fundamentals"]) < 22:
            raise MarketDataContractError("Published research fields are incomplete")
        for metric in metrics.values():
            if (
                metric.get("dataset_version") != client.dataset_version
                or metric.get("classification") != client.classification
            ):
                raise MarketDataContractError("Metric provenance differs from its dataset")
            available[metric["status"]] += 1
            records += 1
    return {
        "status": "ready",
        "api_version": "1.0",
        "dataset_version": client.dataset_version,
        "classification": client.classification,
        "as_of": reference["as_of"],
        "verified_security_count": len(ids),
        "verified_metric_records": records,
        "required_metric_fields": len(REQUIRED_METRICS),
        "availability": dict(available),
        "transport": "HTTP only; no pipeline database access",
    }


def main() -> None:
    url, key = os.environ.get("RIA_MARKET_DATA_URL"), os.environ.get("RIA_MARKET_DATA_API_KEY")
    if not url or not key:
        raise SystemExit("RIA_MARKET_DATA_URL and RIA_MARKET_DATA_API_KEY are required")
    print(json.dumps(verify(MarketDataClient(url, key)), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
