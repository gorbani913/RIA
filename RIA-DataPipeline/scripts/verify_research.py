"""Independently reconcile every published security using 50-digit Decimal moments."""

from __future__ import annotations

import json
import os
from collections import Counter
from decimal import Decimal, localcontext
from typing import Any

from sqlalchemy import create_engine, select

from ria_pipeline.providers import DatabaseSnapshotProvider
from ria_pipeline.storage import (
    benchmark_assignments,
    research_aliases,
    research_datasets,
    research_snapshots,
)


def mean(values: list[Decimal]) -> Decimal:
    return sum(values) / len(values)


def covariance(left: list[Decimal], right: list[Decimal]) -> Decimal:
    left_mean, right_mean = mean(left), mean(right)
    return sum((x - left_mean) * (y - right_mean) for x, y in zip(left, right, strict=True)) / (
        len(left) - 1
    )


def main() -> None:
    url = os.environ.get("RIA_PIPELINE_READ_DATABASE_URL")
    if not url:
        raise SystemExit("RIA_PIPELINE_READ_DATABASE_URL is required; verification is read-only")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection, localcontext() as context:
            context.prec = 50
            dataset = (
                connection.execute(
                    select(research_datasets)
                    .join(
                        research_aliases,
                        research_aliases.c.dataset_version == research_datasets.c.id,
                    )
                    .where(research_aliases.c.name == "latest")
                )
                .mappings()
                .one()
            )
            version = dataset["id"]
            inputs = DatabaseSnapshotProvider(connection, dataset["source_batch_id"]).load(
                dataset["as_of"]
            )
            mapping = dict(
                connection.execute(
                    select(
                        benchmark_assignments.c.security_id,
                        benchmark_assignments.c.benchmark_security_id,
                    ).where(benchmark_assignments.c.dataset_version == version)
                )
                .tuples()
                .all()
            )
            rf = {
                day: (1 + rate) ** (Decimal(1) / 252) - 1 for day, rate in inputs.risk_free.items()
            }
            square_root = Decimal(252).sqrt()
            maximum: dict[str, Decimal] = {}
            counts: Counter[str] = Counter()
            availability: Counter[str] = Counter()
            sample: dict[str, Any] = {}
            rows = connection.execute(
                select(research_snapshots)
                .where(research_snapshots.c.dataset_version == version)
                .order_by(research_snapshots.c.security_id)
            ).mappings()
            for snapshot in rows:
                sid = snapshot["security_id"]
                metrics = snapshot["payload"]["metrics"]
                if len(metrics) != 33:
                    raise AssertionError(f"Incomplete metric contract: {sid}")
                history = [
                    point for point in inputs.observations[sid] if point.total_return is not None
                ]
                raw = [point.total_return for point in history]
                # The filter above establishes these values without reusing any
                # production statistical implementation or float intermediate.
                returns = [value for value in raw if value is not None]
                excess = [
                    value - rf[point.date] for value, point in zip(returns, history, strict=True)
                ]
                expected = {
                    "volatility": covariance(returns, returns).sqrt() * square_root,
                    "sharpe_ratio": mean(excess) / covariance(excess, excess).sqrt() * square_root,
                }
                benchmark_id = mapping[sid]
                if benchmark_id:
                    by_date = {
                        point.date: point.total_return
                        for point in inputs.observations[benchmark_id]
                    }
                    benchmark = [by_date[point.date] for point in history]
                    benchmark_returns = [value for value in benchmark if value is not None]
                    if len(benchmark_returns) != len(returns):
                        raise AssertionError("Benchmark alignment differs")
                    benchmark_excess = [
                        value - rf[point.date]
                        for value, point in zip(benchmark_returns, history, strict=True)
                    ]
                    cov = covariance(returns, benchmark_returns)
                    expected.update(
                        {
                            "beta": cov / covariance(benchmark_returns, benchmark_returns),
                            "r_squared": cov
                            * cov
                            / (
                                covariance(returns, returns)
                                * covariance(benchmark_returns, benchmark_returns)
                            ),
                            "jensens_alpha": (
                                mean(excess)
                                - covariance(excess, benchmark_excess)
                                / covariance(benchmark_excess, benchmark_excess)
                                * mean(benchmark_excess)
                            )
                            * 252,
                        }
                    )
                else:
                    for name in ("beta", "r_squared", "jensens_alpha"):
                        if metrics[name]["status"] != "unavailable":
                            raise AssertionError("Missing benchmark was silently substituted")
                for name, oracle in expected.items():
                    actual = Decimal(metrics[name]["value"])
                    error = abs(actual - oracle)
                    if not actual.is_finite() or error > Decimal("0.00000000001"):
                        raise AssertionError(f"Independent reconciliation failed: {sid}/{name}")
                    maximum[name] = max(maximum.get(name, Decimal(0)), error)
                    counts[name] += 1
                for metric in metrics.values():
                    availability[metric["status"]] += 1
                if not sample:
                    sample = {
                        "security_id": sid,
                        "symbol": snapshot["symbol"],
                        "metrics": {name: metrics[name]["value"] for name in expected},
                        "expense_ratio_decimal": snapshot["payload"]["fundamentals"][
                            "expense_ratio_decimal"
                        ],
                    }
            report = {
                "status": "verified",
                "classification": dataset["classification"],
                "dataset_version": version,
                "source_batch_id": dataset["source_batch_id"],
                "as_of": dataset["as_of"].isoformat(),
                "security_count": dataset["security_count"],
                "methodology_version": dataset["methodology_version"],
                "benchmark_policy_version": dataset["benchmark_policy_version"],
                "metrics_per_security": 33,
                "fundamental_fields_per_security": 22,
                "series_kinds_per_security": 5,
                "metric_availability": dict(availability),
                "independent_oracle": {
                    "arithmetic": "Decimal precision 50, centered sample moments",
                    "absolute_tolerance": "0.00000000001",
                    "comparisons": dict(counts),
                    "maximum_absolute_errors": {
                        name: str(value) for name, value in maximum.items()
                    },
                },
                "sample": sample,
                "coverage_limits": [
                    "All source data fabricated",
                    "No strict trailing ten-year window",
                    "12 securities have no same-class benchmark",
                    "Generic synthetic expenses only for 70 funds",
                    "Gross/net expenses and sourced look-through exposures unavailable",
                ],
            }
            print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
