"""Normalized research input boundary, independent of upstream vendor APIs."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.engine import Connection

from ria_pipeline.analytics import Observation
from ria_pipeline.storage import (
    SOURCE_TABLES,
    actions,
    batches,
    calendar,
    fund_holdings,
    fundamentals,
    identifiers,
    prices,
    returns,
    risk_free,
    securities,
)


class ProviderError(ValueError):
    """Explicit capability/data failure; callers must not fabricate replacements."""


@dataclass(frozen=True)
class ResearchInputs:
    batch: dict[str, Any]
    as_of: date
    calendar: list[date]
    securities: list[dict[str, Any]]
    observations: dict[str, list[Observation]]
    risk_free: dict[date, Decimal]
    fundamentals: dict[str, list[dict[str, Any]]]
    holdings: dict[str, list[dict[str, Any]]]
    identifiers: dict[str, list[dict[str, Any]]]


class ResearchInputProvider(Protocol):
    """Real adapters normalize to this boundary; app contracts never import it."""

    def load(self, as_of: date | None = None) -> ResearchInputs: ...


class DatabaseSnapshotProvider:
    """Read one explicitly validated ingestion batch, with no forward-looking data."""

    def __init__(self, connection: Connection, batch_id: str) -> None:
        self.connection = connection
        self.batch_id = batch_id

    def load(self, as_of: date | None = None) -> ResearchInputs:
        connection, batch_id = self.connection, self.batch_id
        batch_row = (
            connection.execute(select(batches).where(batches.c.id == batch_id))
            .mappings()
            .one_or_none()
        )
        if batch_row is None or batch_row["status"] != "validated_import_not_published":
            raise ProviderError("A validated source batch is required")
        batch = dict(batch_row)
        for filename, table in SOURCE_TABLES.items():
            actual = connection.execute(
                select(func.count()).select_from(table).where(table.c.batch_id == batch_id)
            ).scalar_one()
            if actual != batch["row_counts"][filename]:
                raise ProviderError(f"Stored source row count differs: {filename}")
        sessions = list(
            connection.execute(
                select(calendar.c.date)
                .where(calendar.c.batch_id == batch_id)
                .order_by(calendar.c.date)
            ).scalars()
        )
        if not sessions:
            raise ProviderError("Source calendar is empty")
        cutoff = as_of or sessions[-1]
        if cutoff not in sessions:
            raise ProviderError("as_of must be an available source calendar observation")
        sessions = [day for day in sessions if day <= cutoff]
        masters = [
            dict(row)
            for row in connection.execute(
                select(securities)
                .where(securities.c.batch_id == batch_id)
                .order_by(securities.c.security_id)
            ).mappings()
        ]
        histories: dict[str, list[Observation]] = defaultdict(list)
        joined = prices.join(
            returns,
            (prices.c.batch_id == returns.c.batch_id)
            & (prices.c.security_id == returns.c.security_id)
            & (prices.c.date == returns.c.date),
        )
        query = (
            select(
                prices.c.security_id,
                prices.c.date,
                prices.c.close,
                returns.c.daily_total_return,
                returns.c.total_return_index,
            )
            .select_from(joined)
            .where(prices.c.batch_id == batch_id, prices.c.date <= cutoff)
            .order_by(prices.c.security_id, prices.c.date)
        )
        cash = {
            (row[0], row[1]): row[2]
            for row in connection.execute(
                select(
                    actions.c.security_id, actions.c.ex_date, actions.c.cash_amount_per_share
                ).where(actions.c.batch_id == batch_id, actions.c.ex_date <= cutoff)
            )
        }
        for row in connection.execute(query):
            histories[row.security_id].append(
                Observation(row.date, row.close, row.daily_total_return, row.total_return_index)
            )
        for security in masters:
            sid = security["security_id"]
            history = histories[sid]
            expected = [day for day in sessions if day >= security["inception_date"]]
            if [point.date for point in history] != expected:
                raise ProviderError(f"Stored return/price calendar mismatch: {sid}")
            for index, point in enumerate(history):
                if (
                    not point.close.is_finite()
                    or point.close <= 0
                    or not point.total_return_index.is_finite()
                ):
                    raise ProviderError(f"Invalid stored observation: {sid}")
                if index == 0:
                    if point.total_return is not None or point.total_return_index != Decimal(100):
                        raise ProviderError(f"Invalid initial return: {sid}")
                    continue
                previous = history[index - 1]
                supplied = point.total_return
                if supplied is None or not supplied.is_finite() or supplied <= -1:
                    raise ProviderError(f"Invalid stored total return: {sid}")
                reconstructed = (
                    point.close + cash.get((sid, point.date), Decimal(0))
                ) / previous.close - 1
                if abs(reconstructed - supplied) > Decimal("0.000001") or abs(
                    previous.total_return_index * (1 + supplied) - point.total_return_index
                ) > Decimal("0.000001"):
                    raise ProviderError(f"Stored financial reconciliation failed: {sid}")
        rates = dict(
            connection.execute(
                select(risk_free.c.date, risk_free.c.annualized_risk_free_rate_decimal).where(
                    risk_free.c.batch_id == batch_id, risk_free.c.date <= cutoff
                )
            )
            .tuples()
            .all()
        )
        if any(not value.is_finite() or value <= -1 for value in rates.values()):
            raise ProviderError("Invalid risk-free input")
        grouped: list[dict[str, list[dict[str, Any]]]] = []
        for table, date_column in (
            (fundamentals, fundamentals.c.as_of_date),
            (fund_holdings, fund_holdings.c.as_of_date),
            (identifiers, identifiers.c.valid_from),
        ):
            result: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for item in connection.execute(
                select(table)
                .where(table.c.batch_id == batch_id, date_column <= cutoff)
                .order_by(date_column)
            ).mappings():
                result[item["security_id"]].append(dict(item))
            grouped.append(dict(result))
        return ResearchInputs(
            batch,
            cutoff,
            sessions,
            masters,
            dict(histories),
            rates,
            grouped[0],
            grouped[1],
            grouped[2],
        )
