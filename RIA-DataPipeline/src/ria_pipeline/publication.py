"""Atomic immutable security research publication and monotonic latest selection."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import create_engine, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection, Engine

from ria_pipeline.analytics import METHODOLOGY_VERSION, calculate_research
from ria_pipeline.providers import DatabaseSnapshotProvider
from ria_pipeline.storage import (
    batches,
    benchmark_assignments,
    fundamental_attributes,
    methodologies,
    research_aliases,
    research_datasets,
    research_events,
    research_metrics,
    research_series,
    research_snapshots,
)

BENCHMARK_POLICY_VERSION = "synthetic_asset_class_v1"
CALENDAR_ID = "synthetic-weekdays-v1"
FUNDAMENTAL_STALE_DAYS = 90
DEFINITION: dict[str, Any] = {
    "version": METHODOLOGY_VERSION,
    "annualization_sessions": 252,
    "minimum_summary_observations": 252,
    "rolling_windows": [63, 126, 252],
    "risk_free": "effective annual to daily (1+rf)^(1/252)-1; no zero fill",
    "return_annualization": "ACT/365.25",
    "statistical_arithmetic": "finite IEEE754 statistics; financial inputs/period returns Decimal",
    "benchmark_policy": BENCHMARK_POLICY_VERSION,
    "benchmark_selection": "same asset_class Benchmark Proxy; self comparison labeled; no fallback",
    "fundamental_stale_days": FUNDAMENTAL_STALE_DAYS,
    "calendar_id": CALENDAR_ID,
    "availability": "missing/insufficient/undefined is unavailable, never zero",
}
FUNDAMENTAL_FIELDS = {
    "expense_ratio_decimal": "fraction",
    "gross_expense_ratio": "fraction",
    "net_expense_ratio": "fraction",
    "expense_waiver_expiration": "date",
    "aum_usd": "USD",
    "fund_inception_date": "date",
    "fund_issuer": "text",
    "fund_category": "text",
    "fund_investment_objective": "text",
    "fund_benchmark": "text",
    "distribution_yield": "fraction",
    "sec_yield": "fraction",
    "turnover_ratio": "fraction",
    "fund_holdings": "weights",
    "sector_exposure": "weights",
    "geographic_exposure": "weights",
    "asset_class_exposure": "weights",
    "credit_quality": "text",
    "duration_years": "years",
    "yield_to_maturity": "fraction",
    "average_maturity": "years",
    "synthetic_yield_percent": "percentage_points",
}


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def fundamental_record(
    value: Any,
    *,
    observed: date | None,
    source: str,
    classification: str,
    unit: str,
    reason: str | None = None,
) -> dict[str, Any]:
    return {
        "value": str(value) if value is not None else None,
        "status": "available" if value is not None else "unavailable",
        "reason": None if value is not None else reason or "provider_data_unavailable",
        "observation_date": observed.isoformat() if observed else None,
        "effective_from": observed.isoformat() if observed else None,
        "effective_to": None,
        "source": source,
        "classification": classification,
        "unit": unit,
    }


def promote_latest(connection: Connection, dataset_version: str) -> bool:
    candidate = (
        connection.execute(
            select(research_datasets).where(research_datasets.c.id == dataset_version)
        )
        .mappings()
        .one()
    )
    if candidate["status"] != "published":
        raise ValueError("Only published research can be selected as latest")
    current = connection.execute(
        select(research_datasets.c.as_of, research_datasets.c.published_at, research_datasets.c.id)
        .join(research_aliases, research_aliases.c.dataset_version == research_datasets.c.id)
        .where(research_aliases.c.name == "latest")
    ).one_or_none()
    if current is not None and (
        candidate["as_of"],
        candidate["published_at"],
        candidate["id"],
    ) < tuple(current):
        return False
    old = connection.execute(
        select(research_aliases.c.dataset_version).where(research_aliases.c.name == "latest")
    ).scalar_one_or_none()
    if old == dataset_version:
        return False
    connection.execute(
        pg_insert(research_aliases)
        .values(name="latest", dataset_version=dataset_version)
        .on_conflict_do_update(
            index_elements=["name"],
            set_={"dataset_version": dataset_version, "updated_at": datetime.now(UTC)},
        )
    )
    connection.execute(
        insert(research_events).values(
            id=uuid4(),
            dataset_version=dataset_version,
            action="promoted_latest",
            details={"previous_version": old},
        )
    )
    return True


def publish_research(
    engine: Engine, batch_id: str, *, as_of: date | None = None, promote: bool = True
) -> dict[str, Any]:
    if engine.dialect.name != "postgresql":
        raise ValueError("Research publication requires PostgreSQL")
    with engine.begin() as connection:
        connection.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        connection.execute(text("SELECT pg_advisory_xact_lock(741291035)"))
        connection.execute(text("SELECT pg_advisory_xact_lock(741291036)"))
        inputs = DatabaseSnapshotProvider(connection, batch_id).load(as_of)
        source, classification = inputs.batch["source"], inputs.batch["classification"]
        proxy_by_class: dict[str, str] = {}
        for security in inputs.securities:
            if security["security_type"] == "Benchmark Proxy":
                asset_class = security["asset_class"]
                if asset_class in proxy_by_class:
                    raise ValueError("Benchmark policy requires unambiguous asset-class proxies")
                proxy_by_class[asset_class] = security["security_id"]
        mapping = {
            row["security_id"]: proxy_by_class.get(row["asset_class"]) for row in inputs.securities
        }
        identity = {
            "source_batch_id": batch_id,
            "as_of": inputs.as_of.isoformat(),
            "methodology": DEFINITION,
            "benchmark_assignments": mapping,
            "snapshot_schema_version": "1.0",
            "source_manifest": inputs.batch["manifest"],
        }
        version = canonical_hash(identity)
        existing = connection.execute(
            select(research_datasets.c.status).where(research_datasets.c.id == version)
        ).scalar_one_or_none()
        if existing:
            if existing != "published":
                raise ValueError("An incomplete research version exists; investigate before retry")
            promoted = promote_latest(connection, version) if promote else False
            return {
                "dataset_version": version,
                "already_published": True,
                "promoted_latest": promoted,
                "security_count": len(inputs.securities),
                "as_of": inputs.as_of.isoformat(),
            }
        prior_method = connection.execute(
            select(methodologies.c.definition).where(methodologies.c.version == METHODOLOGY_VERSION)
        ).scalar_one_or_none()
        if prior_method is not None and prior_method != DEFINITION:
            raise ValueError("Methodology changed without a new version")
        if prior_method is None:
            connection.execute(
                insert(methodologies).values(version=METHODOLOGY_VERSION, definition=DEFINITION)
            )
        now = datetime.now(UTC)
        connection.execute(
            insert(research_datasets).values(
                id=version,
                source_batch_id=batch_id,
                as_of=inputs.as_of,
                methodology_version=METHODOLOGY_VERSION,
                benchmark_policy_version=BENCHMARK_POLICY_VERSION,
                classification=classification,
                calendar_id=CALENDAR_ID,
                source=source,
                status="draft",
                security_count=len(inputs.securities),
                manifest=identity,
            )
        )
        hashes: dict[str, str] = {}
        benchmark_missing = 0
        for security in inputs.securities:
            sid = security["security_id"]
            benchmark_id = mapping[sid]
            benchmark_missing += benchmark_id is None
            result = calculate_research(
                inputs.observations[sid],
                inputs.risk_free,
                inputs.observations[benchmark_id] if benchmark_id else None,
                as_of=inputs.as_of,
                inception_date=security["inception_date"],
                calendar=inputs.calendar,
            )
            for name, metric in result["metrics"].items():
                if metric["status"] == "available":
                    if metric["value"] is None or not Decimal(metric["value"]).is_finite():
                        raise ValueError(f"Invalid calculated metric: {sid}/{name}")
                elif not metric.get("reason") or metric.get("reason") in {
                    "invalid_numeric",
                    "calculation_error",
                    "numeric_overflow",
                }:
                    raise ValueError(f"Calculation defect: {sid}/{name}")
                metric.update(
                    {
                        "dataset_version": version,
                        "source_batch_id": batch_id,
                        "source": source,
                        "classification": classification,
                        "calculated_at": now.isoformat(),
                        "methodology_version": METHODOLOGY_VERSION,
                    }
                )
            latest = inputs.observations[sid][-1]
            raw_fundamentals = inputs.fundamentals.get(sid, [])
            latest_fundamentals = raw_fundamentals[-1] if raw_fundamentals else None
            observed = latest_fundamentals["as_of_date"] if latest_fundamentals else None
            fund = security["security_type"] in {"ETF", "Mutual Fund"}
            attributes = {
                field: fundamental_record(
                    None,
                    observed=None,
                    source=source,
                    classification=classification,
                    unit=unit,
                    reason=(
                        "not_applicable_to_non_fund"
                        if not fund
                        and field
                        in {
                            "expense_ratio_decimal",
                            "gross_expense_ratio",
                            "net_expense_ratio",
                            "expense_waiver_expiration",
                            "aum_usd",
                            "fund_inception_date",
                            "fund_issuer",
                            "fund_category",
                            "fund_investment_objective",
                            "fund_benchmark",
                            "sec_yield",
                            "turnover_ratio",
                            "fund_holdings",
                        }
                        else "provider_data_unavailable"
                    ),
                )
                for field, unit in FUNDAMENTAL_FIELDS.items()
            }
            if fund:
                attributes["fund_inception_date"] = fundamental_record(
                    security["inception_date"],
                    observed=security["inception_date"],
                    source=source,
                    classification=classification,
                    unit="date",
                )
            if latest_fundamentals:
                assert observed is not None
                for field, column in (
                    ("expense_ratio_decimal", "expense_ratio_decimal"),
                    ("aum_usd", "aum_usd"),
                    ("duration_years", "duration_years"),
                    ("synthetic_yield_percent", "yield_percent"),
                ):
                    attributes[field] = fundamental_record(
                        latest_fundamentals[column],
                        observed=observed,
                        source=source,
                        classification=classification,
                        unit=FUNDAMENTAL_FIELDS[field],
                    )
                    attributes[field]["stale"] = (
                        inputs.as_of - observed
                    ).days > FUNDAMENTAL_STALE_DAYS
                attributes["fund_holdings"]["reason"] = (
                    "synthetic_placeholder_constituents_not_real_exposures"
                )
            for attribute in attributes.values():
                attribute.update(
                    {
                        "dataset_version": version,
                        "source_batch_id": batch_id,
                        "calculated_at": now.isoformat(),
                        "methodology_version": METHODOLOGY_VERSION,
                    }
                )
            rationale = (
                "No same-asset-class proxy exists; benchmark metrics unavailable"
                if benchmark_id is None
                else (
                    "Same asset-class synthetic proxy for development; "
                    "not an approved advisory benchmark"
                )
            )
            benchmark = {
                "security_id": benchmark_id,
                "policy_version": BENCHMARK_POLICY_VERSION,
                "status": "unavailable"
                if benchmark_id is None
                else "self_comparison"
                if benchmark_id == sid
                else "development_comparison",
                "rationale": rationale,
                "effective_from": inputs.calendar[0].isoformat(),
                "effective_to": None,
                "dataset_version": version,
            }
            payload = {
                "security": {
                    key: value.isoformat() if isinstance(value, date) else value
                    for key, value in security.items()
                    if key != "batch_id"
                },
                "identifiers": [
                    {
                        key: value.isoformat() if isinstance(value, date) else value
                        for key, value in item.items()
                        if key != "batch_id"
                    }
                    for item in inputs.identifiers.get(sid, [])
                    if item["valid_to"] is None or item["valid_to"] >= inputs.as_of
                ],
                "latest_price": {
                    "value": str(latest.close),
                    "observation_date": latest.date.isoformat(),
                    "currency": security["currency"],
                    "kind": "unadjusted_close",
                    "source": source,
                },
                "fundamentals": attributes,
                "metrics": result["metrics"],
                "benchmark": benchmark,
                "series_available": list(result["series"]),
                "coverage": {
                    "history_start": inputs.observations[sid][0].date.isoformat(),
                    "history_end": latest.date.isoformat(),
                    "observations": len(inputs.observations[sid]),
                    "benchmark_available": benchmark_id is not None,
                    "available_metrics": sum(
                        m["status"] == "available" for m in result["metrics"].values()
                    ),
                    "total_metrics": len(result["metrics"]),
                },
                "freshness": {
                    "price_as_of": latest.date.isoformat(),
                    "fundamentals_as_of": observed.isoformat() if observed else None,
                    "fundamentals_stale": (inputs.as_of - observed).days > FUNDAMENTAL_STALE_DAYS
                    if observed
                    else None,
                    "stale_threshold_days": FUNDAMENTAL_STALE_DAYS,
                },
                "quality": {
                    "status": "validated",
                    "warnings": [
                        "SYNTHETIC DEVELOPMENT DATA",
                        "Synthetic weekday calendar includes exchange holidays",
                        "Generic expenses/yield/duration have synthetic source semantics",
                    ]
                    + (["Benchmark unavailable"] if benchmark_id is None else []),
                },
            }
            hashes[sid] = canonical_hash(payload)
            connection.execute(
                insert(research_snapshots).values(
                    dataset_version=version,
                    security_id=sid,
                    symbol=security["symbol"],
                    name=security["name"],
                    security_type=security["security_type"],
                    asset_class=security["asset_class"],
                    currency=security["currency"],
                    latest_price=latest.close,
                    price_as_of=latest.date,
                    fundamentals_as_of=observed,
                    expense_ratio_decimal=latest_fundamentals["expense_ratio_decimal"]
                    if latest_fundamentals
                    else None,
                    aum_usd=latest_fundamentals["aum_usd"] if latest_fundamentals else None,
                    payload=payload,
                )
            )
            connection.execute(
                insert(research_metrics),
                [
                    {
                        "dataset_version": version,
                        "security_id": sid,
                        "name": name,
                        "value": Decimal(metric["value"]) if metric["value"] is not None else None,
                        "status": metric["status"],
                        "reason": metric["reason"],
                        "start_date": date.fromisoformat(metric["start_date"])
                        if metric["start_date"]
                        else None,
                        "end_date": date.fromisoformat(metric["end_date"]),
                        "observations": metric["observations"],
                        "unit": metric["unit"],
                    }
                    for name, metric in result["metrics"].items()
                ],
            )
            connection.execute(
                insert(research_series),
                [
                    {"dataset_version": version, "security_id": sid, "kind": kind, "points": points}
                    for kind, points in result["series"].items()
                ],
            )
            connection.execute(
                insert(fundamental_attributes),
                [
                    {
                        "dataset_version": version,
                        "security_id": sid,
                        "field": field,
                        "observation_date": date.fromisoformat(attribute["observation_date"])
                        if attribute["observation_date"]
                        else None,
                        "effective_from": date.fromisoformat(attribute["effective_from"])
                        if attribute["effective_from"]
                        else None,
                        "effective_to": None,
                        "value": Decimal(attribute["value"])
                        if attribute["value"] is not None
                        and attribute["unit"] not in {"date", "text", "weights"}
                        else None,
                        "text_value": attribute["value"]
                        if attribute["unit"] in {"date", "text", "weights"}
                        else None,
                        "status": attribute["status"],
                        "reason": attribute["reason"],
                        "source": source,
                        "classification": classification,
                        "unit": attribute["unit"],
                    }
                    for field, attribute in attributes.items()
                ],
            )
            connection.execute(
                insert(benchmark_assignments).values(
                    dataset_version=version,
                    security_id=sid,
                    benchmark_security_id=benchmark_id,
                    policy_version=BENCHMARK_POLICY_VERSION,
                    effective_from=inputs.calendar[0],
                    effective_to=None,
                    rationale=rationale,
                    status=benchmark["status"],
                )
            )
        identity["snapshot_hashes"] = hashes
        connection.execute(
            update(research_datasets)
            .where(research_datasets.c.id == version)
            .values(status="published", published_at=datetime.now(UTC), manifest=identity)
        )
        connection.execute(
            insert(research_events).values(
                id=uuid4(),
                dataset_version=version,
                action="published",
                details={
                    "security_count": len(inputs.securities),
                    "benchmark_unavailable": benchmark_missing,
                },
            )
        )
        promoted = promote_latest(connection, version) if promote else False
        return {
            "dataset_version": version,
            "already_published": False,
            "promoted_latest": promoted,
            "security_count": len(inputs.securities),
            "benchmark_unavailable": benchmark_missing,
            "as_of": inputs.as_of.isoformat(),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-id")
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--no-promote", action="store_true")
    args = parser.parse_args()
    url = os.environ.get("RIA_PIPELINE_DATABASE_URL")
    if not url:
        parser.error("RIA_PIPELINE_DATABASE_URL is required")
    engine = create_engine(url, hide_parameters=True)
    try:
        batch_id = args.batch_id
        if batch_id is None:
            with engine.connect() as connection:
                batch_id = connection.execute(
                    select(batches.c.id)
                    .order_by(batches.c.created_at.desc(), batches.c.id)
                    .limit(1)
                ).scalar_one_or_none()
        if batch_id is None:
            parser.error("Import a validated source batch first")
        print(
            json.dumps(
                publish_research(engine, batch_id, as_of=args.as_of, promote=not args.no_promote),
                sort_keys=True,
            )
        )
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
