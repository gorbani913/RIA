"""Provider-independent HTTP consumer of published market research; no pipeline imports."""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


class MarketDataError(RuntimeError):
    """Safe application-facing error without credentials or upstream response bodies."""


class MarketDataContractError(MarketDataError):
    """Upstream response cannot be consumed without compromising research consistency."""


NUMERIC_FIELDS = {
    "close",
    "open",
    "high",
    "low",
    "volume",
    "latest_price",
    "daily_total_return",
    "total_return_index",
    "cash_amount_per_share",
    "split_ratio",
    "expense_ratio_decimal",
    "aum_usd",
    "annualized_risk_free_rate_decimal",
    "weight",
    "target_weight",
    "price_return",
    "total_return",
    "volatility",
    "beta",
    "r_squared",
    "sharpe_ratio",
    "trailing_1y",
    "max_drawdown",
    "trailing_3y_annualized",
    "trailing_5y_annualized",
}
TEXT_UNITS = {"text", "identifier", "classification", "date"}
# Dataset manifests contain column names with integer missing/row counts. Those
# names are metadata, not prices or metric values, and must retain their types.
METADATA_FIELDS = {"manifest", "definition", "coverage", "quality", "freshness", "methodology"}


def decimal_value(value: Any) -> Decimal:
    if not isinstance(value, str):
        raise MarketDataContractError("Expected a decimal string in market data")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise MarketDataContractError("Invalid market-data decimal") from exc
    if not parsed.is_finite():
        raise MarketDataContractError("Non-finite market-data decimal")
    return parsed


def validate_weights(value: Any) -> None:
    """Structured partial holdings/exposures; no invented total or long-only assumption."""
    if isinstance(value, list):
        for constituent in value:
            if not isinstance(constituent, dict) or "weight" not in constituent:
                raise MarketDataContractError("Structured holding requires a decimal weight")
            decimal_value(constituent["weight"])
    elif isinstance(value, dict):
        for weight in value.values():
            decimal_value(weight)
    else:
        raise MarketDataContractError("Structured weights require a list or mapping")


def validate_values(value: Any) -> None:
    if isinstance(value, list):
        for item in value:
            validate_values(item)
    elif isinstance(value, dict):
        if "status" in value and "unit" in value and "value" in value:
            status, metric = value["status"], value["value"]
            if status == "available":
                if metric is None:
                    raise MarketDataContractError("Available metric has no value")
                if value["unit"] == "weights":
                    validate_weights(metric)
                elif value["unit"] == "date":
                    if not isinstance(metric, str):
                        raise MarketDataContractError("Expected an ISO date fundamental")
                    try:
                        date.fromisoformat(metric)
                    except ValueError as exc:
                        raise MarketDataContractError("Invalid date fundamental") from exc
                elif value["unit"] in TEXT_UNITS:
                    if not isinstance(metric, str):
                        raise MarketDataContractError("Expected a textual fundamental")
                else:
                    decimal_value(metric)
            elif status == "unavailable":
                if metric is not None or not value.get("reason"):
                    raise MarketDataContractError("Unavailable metric lacks an explicit reason")
            else:
                raise MarketDataContractError("Unknown market metric status")
        for key, item in value.items():
            if key in METADATA_FIELDS:
                continue
            if key in NUMERIC_FIELDS and isinstance(item, dict):
                if item.get("status") == "available" or (
                    key == "latest_price" and "status" not in item and "value" in item
                ):
                    decimal_value(item.get("value"))
                elif item.get("status") == "unavailable" and (
                    item.get("value") is not None or not item.get("reason")
                ):
                    raise MarketDataContractError("Unavailable numeric field is malformed")
            if key in NUMERIC_FIELDS and item is not None and not isinstance(item, (dict, list)):
                decimal_value(item)
            validate_values(item)


class MarketDataClient:
    """One client session pins one immutable version for consistent multi-security reads."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = 10.0,
        retries: int = 1,
        dataset_version: str | None = None,
    ) -> None:
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Market data URL must use HTTP or HTTPS")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Market data URL cannot contain credentials, query or fragment")
        if not api_key or not 0 < timeout <= 60 or not 0 <= retries <= 2:
            raise ValueError("API key, bounded timeout and retry count are required")
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.timeout = timeout
        self.retries = retries
        self.dataset_version = None if dataset_version == "latest" else dataset_version
        self.classification: str | None = None

    def _request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        pin: bool = True,
        dataset_version: str | None = None,
    ) -> dict[str, Any]:
        query = {
            key: str(value).lower() if isinstance(value, bool) else str(value)
            for key, value in (params or {}).items()
            if value is not None
        }
        parameter_version = query.pop("dataset_version", None)
        if dataset_version and parameter_version and dataset_version != parameter_version:
            raise MarketDataContractError("Conflicting explicit market-data versions")
        version = dataset_version or parameter_version or self.dataset_version
        if version and self.dataset_version and version != self.dataset_version:
            raise MarketDataContractError("A client session cannot mix dataset versions")
        if pin and path != "/datasets/latest":
            query["dataset_version"] = version or "latest"
        url = self.base_url + "/api/v1" + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        request = urllib.request.Request(
            url, headers={"X-API-Key": self._api_key, "Accept": "application/json"}
        )
        for attempt in range(self.retries + 1):
            try:
                # Redirects are forbidden: a service credential must not follow another origin.
                opener = urllib.request.build_opener(_NoRedirect())
                with opener.open(request, timeout=self.timeout) as response:
                    content = response.read(32 * 1024 * 1024 + 1)
                if len(content) > 32 * 1024 * 1024:
                    raise MarketDataContractError("Market-data response exceeds configured size")
                try:
                    result = json.loads(content)
                except (ValueError, UnicodeError) as exc:
                    raise MarketDataContractError("Market-data response is not valid JSON") from exc
                if not isinstance(result, dict) or result.get("api_version") != "1.0":
                    raise MarketDataContractError("Unsupported market-data API contract")
                if "data" not in result:
                    raise MarketDataContractError("Market-data response is missing its payload")
                if pin:
                    self._validate_envelope(result, version)
                validate_values(result["data"])
                return result
            except urllib.error.HTTPError as exc:
                retryable = exc.code in {502, 503, 504}
                if retryable and attempt < self.retries:
                    time.sleep(0.1 * (attempt + 1))
                    continue
                raise MarketDataError(f"Market data service returned HTTP {exc.code}") from None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < self.retries:
                    time.sleep(0.1 * (attempt + 1))
                    continue
                raise MarketDataError("Market data service is unavailable") from exc
        raise MarketDataError("Market data service is unavailable")

    def _validate_envelope(self, result: dict[str, Any], expected_version: str | None) -> None:
        required = {
            "dataset_version",
            "classification",
            "as_of",
            "methodology_version",
            "benchmark_policy_version",
            "calendar_id",
            "published_at",
            "source",
        }
        if not required.issubset(result) or any(
            not isinstance(result[key], str) or not result[key] for key in required
        ):
            raise MarketDataContractError("Market-data provenance is incomplete")
        try:
            date.fromisoformat(result["as_of"])
            published = datetime.fromisoformat(result["published_at"].replace("Z", "+00:00"))
            if published.tzinfo is None:
                raise ValueError("publication timestamp needs timezone")
        except (TypeError, ValueError) as exc:
            raise MarketDataContractError("Market-data dates are invalid") from exc
        resolved = result["dataset_version"]
        classification = result["classification"]
        if not isinstance(resolved, str) or not isinstance(classification, str):
            raise MarketDataContractError("Invalid market-data version or classification")
        if expected_version and expected_version != "latest" and resolved != expected_version:
            raise MarketDataContractError("Market data returned a different dataset version")
        if self.dataset_version and resolved != self.dataset_version:
            raise MarketDataContractError("Market data changed an immutable session version")
        if self.classification and classification != self.classification:
            raise MarketDataContractError("Market-data classification changed within a session")
        self.dataset_version = resolved
        self.classification = classification

    @staticmethod
    def _security_path(security_id: str, suffix: str = "") -> str:
        return "/securities/" + urllib.parse.quote(security_id, safe="") + suffix

    def resolve_latest(self, *, refresh: bool = False) -> dict[str, Any]:
        if refresh:
            self.dataset_version = None
            self.classification = None
        if self.dataset_version:
            return self._request("/datasets/" + urllib.parse.quote(self.dataset_version, safe=""))
        return self._request("/datasets/latest")

    def datasets(self, **params: Any) -> dict[str, Any]:
        return self._request("/datasets", params, pin=False)

    def search(self, *, dataset_version: str | None = None, **params: Any) -> dict[str, Any]:
        return self._request("/securities", params, dataset_version=dataset_version)

    def profile(self, security_id: str, *, dataset_version: str | None = None) -> dict[str, Any]:
        return self._request(self._security_path(security_id), dataset_version=dataset_version)

    def performance(self, security_id: str) -> dict[str, Any]:
        return self._request(self._security_path(security_id, "/performance"))

    def risk(self, security_id: str) -> dict[str, Any]:
        return self._request(self._security_path(security_id, "/risk"))

    def benchmark(self, security_id: str) -> dict[str, Any]:
        return self._request(self._security_path(security_id, "/benchmark"))

    def fundamentals(self, security_id: str) -> dict[str, Any]:
        return self._request(self._security_path(security_id, "/fundamentals"))

    def screen(self, **params: Any) -> dict[str, Any]:
        return self._request("/screen", params)

    def history(self, security_id: str, **params: Any) -> dict[str, Any]:
        return self._request(self._security_path(security_id, "/analytics/history"), params)

    def prices(self, security_id: str, **params: Any) -> dict[str, Any]:
        return self._request(self._security_path(security_id, "/prices"), params)

    def returns(self, security_id: str, **params: Any) -> dict[str, Any]:
        return self._request(self._security_path(security_id, "/returns"), params)

    def validate_connection(self) -> dict[str, Any]:
        self.resolve_latest()
        response = self.search(limit=1)
        if not response["data"]:
            raise MarketDataContractError("Published research contains no securities")
        first = response["data"][0]
        profile = self.profile(first["security_id"])
        metrics = profile["data"].get("metrics", {})
        return {
            "status": "ready",
            "api_version": "1.0",
            "dataset_version": self.dataset_version,
            "classification": self.classification,
            "sample_security_id": first["security_id"],
            "metric_count": len(metrics),
            "available_metrics": sorted(
                name for name, metric in metrics.items() if metric.get("status") == "available"
            ),
        }


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=os.environ.get("RIA_MARKET_DATA_URL"))
    args = parser.parse_args()
    api_key = os.environ.get("RIA_MARKET_DATA_API_KEY")
    if not args.url or not api_key:
        parser.error("RIA_MARKET_DATA_URL and RIA_MARKET_DATA_API_KEY are required")
    try:
        print(json.dumps(MarketDataClient(args.url, api_key).validate_connection(), sort_keys=True))
    except (MarketDataError, ValueError) as exc:
        print(str(exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
