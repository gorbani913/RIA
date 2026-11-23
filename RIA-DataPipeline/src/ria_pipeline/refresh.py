"""Validate a selected dataset folder, append its version, publish, and advance latest."""

from __future__ import annotations

import argparse
import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from ria_pipeline.discovery import discover
from ria_pipeline.import_data import DataQualityError, import_source, manifest_hash
from ria_pipeline.publication import publish_research
from ria_pipeline.storage import batches, research_aliases, research_datasets


def inspect_update(source: Path, engine: Engine | None = None) -> dict[str, Any]:
    """No database writes, including no quarantine records, during inspection."""
    report = discover(source)
    proposed = manifest_hash(report)
    previous: dict[str, Any] | None = None
    if engine is not None:
        with engine.connect() as connection:
            query = (
                select(batches)
                .join(research_datasets, research_datasets.c.source_batch_id == batches.c.id)
                .join(
                    research_aliases, research_aliases.c.dataset_version == research_datasets.c.id
                )
                .where(research_aliases.c.name == "latest")
            )
            row = connection.execute(query).mappings().one_or_none()
            if row:
                previous = dict(row)
    files = report["files"]
    old_files = previous["manifest"].get("files", previous["manifest"]) if previous else {}
    counts = {name: info["rows"] for name, info in files.items() if "rows" in info}
    return {
        "source_directory": str(source.resolve()),
        "proposed_source_batch_id": proposed,
        "classification": report["classification"],
        "errors": report["error_count"],
        "warnings": report["warning_count"],
        "findings": report["findings"],
        "calendar": {
            key: value for key, value in report["calendar"].items() if key != "per_security"
        },
        "row_counts": counts,
        "previous_source_batch_id": previous["id"] if previous else None,
        "changed_files": [
            name
            for name, info in files.items()
            if old_files.get(name, {}).get("sha256") != info["sha256"]
        ],
        "row_count_delta": {
            name: count - (previous["row_counts"].get(name, 0) if previous else 0)
            for name, count in counts.items()
        },
        "database_writes": False,
    }


def refresh_data(
    engine: Engine, source: Path, *, as_of: date | None = None, promote: bool = True
) -> dict[str, Any]:
    changes = inspect_update(source, engine)
    imported = import_source(engine, source)
    # A calculation failure leaves the prior published alias unchanged. The accepted
    # raw batch remains auditable and can be retried after fixing the calculation.
    published = publish_research(engine, imported["batch_id"], as_of=as_of, promote=promote)
    return {
        "import": imported,
        "research": published,
        "changes": changes,
        "database_writes": not imported["already_imported"]
        or not published["already_published"]
        or published["promoted_latest"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--compare-current",
        action="store_true",
        help="Compare a dry run with the running database; no writes",
    )
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--no-promote", action="store_true")
    args = parser.parse_args()
    if not args.source.is_dir():
        parser.error("Source must be a dataset directory")
    url = os.environ.get("RIA_PIPELINE_DATABASE_URL")
    if args.dry_run:
        # Can inspect before the database exists; exact source counts/hashes are
        # returned without starting or modifying a database.
        if args.compare_current:
            if not url:
                parser.error("RIA_PIPELINE_DATABASE_URL is required for --compare-current")
            preview_engine = create_engine(url, hide_parameters=True)
            try:
                result = inspect_update(args.source, preview_engine)
            except SQLAlchemyError:
                print(
                    json.dumps(
                        {
                            "status": "failed",
                            "database_writes": False,
                            "error": "Start and migrate the pipeline before database comparison",
                        }
                    )
                )
                return 1
            finally:
                preview_engine.dispose()
        else:
            result = inspect_update(args.source)
        result["compared_with_database"] = args.compare_current
        result["dry_run"] = True
        print(json.dumps(result, sort_keys=True))
        return 1 if result["errors"] or result["warnings"] else 0
    if not url:
        parser.error("RIA_PIPELINE_DATABASE_URL is required")
    engine = create_engine(url, hide_parameters=True)
    try:
        print(
            json.dumps(
                refresh_data(engine, args.source, as_of=args.as_of, promote=not args.no_promote),
                sort_keys=True,
            )
        )
    except (DataQualityError, ValueError, ArithmeticError) as error:
        print(json.dumps({"status": "failed", "error": str(error), "latest_unchanged": True}))
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
