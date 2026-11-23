"""Refresh utility regressions using tiny synthetic sources and isolated PostgreSQL."""

import csv
import os
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text

from ria_pipeline import storage as db
from ria_pipeline.discovery import SCHEMAS, discover
from ria_pipeline.import_data import DataQualityError
from ria_pipeline.refresh import inspect_update, refresh_data


def write_source(path: Path, *, expanded: bool = False, expense: str = "0.001") -> Path:
    """All observations are fabricated test data, never copies of original RIA-Data."""
    path.mkdir()
    sessions = ["2026-10-30", "2026-11-02"]
    if expanded:
        sessions.append("2026-11-03")
    securities = [("S1", "ETF"), ("S2", "Benchmark Proxy")]
    if expanded:
        securities.append(("S3", "Equity"))
    rows = {
        "securities.csv": [
            [sid, sid, "Synthetic " + sid, kind, "Equity", "USD", "2026-10-30", "SIMULATED", "True"]
            for sid, kind in securities
        ],
        "security_identifiers.csv": [
            [sid, "SYNTHETIC", "SYMBOL", sid, "2026-10-30", ""] for sid, _ in securities
        ],
        "daily_prices.csv": [],
        "daily_total_returns.csv": [],
        "corporate_actions.csv": [["S1", "2026-11-02", "CASH_DISTRIBUTION", "1", "USD", "1"]],
        "fundamentals_monthly.csv": [["S1", "2026-10-31", expense, "100000", "Equity", "1.5", "3"]],
        "fund_holdings_sample.csv": [["S1", "2026-10-30", "SYNHOLD1", "1"]],
        "model_portfolios.csv": [["MODEL1", "S1", "1"]],
        "risk_free_daily.csv": [[session, "0.02", "SYNTHETIC"] for session in sessions],
    }
    values = {
        "S1": [("100", "", "100"), ("100", "0.01", "101"), ("101", "0.01", "102.01")],
        "S2": [("100", "", "100"), ("102", "0.02", "102"), ("103", "0.0098039216", "103")],
        "S3": [("100", "", "100"), ("100", "0", "100"), ("100", "0", "100")],
    }
    for sid, _ in securities:
        for session, (close, total_return, wealth) in zip(sessions, values[sid], strict=False):
            rows["daily_prices.csv"].append(
                [sid, session, close, close, close, close, "100", "USD", "SYNTHETIC"]
            )
            rows["daily_total_returns.csv"].append(
                [sid, session, total_return, wealth, "synthetic_total_return_v1"]
            )
    for name, data in rows.items():
        with (path / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(SCHEMAS[name].split())
            writer.writerows(data)
    return path


@pytest.fixture
def refresh_engine():
    url = os.environ.get("RIA_PIPELINE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("RIA_PIPELINE_TEST_DATABASE_URL is required for PostgreSQL refresh tests")
    administrative = create_engine(url, hide_parameters=True)
    if administrative.url.database != "ria_pipeline_test":
        raise RuntimeError("Refresh integration tests require ria_pipeline_test")
    schema = "refresh_test_" + uuid4().hex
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
        yield engine
    finally:
        engine.dispose()
        if re.fullmatch(r"refresh_test_[0-9a-f]{32}", schema) is None:
            raise RuntimeError("Refusing cleanup outside generated refresh test namespace")
        with administrative.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        administrative.dispose()


def database_counts(engine):
    with engine.connect() as connection:
        return {
            table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
            for table in [db.batches, db.research_datasets, db.quarantine, db.research_events]
        }


def selected_latest(engine):
    with engine.connect() as connection:
        return connection.execute(
            select(db.research_aliases.c.dataset_version).where(
                db.research_aliases.c.name == "latest"
            )
        ).scalar_one()


def test_tiny_refresh_sources_are_independently_reconcilable_and_dry_run_is_read_only(tmp_path):
    for name, expanded, expense in [("first", False, "0.001"), ("updated", True, "0.002")]:
        source = write_source(tmp_path / name, expanded=expanded, expense=expense)
        report = discover(source)
        assert report["error_count"] == 0, report["findings"]
        assert report["warning_count"] == 0
        inspected = inspect_update(source)
        assert inspected["database_writes"] is False
        assert inspected["errors"] == 0
        assert inspected["row_counts"]["securities.csv"] == (3 if expanded else 2)


@pytest.mark.integration
def test_refresh_adds_data_and_corrections_without_rewriting_pinned_versions(
    refresh_engine, tmp_path
):
    initial = write_source(tmp_path / "initial")
    updated = write_source(tmp_path / "updated", expanded=True, expense="0.002")
    correction = write_source(tmp_path / "correction", expanded=True, expense="0.003")
    first = refresh_data(refresh_engine, initial)
    first_version = first["research"]["dataset_version"]
    assert first["research"]["security_count"] == 2
    assert selected_latest(refresh_engine) == first_version
    before_inspection = database_counts(refresh_engine)
    preview = inspect_update(updated, refresh_engine)
    assert preview["database_writes"] is False
    assert preview["row_count_delta"]["securities.csv"] == 1
    assert preview["row_count_delta"]["daily_prices.csv"] == 5
    assert "fundamentals_monthly.csv" in preview["changed_files"]
    assert database_counts(refresh_engine) == before_inspection

    second = refresh_data(refresh_engine, updated)
    second_version = second["research"]["dataset_version"]
    assert second_version != first_version
    assert second["research"]["security_count"] == 3
    assert selected_latest(refresh_engine) == second_version
    with refresh_engine.connect() as connection:
        old = (
            connection.execute(
                select(db.research_snapshots).where(
                    db.research_snapshots.c.dataset_version == first_version,
                    db.research_snapshots.c.security_id == "S1",
                )
            )
            .mappings()
            .one()
        )
        current = (
            connection.execute(
                select(db.research_snapshots).where(
                    db.research_snapshots.c.dataset_version == second_version,
                    db.research_snapshots.c.security_id == "S1",
                )
            )
            .mappings()
            .one()
        )
        assert old["expense_ratio_decimal"] == Decimal("0.001")
        assert current["expense_ratio_decimal"] == Decimal("0.002")
        assert old["price_as_of"] == date(2026, 11, 2)
        assert current["price_as_of"] == date(2026, 11, 3)
    repeated = refresh_data(refresh_engine, updated)
    assert repeated["import"]["already_imported"] is True
    assert repeated["research"]["already_published"] is True
    assert database_counts(refresh_engine)["ingestion_batches"] == 2
    assert database_counts(refresh_engine)["research_datasets"] == 2

    corrected = refresh_data(refresh_engine, correction)
    corrected_version = corrected["research"]["dataset_version"]
    assert corrected_version != second_version
    assert selected_latest(refresh_engine) == corrected_version
    replay = refresh_data(refresh_engine, updated)
    assert replay["research"]["already_published"] is True
    assert replay["research"]["promoted_latest"] is False
    assert selected_latest(refresh_engine) == corrected_version
    assert database_counts(refresh_engine)["ingestion_batches"] == 3
    assert database_counts(refresh_engine)["research_datasets"] == 3


@pytest.mark.integration
def test_dry_run_does_not_quarantine_and_failed_refresh_preserves_latest(refresh_engine, tmp_path):
    valid = write_source(tmp_path / "valid")
    broken = write_source(tmp_path / "broken", expense="0.002")
    first = refresh_data(refresh_engine, valid)
    previous = first["research"]["dataset_version"]
    # Change a distribution without corresponding prices/returns: a genuine discrepancy.
    action_file = broken / "corporate_actions.csv"
    text_content = action_file.read_text()
    action_file.write_text(text_content.replace(",1,USD,1", ",2,USD,1"), encoding="utf-8")
    before = database_counts(refresh_engine)
    preview = inspect_update(broken, refresh_engine)
    assert preview["errors"] > 0
    assert preview["database_writes"] is False
    assert database_counts(refresh_engine) == before
    assert selected_latest(refresh_engine) == previous
    with pytest.raises(DataQualityError):
        refresh_data(refresh_engine, broken)
    after = database_counts(refresh_engine)
    assert after["quarantine_reports"] == before["quarantine_reports"] + 1
    assert after["ingestion_batches"] == before["ingestion_batches"]
    assert after["research_datasets"] == before["research_datasets"]
    assert selected_latest(refresh_engine) == previous
