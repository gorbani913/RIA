"""HTTP contract and authentication tests; real PostgreSQL coverage runs separately."""

import os
import re
from copy import deepcopy
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, text, update

from ria_pipeline import storage as db
from ria_pipeline.main import app
from ria_pipeline.publication import FUNDAMENTAL_FIELDS
from ria_pipeline.research_api import (
    PERFORMANCE,
    RELATIVE,
    RISK,
    ResearchRepository,
    get_repository,
    wire,
)

VERSION = "a" * 64
DATASET = {
    "id": VERSION,
    "source_batch_id": "b" * 64,
    "as_of": date(2026, 11, 20),
    "methodology_version": "security_research_v1",
    "benchmark_policy_version": "synthetic_asset_class_v1",
    "classification": "SYNTHETIC_DEVELOPMENT_ONLY",
    "calendar_id": "synthetic_weekdays_v1",
    "source": "SYNTHETIC",
    "status": "published",
    "published_at": datetime(2026, 11, 23, tzinfo=UTC),
}
METRICS = {
    "sharpe_ratio": {
        "value": "1.25",
        "status": "available",
        "reason": None,
        "start_date": "2025-11-20",
        "end_date": "2026-11-20",
        "observations": 252,
        "unit": "ratio",
    },
    "beta": {
        "value": None,
        "status": "unavailable",
        "reason": "benchmark_unavailable",
        "start_date": None,
        "end_date": "2026-11-20",
        "observations": 0,
        "unit": "ratio",
    },
}


class FixtureRepository(ResearchRepository):
    """Protocol fixture, deliberately not a substitute for database query tests."""

    def __init__(self):
        self.last_search = None

    def dataset(self, version):
        if version not in ("latest", VERSION):
            raise HTTPException(404, detail={"code": "published_dataset_not_found"})
        return deepcopy(DATASET)

    def datasets(self, limit, offset):
        return [deepcopy(DATASET)][offset : offset + limit]

    def snapshot(self, version, security_id):
        if version != VERSION or security_id != "SEC1":
            raise HTTPException(404, detail={"code": "security_not_found"})
        return {
            "latest_price": Decimal("10.1234567890"),
            "price_as_of": date(2026, 11, 20),
            "currency": "USD",
            "payload": {
                "security": {"security_id": "SEC1"},
                "metrics": deepcopy(METRICS),
                "fundamentals": {
                    "gross_expense_ratio": {
                        "value": None,
                        "status": "unavailable",
                        "reason": "source_unavailable",
                    }
                },
                "benchmark": {"security_id": None, "status": "unavailable"},
                "quality": {"status": "validated"},
            },
        }

    def search(self, version, **kwargs):
        assert version == VERSION
        self.last_search = kwargs
        return [
            {"security_id": "SEC1", "latest_price": Decimal("10.1234567890")},
            {"security_id": "SEC2", "latest_price": Decimal("2")},
        ]

    def series(self, version, security_id, kind):
        self.snapshot(version, security_id)
        return [
            {"date": "2026-11-19", "total_return": "0.1"},
            {"date": "2026-11-20", "total_return": "-0.1"},
            {"date": "2026-11-23", "total_return": "0.5"},
        ]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("RIA_MARKET_DATA_API_KEY", "test-key")
    repository = FixtureRepository()
    app.dependency_overrides[get_repository] = lambda: repository
    try:
        with TestClient(app) as session:
            yield session, repository
    finally:
        app.dependency_overrides.clear()


def test_credentials_are_required_before_database_configuration(monkeypatch):
    monkeypatch.setenv("RIA_MARKET_DATA_API_KEY", "configured-key")
    monkeypatch.delenv("RIA_PIPELINE_READ_DATABASE_URL", raising=False)
    with TestClient(app) as session:
        assert session.get("/api/v1/securities").status_code == 401
        assert session.get("/api/v1/securities", headers={"X-API-Key": "wrong"}).status_code == 401


def test_published_profile_preserves_decimal_provenance_and_unavailable_reason(client):
    session, _ = client
    response = session.get("/api/v1/securities/SEC1", headers={"X-API-Key": "test-key"})
    assert response.status_code == 200
    value = response.json()
    assert value["dataset_version"] == VERSION
    assert value["api_version"] == "1.0"
    assert value["classification"] == "SYNTHETIC_DEVELOPMENT_ONLY"
    assert value["data"]["metrics"]["beta"]["value"] is None
    assert value["data"]["metrics"]["beta"]["reason"] == "benchmark_unavailable"
    price = session.get(
        "/api/v1/securities/SEC1/latest-price", headers={"X-API-Key": "test-key"}
    ).json()
    assert price["data"]["close"] == "10.1234567890"


def test_unknown_unpublished_dataset_and_security_are_not_visible(client):
    session, _ = client
    headers = {"X-API-Key": "test-key"}
    assert (
        session.get("/api/v1/securities/SEC1?dataset_version=draft", headers=headers).status_code
        == 404
    )
    assert session.get("/api/v1/securities/OTHER", headers=headers).status_code == 404


def test_pagination_returns_resolved_version_and_bounded_page(client):
    session, repository = client
    response = session.get("/api/v1/securities?limit=1&offset=0", headers={"X-API-Key": "test-key"})
    assert response.json()["next_offset"] == 1
    assert len(response.json()["data"]) == 1
    assert repository.last_search["limit"] == 2
    assert (
        session.get("/api/v1/securities?limit=101", headers={"X-API-Key": "test-key"}).status_code
        == 422
    )


@pytest.mark.parametrize(
    "query",
    ["min_sharpe=NaN", "max_expense_ratio=Infinity", "min_beta=3&max_beta=2", "min_r_squared=1.1"],
)
def test_invalid_financial_filter_bounds_are_rejected(client, query):
    session, _ = client
    assert (
        session.get("/api/v1/screen?" + query, headers={"X-API-Key": "test-key"}).status_code == 422
    )


def test_screen_passes_decimal_bounds_and_explicit_sort_to_repository(client):
    session, repository = client
    response = session.get(
        "/api/v1/screen?min_sharpe=1.5&max_expense_ratio=0.002&sort_by=sharpe_ratio",
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200
    assert repository.last_search["ranges"]["sharpe_ratio"] == (Decimal("1.5"), None)
    assert repository.last_search["ranges"]["expense_ratio_decimal"] == (None, Decimal("0.002"))
    assert repository.last_search["sort_by"] == "sharpe_ratio"


def test_history_filters_date_and_splits_pages(client):
    session, _ = client
    headers = {"X-API-Key": "test-key"}
    result = session.get(
        "/api/v1/securities/SEC1/analytics/history?start_date=2026-11-20", headers=headers
    ).json()
    assert result["data"] == [{"date": "2026-11-20", "total_return": "-0.1"}]
    assert (
        session.get(
            "/api/v1/securities/SEC1/analytics/history?start_date=2026-11-20&end_date=2026-01-01",
            headers=headers,
        ).status_code
        == 422
    )


def test_metric_groups_do_not_change_available_null_contract(client):
    session, _ = client
    headers = {"X-API-Key": "test-key"}
    risk = session.get("/api/v1/securities/SEC1/risk", headers=headers).json()
    relative = session.get("/api/v1/securities/SEC1/benchmark", headers=headers).json()
    assert set(risk["data"]["metrics"]) == {"sharpe_ratio"}
    assert relative["data"]["metrics"]["beta"]["status"] == "unavailable"


def test_serialization_rejects_nonfinite_database_values():
    with pytest.raises(HTTPException):
        wire(Decimal("NaN"))


def test_non_ascii_service_credentials_fail_with_401(client):
    session, _ = client
    response = session.get("/api/v1/securities", headers=[(b"X-API-Key", b"\xff")])
    assert response.status_code == 401


def test_history_never_exposes_observations_after_dataset_as_of(client):
    session, _ = client
    result = session.get(
        "/api/v1/securities/SEC1/analytics/history?end_date=2030-01-01",
        headers={"X-API-Key": "test-key"},
    ).json()
    assert [point["date"] for point in result["data"]] == ["2026-11-19", "2026-11-20"]


@pytest.fixture(scope="module")
def postgres_api_engine():
    """Tiny independent SQL fixture in a newly generated test-only namespace."""
    url = os.environ.get("RIA_PIPELINE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("RIA_PIPELINE_TEST_DATABASE_URL not configured")
    administrative = create_engine(url, hide_parameters=True)
    if administrative.url.database != "ria_pipeline_test":
        raise RuntimeError("API integration fixture requires ria_pipeline_test")
    schema = "api_test_" + uuid4().hex
    with administrative.begin() as connection:
        version = int(connection.execute(text("SHOW server_version_num")).scalar_one())
        assert 170000 <= version < 180000
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(
        url, hide_parameters=True, connect_args={"options": f"-csearch_path={schema}"}
    )
    try:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with patch.dict(os.environ, {"RIA_PIPELINE_DATABASE_URL": url}):
            with engine.begin() as connection:
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
        with engine.begin() as connection:
            connection.execute(
                insert(db.batches).values(
                    id="b" * 64,
                    classification="SYNTHETIC_DEVELOPMENT_ONLY",
                    source="SYNTHETIC",
                    status="validated_import_not_published",
                    manifest={},
                    row_counts={"securities.csv": 3},
                )
            )
            for sid in ["SEC1", "SEC2", "SEC3"]:
                connection.execute(
                    insert(db.securities).values(
                        batch_id="b" * 64,
                        security_id=sid,
                        symbol=sid,
                        name="Synthetic query fixture",
                        security_type="ETF",
                        asset_class="US Large Equity",
                        currency="USD",
                        inception_date=date(2026, 11, 19),
                        exchange="SIMULATED",
                        is_synthetic="True",
                    )
                )
                for day in [date(2026, 11, 19), date(2026, 11, 20), date(2026, 11, 23)]:
                    connection.execute(
                        insert(db.prices).values(
                            batch_id="b" * 64,
                            security_id=sid,
                            date=day,
                            open=Decimal("10"),
                            high=Decimal("10"),
                            low=Decimal("10"),
                            close=Decimal("10"),
                            volume=Decimal("100"),
                            currency="USD",
                            source="SYNTHETIC",
                        )
                    )
            connection.execute(
                insert(db.methodologies).values(
                    version="query_fixture_v1",
                    definition={"classification": "synthetic_test_fixture"},
                )
            )
            for version_id in [VERSION, "c" * 64]:
                connection.execute(
                    insert(db.research_datasets).values(
                        id=version_id,
                        source_batch_id="b" * 64,
                        as_of=date(2026, 11, 20),
                        methodology_version="query_fixture_v1",
                        benchmark_policy_version="test_policy_v1",
                        classification="SYNTHETIC_DEVELOPMENT_ONLY",
                        calendar_id="synthetic_weekdays_v1",
                        source="SYNTHETIC",
                        status="draft",
                        manifest={},
                        security_count=3,
                    )
                )
            names = sorted(PERFORMANCE | RISK | RELATIVE)
            assert len(names) == 33
            for sid, sharpe, expense in [
                ("SEC1", "2", "0.002"),
                ("SEC2", "10", "0.01"),
                ("SEC3", None, None),
            ]:
                metrics = {}
                for name in names:
                    metric_value = sharpe if name == "sharpe_ratio" else "0"
                    metrics[name] = {
                        "value": metric_value,
                        "status": "available" if metric_value is not None else "unavailable",
                        "reason": None if metric_value is not None else "zero_volatility",
                        "start_date": "2026-11-19",
                        "end_date": "2026-11-20",
                        "observations": 1,
                        "unit": "ratio",
                    }
                connection.execute(
                    insert(db.research_snapshots).values(
                        dataset_version=VERSION,
                        security_id=sid,
                        symbol=sid,
                        name="Synthetic SQL filter fixture",
                        security_type="ETF",
                        asset_class="US Large Equity",
                        currency="USD",
                        latest_price=Decimal("10"),
                        price_as_of=date(2026, 11, 20),
                        expense_ratio_decimal=Decimal(expense) if expense else None,
                        aum_usd=Decimal("100"),
                        payload={
                            "security": {"security_id": sid},
                            "metrics": metrics,
                            "fundamentals": {},
                        },
                    )
                )
                connection.execute(
                    insert(db.research_metrics),
                    [
                        {
                            "dataset_version": VERSION,
                            "security_id": sid,
                            "name": name,
                            "value": Decimal(record["value"])
                            if record["value"] is not None
                            else None,
                            "status": record["status"],
                            "reason": record["reason"],
                            "start_date": date(2026, 11, 19),
                            "end_date": date(2026, 11, 20),
                            "observations": 1,
                            "unit": "ratio",
                        }
                        for name, record in metrics.items()
                    ],
                )
                for kind in ["daily", "weekly", "monthly", "calendar_year", "rolling"]:
                    connection.execute(
                        insert(db.research_series).values(
                            dataset_version=VERSION,
                            security_id=sid,
                            kind=kind,
                            points=[],
                        )
                    )
                connection.execute(
                    insert(db.benchmark_assignments).values(
                        dataset_version=VERSION,
                        security_id=sid,
                        benchmark_security_id=None,
                        policy_version="test_policy_v1",
                        effective_from=date(2026, 11, 19),
                        rationale="Explicit no benchmark in SQL filter fixture",
                        status="unavailable",
                    )
                )
                connection.execute(
                    insert(db.fundamental_attributes),
                    [
                        {
                            "dataset_version": VERSION,
                            "security_id": sid,
                            "field": field,
                            "status": "unavailable",
                            "reason": "fixture_not_supplied",
                            "source": "SYNTHETIC",
                            "classification": "SYNTHETIC_DEVELOPMENT_ONLY",
                            "unit": unit,
                        }
                        for field, unit in FUNDAMENTAL_FIELDS.items()
                    ],
                )
            connection.execute(
                update(db.research_datasets)
                .where(db.research_datasets.c.id == VERSION)
                .values(status="published", published_at=datetime(2026, 11, 23, tzinfo=UTC))
            )
            connection.execute(
                insert(db.research_aliases).values(name="latest", dataset_version=VERSION)
            )
        yield engine
    finally:
        engine.dispose()
        if re.fullmatch(r"api_test_[0-9a-f]{32}", schema) is None:
            raise RuntimeError("Refusing cleanup outside generated API test namespace")
        with administrative.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        administrative.dispose()


@pytest.mark.integration
def test_postgres_numeric_screening_null_order_and_unpublished_visibility(
    postgres_api_engine, monkeypatch
):
    monkeypatch.setenv("RIA_MARKET_DATA_API_KEY", "test-key")
    app.dependency_overrides[get_repository] = lambda: ResearchRepository(postgres_api_engine)
    headers = {"X-API-Key": "test-key"}
    try:
        with TestClient(app) as session:
            sorted_rows = session.get(
                "/api/v1/screen?sort_by=sharpe_ratio", headers=headers
            ).json()["data"]
            assert [row["security_id"] for row in sorted_rows] == ["SEC1", "SEC2", "SEC3"]
            assert sorted_rows[0]["sharpe_ratio"] == "2"
            selected = session.get("/api/v1/screen?min_sharpe=3", headers=headers).json()["data"]
            assert [row["security_id"] for row in selected] == ["SEC2"]
            expenses = session.get(
                "/api/v1/screen?max_expense_ratio=0.005", headers=headers
            ).json()["data"]
            assert [row["security_id"] for row in expenses] == ["SEC1"]
            assert (
                session.get("/api/v1/screen?sort_by=arbitrary_sql", headers=headers).status_code
                == 422
            )
            assert (
                session.get(
                    "/api/v1/securities?dataset_version=" + "c" * 64, headers=headers
                ).status_code
                == 404
            )
            histories = session.get(
                "/api/v1/securities/SEC1/prices?end_date=2030-01-01", headers=headers
            ).json()
            assert [row["date"] for row in histories["data"]] == ["2026-11-19", "2026-11-20"]
            assert histories["dataset_version"] == VERSION
            assert all(isinstance(row["close"], str) for row in histories["data"])
    finally:
        app.dependency_overrides.clear()
