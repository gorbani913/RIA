"""Validated, idempotent synthetic import; no application reads or publication."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import Date, Numeric, create_engine, insert, select, text
from sqlalchemy.engine import Engine

from ria_pipeline.discovery import digest, discover
from ria_pipeline.storage import SOURCE_TABLES, batches, quarantine, source_files

IMPORT_CONTRACT_VERSION = "synthetic_csv_v1"


class DataQualityError(ValueError):
    """Rejected source content is recorded separately from accepted imports."""


def manifest_hash(report: dict[str, Any]) -> str:
    manifest = {name: info["sha256"] for name, info in report["files"].items()}
    identity = {
        "import_contract_version": IMPORT_CONTRACT_VERSION,
        "report_schema_version": report["report_schema_version"],
        "files": manifest,
    }
    serialized = json.dumps(identity, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def source_unchanged(source: Path, report: dict[str, Any]) -> bool:
    actual = {
        path.relative_to(source).as_posix(): digest(path)
        for path in source.rglob("*")
        if path.is_file()
    }
    return actual == {name: info["sha256"] for name, info in report["files"].items()}


def import_source(engine: Engine, source: Path, chunk_size: int = 5000) -> dict[str, Any]:
    """Validate before writes, then atomically import a versioned snapshot.

    The caller must apply Alembic; import never creates schema. A transaction
    advisory lock serializes versions. Rejected data produces a quarantine
    report without accepted financial rows. No data is silently repaired.
    """
    if engine.dialect.name != "postgresql":
        raise ValueError("Pipeline storage requires PostgreSQL")
    source = source.resolve()
    if not source.is_dir():
        raise ValueError(f"Missing source directory: {source}")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    report = discover(source)
    version = manifest_hash(report)
    if report["error_count"] or report["warning_count"]:
        with engine.begin() as connection:
            connection.execute(
                insert(quarantine).values(
                    id=uuid4(),
                    manifest_hash=version,
                    classification="SYNTHETIC_DEVELOPMENT_ONLY",
                    report=report,
                )
            )
        raise DataQualityError(
            f"Source quarantined: {report['error_count']} errors, "
            f"{report['warning_count']} warnings"
        )
    if not source_unchanged(source, report):
        raise DataQualityError(
            "Source changed during validation; retry with an immutable source copy"
        )
    row_counts = {name: info["rows"] for name, info in report["files"].items() if "rows" in info}
    with engine.begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(741291035)"))
        existing = connection.execute(
            select(batches.c.id).where(batches.c.id == version)
        ).scalar_one_or_none()
        if existing:
            return {"batch_id": version, "already_imported": True, "row_counts": row_counts}
        connection.execute(
            insert(batches).values(
                id=version,
                classification="SYNTHETIC_DEVELOPMENT_ONLY",
                source="SYNTHETIC",
                status="validated_import_not_published",
                manifest={
                    "import_contract_version": IMPORT_CONTRACT_VERSION,
                    "report_schema_version": report["report_schema_version"],
                    "files": report["files"],
                },
                row_counts=row_counts,
            )
        )
        connection.execute(
            insert(source_files),
            [
                {
                    "batch_id": version,
                    "path": name,
                    "sha256": info["sha256"],
                    "bytes": info["bytes"],
                    "rows": info.get("rows"),
                    "columns": info.get("columns"),
                }
                for name, info in report["files"].items()
            ],
        )
        for name, table in SOURCE_TABLES.items():
            buffer = []
            with (source / name).open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    record: dict[str, Any] = {"batch_id": version}
                    for key, value in row.items():
                        column_type = table.c[key].type
                        if value == "":
                            record[key] = None
                        elif isinstance(column_type, Numeric):
                            record[key] = Decimal(value)
                        elif isinstance(column_type, Date):
                            record[key] = date.fromisoformat(value)
                        else:
                            record[key] = value
                    buffer.append(record)
                    if len(buffer) >= chunk_size:
                        connection.execute(insert(table), buffer)
                        buffer.clear()
                if buffer:
                    connection.execute(insert(table), buffer)
        connection.execute(
            text("""
            INSERT INTO trading_calendar (batch_id, date, classification)
            SELECT DISTINCT batch_id, date, 'synthetic_weekday_calendar_not_exchange_sessions'
            FROM daily_prices WHERE batch_id = :batch_id
        """),
            {"batch_id": version},
        )
        if not source_unchanged(source, report):
            raise DataQualityError("Source changed during import; financial writes rolled back")
    return {"batch_id": version, "already_imported": False, "row_counts": row_counts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    url = os.environ.get("RIA_PIPELINE_DATABASE_URL")
    if not url:
        parser.error("RIA_PIPELINE_DATABASE_URL is required")
    engine = create_engine(url, hide_parameters=True)
    try:
        result = import_source(engine, args.source)
        print(json.dumps(result, sort_keys=True))
    except DataQualityError as exc:
        print(str(exc))
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
