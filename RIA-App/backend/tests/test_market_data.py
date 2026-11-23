"""Independent application consumer tests over real loopback HTTP."""

import json
import threading
from contextlib import contextmanager
from copy import deepcopy
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from ria_app.market_data import (
    MarketDataClient,
    MarketDataContractError,
    MarketDataError,
    decimal_value,
)

VERSION = "a" * 64


def envelope(data):
    return {
        "api_version": "1.0",
        "dataset_version": VERSION,
        "classification": "SYNTHETIC_DEVELOPMENT_ONLY",
        "as_of": "2026-11-20",
        "methodology_version": "security_research_v1",
        "benchmark_policy_version": "synthetic_asset_class_v1",
        "calendar_id": "synthetic_weekdays_v1",
        "published_at": "2026-11-23T00:00:00Z",
        "source": "SYNTHETIC",
        "data": data,
    }


@contextmanager
def http_service():
    state = {"requests": [], "responses": [], "override": None}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            state["requests"].append((parsed.path, parse_qs(parsed.query)))
            if self.headers.get("X-API-Key") != "test-key":
                self.send_response(401)
                self.end_headers()
                return
            if state["responses"]:
                status = state["responses"].pop(0)
                if status != 200:
                    self.send_response(status)
                    self.end_headers()
                    return
            if state["override"] is not None:
                payload = deepcopy(state["override"])
            elif parsed.path == "/api/v1/securities":
                payload = envelope([{"security_id": "SEC1", "latest_price": "10.1234567890"}])
            elif parsed.path == "/api/v1/datasets/latest":
                payload = envelope({"id": VERSION, "status": "published"})
            else:
                payload = envelope(
                    {
                        "security": {"security_id": "SEC1"},
                        "metrics": {
                            "sharpe_ratio": {
                                "status": "available",
                                "value": "1.5",
                                "reason": None,
                                "unit": "ratio",
                            },
                            "beta": {
                                "status": "unavailable",
                                "value": None,
                                "reason": "benchmark_unavailable",
                                "unit": "ratio",
                            },
                        },
                    }
                )
            encoded = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_real_http_readiness_and_immutable_session_pin():
    with http_service() as (url, state):
        client = MarketDataClient(url, "test-key")
        ready = client.validate_connection()
        assert ready["status"] == "ready"
        assert ready["classification"] == "SYNTHETIC_DEVELOPMENT_ONLY"
        assert ready["dataset_version"] == VERSION
        assert ready["available_metrics"] == ["sharpe_ratio"]
        assert state["requests"][1][1]["dataset_version"] == [VERSION]
        assert state["requests"][2][1]["dataset_version"] == [VERSION]
        client.profile("SEC1")
        assert state["requests"][-1][1]["dataset_version"] == [VERSION]
        assert decimal_value("10.1234567890") == Decimal("10.1234567890")


def test_client_rejects_an_unexpected_dataset_change():
    with http_service() as (url, state):
        client = MarketDataClient(url, "test-key")
        client.resolve_latest()
        state["override"] = envelope({})
        state["override"]["dataset_version"] = "b" * 64
        with pytest.raises(MarketDataContractError, match="different dataset"):
            client.profile("SEC1")


@pytest.mark.parametrize("invalid", ["NaN", "Infinity", 1.25])
def test_client_rejects_nonfinite_and_binary_financial_values(invalid):
    with http_service() as (url, state):
        state["override"] = envelope(
            {
                "metrics": {
                    "sharpe_ratio": {
                        "status": "available",
                        "value": invalid,
                        "reason": None,
                        "unit": "ratio",
                    }
                }
            }
        )
        with pytest.raises(MarketDataContractError):
            MarketDataClient(url, "test-key").profile("SEC1")


def test_missing_metric_reason_is_not_treated_as_zero():
    with http_service() as (url, state):
        state["override"] = envelope(
            {
                "metrics": {
                    "beta": {
                        "status": "unavailable",
                        "value": None,
                        "reason": None,
                        "unit": "ratio",
                    }
                }
            }
        )
        with pytest.raises(MarketDataContractError):
            MarketDataClient(url, "test-key").profile("SEC1")


def test_unknown_api_version_and_missing_provenance_are_rejected():
    with http_service() as (url, state):
        state["override"] = envelope({})
        state["override"]["api_version"] = "2.0"
        with pytest.raises(MarketDataContractError, match="Unsupported"):
            MarketDataClient(url, "test-key").profile("SEC1")
        state["override"] = envelope({})
        del state["override"]["methodology_version"]
        with pytest.raises(MarketDataContractError, match="provenance"):
            MarketDataClient(url, "test-key").profile("SEC1")


def test_retry_only_transient_http_errors_and_never_bad_credentials():
    with http_service() as (url, state):
        state["responses"] = [503, 200]
        assert MarketDataClient(url, "test-key").profile("SEC1")["dataset_version"] == VERSION
        assert len(state["requests"]) == 2
        state["requests"].clear()
        with pytest.raises(MarketDataError, match="401"):
            MarketDataClient(url, "wrong-key", retries=2).profile("SEC1")
        assert len(state["requests"]) == 1


def test_explicit_mixed_version_is_rejected_before_network_request():
    with http_service() as (url, state):
        client = MarketDataClient(url, "test-key", dataset_version=VERSION)
        with pytest.raises(MarketDataContractError, match="mix dataset"):
            client.profile("SEC1", dataset_version="b" * 64)
        assert state["requests"] == []


def test_generic_screen_parameters_cannot_silently_override_a_pinned_version():
    with http_service() as (url, state):
        client = MarketDataClient(url, "test-key", dataset_version=VERSION)
        with pytest.raises(MarketDataContractError, match="mix dataset"):
            client.screen(dataset_version="b" * 64)
        assert state["requests"] == []


def test_real_classification_can_replace_synthetic_without_provider_specific_client_code():
    with http_service() as (url, state):
        state["override"] = envelope({})
        state["override"]["classification"] = "REAL_MARKET_DATA"
        state["override"]["source"] = "licensed_provider"
        response = MarketDataClient(url, "test-key").profile("SEC1")
        assert response["classification"] == "REAL_MARKET_DATA"


def test_date_and_classification_contract_violations_are_explicit():
    with http_service() as (url, state):
        state["override"] = envelope({})
        state["override"]["published_at"] = "2026-11-23T00:00:00"
        with pytest.raises(MarketDataContractError, match="dates"):
            MarketDataClient(url, "test-key").profile("SEC1")
        state["override"] = envelope({})
        client = MarketDataClient(url, "test-key")
        client.profile("SEC1")
        state["override"]["classification"] = "REAL_MARKET_DATA"
        with pytest.raises(MarketDataContractError, match="classification"):
            client.profile("SEC1")


@pytest.mark.parametrize("weight", ["0.4", "-0.2", "1.2"])
def test_future_provider_structured_weights_preserve_decimal_values(weight):
    with http_service() as (url, state):
        state["override"] = envelope(
            {
                "fundamentals": {
                    "sector_exposure": {
                        "status": "available",
                        "value": [{"sector": "Example", "weight": weight}],
                        "reason": None,
                        "unit": "weights",
                    }
                }
            }
        )
        response = MarketDataClient(url, "test-key").profile("SEC1")
        assert response["data"]["fundamentals"]["sector_exposure"]["value"][0]["weight"] == weight


def test_structured_weights_and_profile_price_reject_binary_financial_values():
    with http_service() as (url, state):
        state["override"] = envelope(
            {
                "fundamentals": {
                    "sector_exposure": {
                        "status": "available",
                        "value": [{"sector": "Example", "weight": 0.4}],
                        "reason": None,
                        "unit": "weights",
                    }
                }
            }
        )
        with pytest.raises(MarketDataContractError):
            MarketDataClient(url, "test-key").profile("SEC1")
        state["override"] = envelope({"latest_price": {"value": 10.5, "currency": "USD"}})
        with pytest.raises(MarketDataContractError):
            MarketDataClient(url, "test-key").profile("SEC1")


def test_actual_dataset_manifest_counts_are_metadata_not_financial_values():
    with http_service() as (url, state):
        state["override"] = envelope(
            {
                "id": VERSION,
                "status": "published",
                "manifest": {
                    "source_manifest": {
                        "files": {
                            "daily_prices.csv": {
                                "rows": 261000,
                                "missing_values": {
                                    "open": 0,
                                    "high": 0,
                                    "low": 0,
                                    "close": 0,
                                    "volume": 0,
                                },
                            },
                            "daily_total_returns.csv": {
                                "missing_values": {
                                    "daily_total_return": 100,
                                    "total_return_index": 0,
                                },
                            },
                        },
                    },
                },
            }
        )
        client = MarketDataClient(url, "test-key")
        resolved = client.resolve_latest()
        assert (
            resolved["data"]["manifest"]["source_manifest"]["files"]["daily_prices.csv"][
                "missing_values"
            ]["close"]
            == 0
        )
        state["override"] = envelope(
            {
                "latest_price": {
                    "value": "50.123456",
                    "observation_date": "2026-11-20",
                    "currency": "USD",
                },
                "fundamentals": {
                    "fund_inception_date": {
                        "value": "2016-11-21",
                        "status": "available",
                        "reason": None,
                        "unit": "date",
                    },
                    "fund_issuer": {
                        "value": "Example issuer",
                        "status": "available",
                        "reason": None,
                        "unit": "text",
                    },
                    "expense_ratio_decimal": {
                        "value": "0.0007",
                        "status": "available",
                        "reason": None,
                        "unit": "fraction",
                    },
                },
                "metrics": {
                    "sharpe_ratio": {
                        "value": "1.25",
                        "status": "available",
                        "reason": None,
                        "unit": "ratio",
                    }
                },
            }
        )
        profile = client.profile("SEC1")
        assert profile["data"]["fundamentals"]["fund_inception_date"]["value"] == "2016-11-21"
        state["override"]["data"]["latest_price"]["value"] = 50.123456
        with pytest.raises(MarketDataContractError):
            client.profile("SEC1")


def test_invalid_static_fundamental_dates_and_text_are_rejected():
    with http_service() as (url, state):
        for unit, value in [("date", "2026-99-99"), ("date", 20261121), ("text", 1.25)]:
            state["override"] = envelope(
                {
                    "fundamentals": {
                        "attribute": {
                            "value": value,
                            "status": "available",
                            "reason": None,
                            "unit": unit,
                        }
                    }
                }
            )
            with pytest.raises(MarketDataContractError):
                MarketDataClient(url, "test-key").profile("SEC1")
