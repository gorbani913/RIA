"""Read-only published market research API for authenticated application services."""

from __future__ import annotations

import os
import secrets
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import and_, create_engine, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from ria_pipeline import storage as db

API_VERSION = "1.0"
FiniteDecimal = Annotated[Decimal | None, Query(allow_inf_nan=False)]
NonNegativeDecimal = Annotated[Decimal | None, Query(ge=0, allow_inf_nan=False)]
UnitIntervalDecimal = Annotated[Decimal | None, Query(ge=0, le=1, allow_inf_nan=False)]
DrawdownDecimal = Annotated[Decimal | None, Query(ge=-1, le=0, allow_inf_nan=False)]
PERFORMANCE = {
    "daily_price_return",
    "daily_total_return",
    "total_return_index",
    "mtd",
    "qtd",
    "ytd",
    "trailing_1m",
    "trailing_3m",
    "trailing_6m",
    "trailing_1y",
    "trailing_3y_annualized",
    "trailing_5y_annualized",
    "trailing_10y_annualized",
    "since_inception_return",
    "since_inception_annualized",
}
RISK = {
    "volatility",
    "sharpe_ratio",
    "sortino_ratio",
    "downside_deviation",
    "max_drawdown",
    "value_at_risk_95",
    "expected_shortfall_95",
}
RELATIVE = {
    "beta",
    "r_squared",
    "correlation",
    "jensens_alpha",
    "tracking_error",
    "information_ratio",
    "excess_return",
    "relative_wealth",
    "relative_max_drawdown",
    "upside_capture",
    "downside_capture",
}
SCREEN_METRICS = {
    "trailing_1y",
    "volatility",
    "sharpe_ratio",
    "beta",
    "r_squared",
    "max_drawdown",
    "trailing_3y_annualized",
    "trailing_5y_annualized",
}


def wire(value: Any) -> Any:
    """Keep financially meaningful values out of binary JSON numbers."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise HTTPException(503, detail={"code": "invalid_published_value"})
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): wire(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [wire(item) for item in value]
    return value


def require_service_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    expected = os.environ.get("RIA_MARKET_DATA_API_KEY", "")
    if not expected:
        raise HTTPException(503, detail={"code": "market_service_not_configured"})
    if not x_api_key or not secrets.compare_digest(
        x_api_key.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(401, detail={"code": "invalid_service_credentials"})


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    url = os.environ.get("RIA_PIPELINE_READ_DATABASE_URL")
    if not url or not url.startswith("postgresql"):
        raise HTTPException(503, detail={"code": "market_database_not_configured"})
    return create_engine(url, hide_parameters=True, pool_pre_ping=True)


class ResearchRepository:
    """All reads resolve a published version before accessing snapshot or source rows."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def rows(self, statement: Any) -> list[dict[str, Any]]:
        try:
            with self.engine.connect() as connection:
                return [dict(row) for row in connection.execute(statement).mappings()]
        except SQLAlchemyError as exc:
            raise HTTPException(503, detail={"code": "market_database_unavailable"}) from exc

    def dataset(self, version: str) -> dict[str, Any]:
        table = db.research_datasets
        statement = select(table).where(table.c.status == "published")
        if version == "latest":
            alias = db.research_aliases
            statement = statement.join(alias, alias.c.dataset_version == table.c.id).where(
                alias.c.name == "latest"
            )
        else:
            statement = statement.where(table.c.id == version)
        rows = self.rows(statement)
        if not rows:
            raise HTTPException(404, detail={"code": "published_dataset_not_found"})
        return rows[0]

    def datasets(self, limit: int, offset: int) -> list[dict[str, Any]]:
        table = db.research_datasets
        return self.rows(
            select(table)
            .where(table.c.status == "published")
            .order_by(table.c.as_of.desc(), table.c.published_at.desc(), table.c.id)
            .limit(limit)
            .offset(offset)
        )

    def snapshot(self, version: str, security_id: str) -> dict[str, Any]:
        table = db.research_snapshots
        rows = self.rows(
            select(table).where(
                table.c.dataset_version == version, table.c.security_id == security_id
            )
        )
        if not rows:
            raise HTTPException(404, detail={"code": "security_not_found"})
        return rows[0]

    def search(
        self,
        version: str,
        *,
        q: str | None,
        security_type: str | None,
        asset_class: str | None,
        limit: int,
        offset: int,
        sort_by: str = "security_id",
        descending: bool = False,
        ranges: dict[str, tuple[Decimal | None, Decimal | None]] | None = None,
        fund_category: str | None = None,
    ) -> list[dict[str, Any]]:
        table = db.research_snapshots
        metric = db.research_metrics
        columns: dict[str, Any] = {
            name: table.c[name]
            for name in (
                "security_id",
                "symbol",
                "name",
                "security_type",
                "asset_class",
                "currency",
                "latest_price",
                "price_as_of",
                "fundamentals_as_of",
                "expense_ratio_decimal",
                "aum_usd",
            )
        }
        for name in sorted(SCREEN_METRICS):
            columns[name] = (
                select(metric.c.value)
                .where(
                    metric.c.dataset_version == version,
                    metric.c.security_id == table.c.security_id,
                    metric.c.name == name,
                    metric.c.status == "available",
                )
                .correlate(table)
                .scalar_subquery()
            )
        if sort_by not in columns:
            raise HTTPException(422, detail={"code": "unsupported_sort_field"})
        statement = select(*(value.label(name) for name, value in columns.items())).where(
            table.c.dataset_version == version
        )
        if q:
            # Escape wildcard characters: a search term is literal, never SQL syntax.
            term = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            statement = statement.where(
                or_(
                    table.c.symbol.ilike(term, escape="\\"),
                    table.c.name.ilike(term, escape="\\"),
                    table.c.security_id.ilike(term, escape="\\"),
                )
            )
        if security_type:
            statement = statement.where(table.c.security_type == security_type)
        if asset_class:
            statement = statement.where(table.c.asset_class == asset_class)
        if fund_category:
            # No source fund-category coverage exists yet; unknown never satisfies a filter.
            statement = statement.where(
                table.c.payload["fundamentals"]["fund_category"]["value"].astext == fund_category
            )
        for name, (minimum, maximum) in (ranges or {}).items():
            if name not in columns:
                raise HTTPException(422, detail={"code": "unsupported_filter_field"})
            if minimum is not None:
                statement = statement.where(columns[name] >= minimum)
            if maximum is not None:
                statement = statement.where(columns[name] <= maximum)
        ordering = columns[sort_by].desc() if descending else columns[sort_by].asc()
        return self.rows(
            statement.order_by(ordering.nulls_last(), table.c.security_id)
            .limit(limit)
            .offset(offset)
        )

    def series(self, version: str, security_id: str, kind: str) -> list[dict[str, Any]]:
        self.snapshot(version, security_id)
        table = db.research_series
        rows = self.rows(
            select(table.c.points).where(
                table.c.dataset_version == version,
                table.c.security_id == security_id,
                table.c.kind == kind,
            )
        )
        if not rows:
            raise HTTPException(404, detail={"code": "analytics_series_not_found"})
        return list(rows[0]["points"])

    def history(
        self,
        dataset: dict[str, Any],
        security_id: str,
        table: Any,
        date_field: str,
        start: date | None,
        end: date | None,
        limit: int,
        offset: int,
    ) -> list[dict[str, Any]]:
        self.snapshot(str(dataset["id"]), security_id)
        statement = select(table).where(
            table.c.batch_id == dataset["source_batch_id"],
            table.c.security_id == security_id,
            table.c[date_field] <= dataset["as_of"],
        )
        if start is not None:
            statement = statement.where(table.c[date_field] >= start)
        if end is not None:
            statement = statement.where(table.c[date_field] <= end)
        return self.rows(statement.order_by(table.c[date_field]).limit(limit).offset(offset))


def get_repository(engine: Annotated[Engine, Depends(get_engine)]) -> ResearchRepository:
    return ResearchRepository(engine)


Repository = Annotated[ResearchRepository, Depends(get_repository)]
router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_service_key)])


def envelope(dataset: dict[str, Any], data: Any, **extra: Any) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        wire(
            {
                "api_version": API_VERSION,
                "dataset_version": dataset["id"],
                "classification": dataset["classification"],
                "as_of": dataset["as_of"],
                "methodology_version": dataset["methodology_version"],
                "benchmark_policy_version": dataset["benchmark_policy_version"],
                "calendar_id": dataset["calendar_id"],
                "published_at": dataset["published_at"],
                "source": dataset["source"],
                "data": data,
                **extra,
            }
        ),
    )


def page(
    dataset: dict[str, Any], rows: list[dict[str, Any]], limit: int, offset: int
) -> dict[str, Any]:
    return envelope(
        dataset, rows[:limit], next_offset=offset + limit if len(rows) > limit else None
    )


def date_bounds(start: date | None, end: date | None) -> None:
    if start and end and start > end:
        raise HTTPException(422, detail={"code": "invalid_date_bounds"})


@router.get("/datasets")
def datasets(
    repository: Repository,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10_000_000),
) -> dict[str, Any]:
    rows = repository.datasets(limit + 1, offset)
    return {
        "api_version": API_VERSION,
        "data": wire(rows[:limit]),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.get("/datasets/{version}")
def dataset_details(version: str, repository: Repository) -> dict[str, Any]:
    dataset = repository.dataset(version)
    return envelope(dataset, dataset)


@router.get("/freshness")
def freshness(repository: Repository, dataset_version: str = "latest") -> dict[str, Any]:
    dataset = repository.dataset(dataset_version)
    return envelope(
        dataset,
        {
            "observation_date": dataset["as_of"],
            "published_at": dataset["published_at"],
            "calendar_id": dataset["calendar_id"],
        },
    )


@router.get("/securities")
def securities(
    repository: Repository,
    dataset_version: str = "latest",
    q: str | None = Query(None, max_length=150),
    security_type: str | None = None,
    asset_class: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10_000_000),
) -> dict[str, Any]:
    dataset = repository.dataset(dataset_version)
    rows = repository.search(
        str(dataset["id"]),
        q=q,
        security_type=security_type,
        asset_class=asset_class,
        limit=limit + 1,
        offset=offset,
    )
    return page(dataset, rows, limit, offset)


@router.get("/screen")
def screen(
    repository: Repository,
    dataset_version: str = "latest",
    asset_class: str | None = None,
    security_type: str | None = None,
    fund_category: str | None = None,
    min_expense_ratio: NonNegativeDecimal = None,
    max_expense_ratio: NonNegativeDecimal = None,
    min_return_1y: FiniteDecimal = None,
    max_return_1y: FiniteDecimal = None,
    min_sharpe: FiniteDecimal = None,
    max_sharpe: FiniteDecimal = None,
    min_volatility: NonNegativeDecimal = None,
    max_volatility: NonNegativeDecimal = None,
    min_beta: FiniteDecimal = None,
    max_beta: FiniteDecimal = None,
    min_r_squared: UnitIntervalDecimal = None,
    max_r_squared: UnitIntervalDecimal = None,
    min_max_drawdown: DrawdownDecimal = None,
    max_max_drawdown: DrawdownDecimal = None,
    min_aum: NonNegativeDecimal = None,
    max_aum: NonNegativeDecimal = None,
    sort_by: str = "security_id",
    descending: bool = False,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10_000_000),
) -> dict[str, Any]:
    ranges = {
        "expense_ratio_decimal": (min_expense_ratio, max_expense_ratio),
        "trailing_1y": (min_return_1y, max_return_1y),
        "sharpe_ratio": (min_sharpe, max_sharpe),
        "volatility": (min_volatility, max_volatility),
        "beta": (min_beta, max_beta),
        "r_squared": (min_r_squared, max_r_squared),
        "max_drawdown": (min_max_drawdown, max_max_drawdown),
        "aum_usd": (min_aum, max_aum),
    }
    if any(low is not None and high is not None and low > high for low, high in ranges.values()):
        raise HTTPException(422, detail={"code": "invalid_numeric_bounds"})
    dataset = repository.dataset(dataset_version)
    rows = repository.search(
        str(dataset["id"]),
        q=None,
        security_type=security_type,
        asset_class=asset_class,
        limit=limit + 1,
        offset=offset,
        sort_by=sort_by,
        descending=descending,
        ranges=ranges,
        fund_category=fund_category,
    )
    return page(dataset, rows, limit, offset)


@router.get("/benchmarks")
def benchmarks(repository: Repository, dataset_version: str = "latest") -> dict[str, Any]:
    dataset = repository.dataset(dataset_version)
    rows = repository.search(
        str(dataset["id"]),
        q=None,
        security_type="Benchmark Proxy",
        asset_class=None,
        limit=100,
        offset=0,
    )
    return envelope(dataset, rows)


@router.get("/calendars/{calendar_id}/sessions")
def calendar_sessions(
    calendar_id: str,
    repository: Repository,
    dataset_version: str = "latest",
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(1000, ge=1, le=1000),
    offset: int = Query(0, ge=0, le=10_000_000),
) -> dict[str, Any]:
    date_bounds(start_date, end_date)
    dataset = repository.dataset(dataset_version)
    if calendar_id != dataset["calendar_id"]:
        raise HTTPException(404, detail={"code": "calendar_not_found"})
    table = db.calendar
    conditions = [table.c.batch_id == dataset["source_batch_id"], table.c.date <= dataset["as_of"]]
    if start_date:
        conditions.append(table.c.date >= start_date)
    if end_date:
        conditions.append(table.c.date <= end_date)
    rows = repository.rows(
        select(table)
        .where(and_(*conditions))
        .order_by(table.c.date)
        .limit(limit + 1)
        .offset(offset)
    )
    return page(dataset, rows, limit, offset)


@router.get("/securities/{security_id}")
def profile(
    security_id: str, repository: Repository, dataset_version: str = "latest"
) -> dict[str, Any]:
    dataset = repository.dataset(dataset_version)
    payload = dict(repository.snapshot(str(dataset["id"]), security_id)["payload"])
    payload.pop("series", None)
    return envelope(dataset, payload)


def metric_response(
    repository: ResearchRepository, version: str, security_id: str, names: set[str]
) -> dict[str, Any]:
    dataset = repository.dataset(version)
    payload = repository.snapshot(str(dataset["id"]), security_id)["payload"]
    return envelope(
        dataset,
        {
            "metrics": {key: value for key, value in payload["metrics"].items() if key in names},
            "benchmark": payload.get("benchmark"),
            "quality": payload.get("quality"),
        },
    )


@router.get("/securities/{security_id}/performance")
def performance(
    security_id: str, repository: Repository, dataset_version: str = "latest"
) -> dict[str, Any]:
    return metric_response(repository, dataset_version, security_id, PERFORMANCE)


@router.get("/securities/{security_id}/risk")
def risk(
    security_id: str, repository: Repository, dataset_version: str = "latest"
) -> dict[str, Any]:
    return metric_response(repository, dataset_version, security_id, RISK)


@router.get("/securities/{security_id}/benchmark")
def benchmark(
    security_id: str, repository: Repository, dataset_version: str = "latest"
) -> dict[str, Any]:
    return metric_response(repository, dataset_version, security_id, RELATIVE)


@router.get("/securities/{security_id}/fundamentals")
def fundamentals(
    security_id: str, repository: Repository, dataset_version: str = "latest"
) -> dict[str, Any]:
    dataset = repository.dataset(dataset_version)
    payload = repository.snapshot(str(dataset["id"]), security_id)["payload"]
    return envelope(dataset, payload["fundamentals"])


@router.get("/securities/{security_id}/analytics/history")
def analytics_history(
    security_id: str,
    repository: Repository,
    dataset_version: str = "latest",
    kind: Literal["daily", "weekly", "monthly", "calendar_year", "rolling"] = "daily",
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0, le=10_000_000),
) -> dict[str, Any]:
    date_bounds(start_date, end_date)
    dataset = repository.dataset(dataset_version)
    entries = repository.series(str(dataset["id"]), security_id, kind)
    effective_end = min(end_date or dataset["as_of"], dataset["as_of"])
    rows = [
        row
        for row in entries
        if (not start_date or str(row.get("date", row.get("end_date"))) >= start_date.isoformat())
        and str(row.get("date", row.get("end_date"))) <= effective_end.isoformat()
    ]
    return page(dataset, rows[offset : offset + limit + 1], limit, offset)


@router.get("/securities/{security_id}/latest-price")
def latest_price(
    security_id: str, repository: Repository, dataset_version: str = "latest"
) -> dict[str, Any]:
    dataset = repository.dataset(dataset_version)
    snapshot = repository.snapshot(str(dataset["id"]), security_id)
    return envelope(
        dataset,
        {
            "security_id": security_id,
            "close": snapshot["latest_price"],
            "date": snapshot["price_as_of"],
            "currency": snapshot["currency"],
        },
    )


@router.get("/securities/{security_id}/prices")
def prices(
    security_id: str,
    repository: Repository,
    dataset_version: str = "latest",
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0, le=10_000_000),
) -> dict[str, Any]:
    date_bounds(start_date, end_date)
    dataset = repository.dataset(dataset_version)
    rows = repository.history(
        dataset, security_id, db.prices, "date", start_date, end_date, limit + 1, offset
    )
    return page(dataset, rows, limit, offset)


@router.get("/securities/{security_id}/returns")
def returns(
    security_id: str,
    repository: Repository,
    dataset_version: str = "latest",
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0, le=10_000_000),
) -> dict[str, Any]:
    date_bounds(start_date, end_date)
    dataset = repository.dataset(dataset_version)
    rows = repository.history(
        dataset, security_id, db.returns, "date", start_date, end_date, limit + 1, offset
    )
    return page(dataset, rows, limit, offset)


@router.get("/securities/{security_id}/corporate-actions")
def corporate_actions(
    security_id: str,
    repository: Repository,
    dataset_version: str = "latest",
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(500, ge=1, le=1000),
    offset: int = Query(0, ge=0, le=10_000_000),
) -> dict[str, Any]:
    date_bounds(start_date, end_date)
    dataset = repository.dataset(dataset_version)
    rows = repository.history(
        dataset, security_id, db.actions, "ex_date", start_date, end_date, limit + 1, offset
    )
    return page(dataset, rows, limit, offset)
