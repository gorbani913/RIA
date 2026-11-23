"""Real PostgreSQL publication and adversarial immutability verification.

Only a generated namespace in an explicitly named test database is created and
removed. Original source files and existing application schemas are untouched.
"""

import os
import re
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, insert, inspect, select, text
from sqlalchemy.exc import DBAPIError

from ria_pipeline import publication
from ria_pipeline.import_data import import_source
from ria_pipeline.storage import (
    batches,
    benchmark_assignments,
    fundamental_attributes,
    research_aliases,
    research_datasets,
    research_events,
    research_metrics,
    research_series,
    research_snapshots,
    securities,
)

PIPELINE = Path(__file__).resolve().parents[1]
SOURCE = Path(
    os.environ.get(
        "RIA_PIPELINE_SOURCE_DIR",
        str(Path("/data") if Path("/data").is_dir() else PIPELINE.parent / "RIA-Data"),
    )
)
DATABASE_URL = os.environ.get("RIA_PIPELINE_TEST_DATABASE_URL")
METRIC_NAMES = {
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
    "volatility",
    "sharpe_ratio",
    "sortino_ratio",
    "downside_deviation",
    "max_drawdown",
    "value_at_risk_95",
    "expected_shortfall_95",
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


@pytest.mark.integration
@unittest.skipUnless(DATABASE_URL, "Real PostgreSQL test database URL is required")
class ResearchPublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin_engine = create_engine(DATABASE_URL, hide_parameters=True)
        if cls.admin_engine.url.database != "ria_pipeline_test":
            raise RuntimeError("Publication tests require ria_pipeline_test")
        with cls.admin_engine.connect() as connection:
            version = int(connection.execute(text("SHOW server_version_num")).scalar_one())
            if not 170000 <= version < 180000:
                raise RuntimeError("Publication tests require PostgreSQL17")
        cls.schema = "research_test_" + uuid4().hex
        with cls.admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{cls.schema}"'))
        cls.addClassCleanup(cls.cleanup_namespace)
        cls.engine = create_engine(
            DATABASE_URL,
            hide_parameters=True,
            connect_args={"options": f"-csearch_path={cls.schema}"},
        )
        cfg = Config(str(PIPELINE / "alembic.ini"))
        with cls.engine.begin() as connection:
            if inspect(connection).get_table_names():
                raise AssertionError("Publication namespace must begin empty")
            cfg.attributes["connection"] = connection
            with patch.dict(os.environ, {"RIA_PIPELINE_DATABASE_URL": DATABASE_URL}):
                command.upgrade(cfg, "head")
                command.check(cfg)
        cls.batch_id = import_source(cls.engine, SOURCE)["batch_id"]
        cls.current = publication.publish_research(cls.engine, cls.batch_id)
        cls.version = cls.current["dataset_version"]
        cls.historical = publication.publish_research(
            cls.engine, cls.batch_id, as_of=date(2026, 10, 30)
        )
        cls.old_version = cls.historical["dataset_version"]

    @classmethod
    def cleanup_namespace(cls):
        if hasattr(cls, "engine"):
            cls.engine.dispose()
        if re.fullmatch(r"research_test_[0-9a-f]{32}", cls.schema) is None:
            raise RuntimeError("Refusing cleanup of unexpected schema")
        with cls.admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{cls.schema}" CASCADE'))
        cls.admin_engine.dispose()

    def latest(self):
        with self.engine.connect() as connection:
            return connection.execute(
                select(research_aliases.c.dataset_version).where(
                    research_aliases.c.name == "latest"
                )
            ).scalar_one()

    def reject_guard(self, statement, parameters=None, setup=None):
        """Rollback all fixture work and require a deliberate PL/pgSQL rejection."""
        with self.engine.connect() as connection:
            transaction = connection.begin()
            try:
                if setup is not None:
                    setup(connection)
                with self.assertRaises(DBAPIError) as raised:
                    with connection.begin_nested():
                        connection.execute(text(statement), parameters or {"version": self.version})
                self.assertEqual(getattr(raised.exception.orig, "sqlstate", None), "P0001")
            finally:
                transaction.rollback()

    def test_complete_universe_has_normalized_metrics_and_explicit_coverage(self):
        self.assertEqual(self.current["security_count"], 100)
        self.assertEqual(self.current["benchmark_unavailable"], 12)
        with self.engine.connect() as connection:
            for table, expected in (
                (research_snapshots, 100),
                (research_metrics, 3300),
                (research_series, 500),
                (fundamental_attributes, 2200),
                (benchmark_assignments, 100),
            ):
                actual = connection.execute(
                    select(func.count())
                    .select_from(table)
                    .where(table.c.dataset_version == self.version)
                ).scalar_one()
                self.assertEqual(actual, expected, table.name)
            snapshots = (
                connection.execute(
                    select(research_snapshots.c.payload).where(
                        research_snapshots.c.dataset_version == self.version
                    )
                )
                .scalars()
                .all()
            )
            for payload in snapshots:
                self.assertEqual(set(payload["metrics"]), METRIC_NAMES)
                self.assertEqual(payload["quality"]["status"], "validated")
                for metric in payload["metrics"].values():
                    self.assertEqual(metric["dataset_version"], self.version)
                    self.assertEqual(metric["classification"], "SYNTHETIC_DEVELOPMENT_ONLY")
                    self.assertTrue(metric["calculated_at"])
                    self.assertTrue(metric["methodology_version"])
                    if metric["status"] == "available":
                        self.assertIsInstance(metric["value"], str)
                        self.assertTrue(Decimal(metric["value"]).is_finite())
                        self.assertIsNone(metric["reason"])
                    else:
                        self.assertIsNone(metric["value"])
                        self.assertTrue(metric["reason"])
                self.assertEqual(
                    payload["metrics"]["trailing_10y_annualized"]["reason"], "insufficient_history"
                )
            for metric_name in ("beta", "r_squared", "jensens_alpha"):
                available = connection.execute(
                    select(func.count())
                    .select_from(research_metrics)
                    .where(
                        research_metrics.c.dataset_version == self.version,
                        research_metrics.c.name == metric_name,
                        research_metrics.c.status == "available",
                    )
                ).scalar_one()
                self.assertEqual(available, 88)
            expense_count = connection.execute(
                select(func.count())
                .select_from(fundamental_attributes)
                .where(
                    fundamental_attributes.c.dataset_version == self.version,
                    fundamental_attributes.c.field == "expense_ratio_decimal",
                    fundamental_attributes.c.status == "available",
                )
            ).scalar_one()
            self.assertEqual(expense_count, 70)
            for name in (
                "gross_expense_ratio",
                "net_expense_ratio",
                "sector_exposure",
                "geographic_exposure",
            ):
                count = connection.execute(
                    select(func.count())
                    .select_from(fundamental_attributes)
                    .where(
                        fundamental_attributes.c.dataset_version == self.version,
                        fundamental_attributes.c.field == name,
                        fundamental_attributes.c.status == "unavailable",
                        fundamental_attributes.c.value.is_(None),
                    )
                ).scalar_one()
                self.assertEqual(count, 100, name)
            daily = connection.execute(
                select(research_series.c.points).where(
                    research_series.c.dataset_version == self.version,
                    research_series.c.security_id == "SEC00001",
                    research_series.c.kind == "daily",
                )
            ).scalar_one()
            self.assertEqual(len(daily), 2610)
            self.assertEqual(daily[-1]["date"], "2026-11-20")

    def test_idempotent_publication_and_monotonic_latest(self):
        with self.engine.connect() as connection:
            before = {
                table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
                for table in (
                    research_datasets,
                    research_snapshots,
                    research_metrics,
                    research_events,
                )
            }
        again = publication.publish_research(self.engine, self.batch_id)
        old_again = publication.publish_research(
            self.engine, self.batch_id, as_of=date(2026, 10, 30)
        )
        self.assertTrue(again["already_published"])
        self.assertEqual(again["dataset_version"], self.version)
        self.assertTrue(old_again["already_published"])
        self.assertFalse(old_again["promoted_latest"])
        self.assertEqual(self.latest(), self.version)
        with self.engine.connect() as connection:
            after = {
                table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
                for table in (
                    research_datasets,
                    research_snapshots,
                    research_metrics,
                    research_events,
                )
            }
        self.assertEqual(after, before)

    def test_historical_snapshot_has_no_future_fundamentals(self):
        self.assertFalse(self.historical["promoted_latest"])
        self.assertEqual(self.historical["as_of"], "2026-10-30")
        with self.engine.connect() as connection:
            row = (
                connection.execute(
                    select(research_snapshots).where(
                        research_snapshots.c.dataset_version == self.old_version,
                        research_snapshots.c.security_id == "SEC00001",
                    )
                )
                .mappings()
                .one()
            )
        self.assertEqual(row["price_as_of"], date(2026, 10, 30))
        self.assertEqual(row["fundamentals_as_of"], date(2026, 9, 30))
        october = [
            p for p in self._series(self.old_version, "monthly") if p["end_date"] == "2026-10-30"
        ]
        self.assertEqual(len(october), 1)
        self.assertFalse(october[0]["partial"])

    def _series(self, version, kind):
        with self.engine.connect() as connection:
            return connection.execute(
                select(research_series.c.points).where(
                    research_series.c.dataset_version == version,
                    research_series.c.security_id == "SEC00001",
                    research_series.c.kind == kind,
                )
            ).scalar_one()

    def test_published_research_and_its_source_are_immutable_by_direct_sql(self):
        statements = [
            "UPDATE research_datasets SET status='draft' WHERE id=:version",
            "DELETE FROM research_datasets WHERE id=:version",
            "UPDATE research_snapshots SET latest_price=1 WHERE dataset_version=:version",
            "DELETE FROM research_metrics WHERE dataset_version=:version",
            "UPDATE research_series SET points='[]'::jsonb WHERE dataset_version=:version",
            "UPDATE research_fundamentals SET value=0 WHERE dataset_version=:version",
            "DELETE FROM research_benchmark_assignments WHERE dataset_version=:version",
            "UPDATE calculation_methodologies SET definition='{}'::jsonb",
            "DELETE FROM research_publication_events",
            "TRUNCATE research_metrics",
            "TRUNCATE research_publication_events",
        ]
        for statement in statements:
            with self.subTest(statement=statement):
                self.reject_guard(statement)
        for statement in (
            "UPDATE daily_prices SET close=close+1 WHERE batch_id=:batch",
            "DELETE FROM daily_returns WHERE batch_id=:batch",
            "UPDATE ingestion_batches SET source='SYNTHETIC' WHERE id=:batch",
            "TRUNCATE daily_prices",
        ):
            with self.subTest(statement=statement):
                self.reject_guard(statement, {"batch": self.batch_id})

    def test_insert_and_cross_version_moves_cannot_bypass_immutability(self):
        draft_batch = "d" * 64

        def source_setup(connection):
            batch = dict(
                connection.execute(select(batches).where(batches.c.id == self.batch_id))
                .mappings()
                .one()
            )
            batch["id"] = draft_batch
            connection.execute(insert(batches), batch)
            security = dict(
                connection.execute(
                    select(securities).where(securities.c.batch_id == self.batch_id).limit(1)
                )
                .mappings()
                .one()
            )
            security["batch_id"], security["security_id"] = draft_batch, "NEW_SOURCE_SECURITY"
            connection.execute(insert(securities), security)

        self.reject_guard(
            "UPDATE securities SET batch_id=:published WHERE batch_id=:draft",
            {"published": self.batch_id, "draft": draft_batch},
            setup=source_setup,
        )
        self.reject_guard(
            "INSERT INTO securities "
            "SELECT batch_id,'NEW_SECURITY',symbol,name,security_type,asset_class,"
            "currency,inception_date,exchange,is_synthetic FROM securities "
            "WHERE batch_id=:batch LIMIT 1",
            {"batch": self.batch_id},
        )
        self.reject_guard(
            "INSERT INTO research_metrics "
            "SELECT dataset_version,security_id,'EXTRA_METRIC',value,status,reason,"
            "start_date,end_date,observations,unit FROM research_metrics "
            "WHERE dataset_version=:version LIMIT 1"
        )

    def test_unpublished_child_cannot_be_moved_into_or_out_of_published_version(self):
        draft_version = "e" * 64

        def setup(connection):
            dataset = dict(
                connection.execute(
                    select(research_datasets).where(research_datasets.c.id == self.version)
                )
                .mappings()
                .one()
            )
            dataset.update(id=draft_version, status="draft", published_at=None, manifest={})
            connection.execute(insert(research_datasets), dataset)
            snapshot = dict(
                connection.execute(
                    select(research_snapshots).where(
                        research_snapshots.c.dataset_version == self.version,
                        research_snapshots.c.security_id == "SEC00001",
                    )
                )
                .mappings()
                .one()
            )
            snapshot.update(dataset_version=draft_version, security_id="NEW_DRAFT_SECURITY")
            connection.execute(insert(research_snapshots), snapshot)
            metric = dict(
                connection.execute(
                    select(research_metrics).where(
                        research_metrics.c.dataset_version == self.version,
                        research_metrics.c.security_id == "SEC00001",
                        research_metrics.c.name == "beta",
                    )
                )
                .mappings()
                .one()
            )
            metric.update(dataset_version=draft_version, security_id="NEW_DRAFT_SECURITY")
            connection.execute(insert(research_metrics), metric)

        self.reject_guard(
            "UPDATE research_metrics SET dataset_version=:published, "
            "security_id='SEC00001',name='INJECTED' WHERE dataset_version=:draft",
            {"published": self.version, "draft": draft_version},
            setup=setup,
        )
        self.reject_guard(
            "UPDATE research_metrics SET dataset_version=:draft, "
            "security_id='NEW_DRAFT_SECURITY',name='EXTRACTED' "
            "WHERE dataset_version=:published AND security_id='SEC00001' AND name='beta'",
            {"published": self.version, "draft": draft_version},
            setup=setup,
        )

    def test_database_rejects_incomplete_publication(self):
        draft_version = "a" * 64

        def setup(connection):
            dataset = dict(
                connection.execute(
                    select(research_datasets).where(research_datasets.c.id == self.version)
                )
                .mappings()
                .one()
            )
            dataset.update(id=draft_version, status="draft", published_at=None, manifest={})
            connection.execute(insert(research_datasets), dataset)

        self.reject_guard(
            "UPDATE research_datasets SET status='published', published_at=CURRENT_TIMESTAMP "
            "WHERE id=:version",
            {"version": draft_version},
            setup=setup,
        )

    def test_latest_alias_cannot_regress_be_deleted_truncated_or_renamed(self):
        self.reject_guard(
            "UPDATE research_aliases SET dataset_version=:old WHERE name='latest'",
            {"old": self.old_version},
        )
        for statement in (
            "DELETE FROM research_aliases WHERE name='latest'",
            "UPDATE research_aliases SET name='archived' WHERE name='latest'",
            "TRUNCATE research_aliases",
        ):
            with self.subTest(statement=statement):
                self.reject_guard(statement)
        self.assertEqual(self.latest(), self.version)

    def test_calculation_failure_rolls_back_the_entire_new_publication(self):
        with self.engine.connect() as connection:
            before = {
                table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
                for table in (
                    research_datasets,
                    research_snapshots,
                    research_metrics,
                    research_events,
                )
            }
        real_calculation = publication.calculate_research
        calls = 0

        def fail_second(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise ArithmeticError("Injected calculation failure")
            return real_calculation(*args, **kwargs)

        with patch.object(publication, "calculate_research", fail_second):
            with self.assertRaisesRegex(ArithmeticError, "Injected calculation failure"):
                publication.publish_research(self.engine, self.batch_id, as_of=date(2026, 9, 30))
        self.assertEqual(calls, 2)
        self.assertEqual(self.latest(), self.version)
        with self.engine.connect() as connection:
            after = {
                table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
                for table in (
                    research_datasets,
                    research_snapshots,
                    research_metrics,
                    research_events,
                )
            }
            drafts = connection.execute(
                select(func.count())
                .select_from(research_datasets)
                .where(research_datasets.c.status == "draft")
            ).scalar_one()
        self.assertEqual(after, before)
        self.assertEqual(drafts, 0)
