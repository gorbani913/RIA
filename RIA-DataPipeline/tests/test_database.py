"""Real PostgreSQL 17 migrations and import tests in an isolated test namespace."""

import csv
import os
import re
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, insert, inspect, select, text
from sqlalchemy.exc import IntegrityError

from ria_pipeline import import_data
from ria_pipeline.discovery import discover
from ria_pipeline.storage import SOURCE_TABLES, batches, prices, quarantine, source_files

PIPELINE = Path(__file__).resolve().parents[1]
REPO = PIPELINE.parent
SOURCE = Path(
    os.environ.get(
        "RIA_PIPELINE_SOURCE_DIR",
        str(Path("/data") if Path("/data").is_dir() else REPO / "RIA-Data"),
    )
)
DATABASE_URL = os.environ.get("RIA_PIPELINE_TEST_DATABASE_URL")


class ImportIdentityTests(unittest.TestCase):
    def test_same_source_different_import_contract_has_different_identity(self):
        report = {"report_schema_version": "1.0.0", "files": {"source.csv": {"sha256": "a" * 64}}}
        original = import_data.manifest_hash(report)
        with patch.object(import_data, "IMPORT_CONTRACT_VERSION", "synthetic_csv_v2"):
            self.assertNotEqual(import_data.manifest_hash(report), original)


@unittest.skipUnless(
    DATABASE_URL, "RIA_PIPELINE_TEST_DATABASE_URL is required for real PostgreSQL integration"
)
class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin_engine = create_engine(DATABASE_URL, hide_parameters=True)
        if not cls.admin_engine.url.database or "test" not in cls.admin_engine.url.database:
            raise RuntimeError("Integration tests require an explicitly named test database")
        with cls.admin_engine.connect() as connection:
            version = int(connection.execute(text("SHOW server_version_num")).scalar_one())
            if not 170000 <= version < 180000:
                raise RuntimeError(f"PostgreSQL 17 required, got server_version_num={version}")
        cls.schema = "pipeline_test_" + uuid4().hex
        with cls.admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{cls.schema}"'))
        cls.addClassCleanup(cls.cleanup_namespace)
        cls.engine = create_engine(
            DATABASE_URL,
            hide_parameters=True,
            connect_args={"options": f"-csearch_path={cls.schema}"},
        )
        config = Config(str(PIPELINE / "alembic.ini"))
        with patch.dict(os.environ, {"RIA_PIPELINE_DATABASE_URL": DATABASE_URL}):
            with cls.engine.begin() as connection:
                if inspect(connection).get_table_names():
                    raise AssertionError("Migration test namespace must start empty")
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
        cls.source_report = discover(SOURCE)
        cls.imported = import_data.import_source(cls.engine, SOURCE)

    @classmethod
    def cleanup_namespace(cls):
        if hasattr(cls, "engine"):
            cls.engine.dispose()
        # Only a UUID-generated namespace in an explicitly named test database.
        if re.fullmatch(r"pipeline_test_[0-9a-f]{32}", cls.schema) is None:
            raise RuntimeError("Refusing cleanup of an unexpected test namespace")
        with cls.admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{cls.schema}" CASCADE'))
        cls.admin_engine.dispose()

    def test_all_source_rows_and_hashes_are_imported(self):
        with self.engine.connect() as connection:
            for name, table in SOURCE_TABLES.items():
                count = connection.execute(select(func.count()).select_from(table)).scalar_one()
                self.assertEqual(count, self.source_report["files"][name]["rows"], name)
            self.assertEqual(
                connection.execute(select(func.count()).select_from(source_files)).scalar_one(), 11
            )
            self.assertEqual(
                connection.execute(text("SELECT count(*) FROM trading_calendar")).scalar_one(), 2610
            )
            self.assertEqual(
                connection.execute(select(batches.c.status)).scalar_one(),
                "validated_import_not_published",
            )

    def test_same_source_import_is_idempotent(self):
        result = import_data.import_source(self.engine, SOURCE)
        self.assertTrue(result["already_imported"])
        self.assertEqual(result["batch_id"], self.imported["batch_id"])
        with self.engine.connect() as connection:
            self.assertEqual(
                connection.execute(select(func.count()).select_from(batches)).scalar_one(), 1
            )

    def test_exact_decimal_roundtrip_and_database_constraints(self):
        with (SOURCE / "daily_prices.csv").open(newline="", encoding="utf-8-sig") as stream:
            source = next(csv.DictReader(stream))
        with self.engine.connect() as connection:
            stored = (
                connection.execute(
                    select(prices)
                    .where(prices.c.security_id == source["security_id"])
                    .order_by(prices.c.date)
                    .limit(1)
                )
                .mappings()
                .one()
            )
        self.assertIsInstance(stored["close"], Decimal)
        self.assertEqual(stored["close"], Decimal(source["close"]))
        invalid = dict(stored)
        invalid["security_id"] = "NONEXISTENT"
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as connection:
                connection.execute(insert(prices), invalid)

    def test_corrupt_source_is_quarantined_without_financial_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source"
            shutil.copytree(SOURCE, source)
            path = source / "corporate_actions.csv"
            with path.open(newline="", encoding="utf-8-sig") as stream:
                reader = csv.DictReader(stream)
                fields, rows = reader.fieldnames, list(reader)
            rows[0]["cash_amount_per_share"] = "9999"
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaises(import_data.DataQualityError):
                import_data.import_source(self.engine, source)
        with self.engine.connect() as connection:
            self.assertEqual(
                connection.execute(select(func.count()).select_from(batches)).scalar_one(), 1
            )
            self.assertGreaterEqual(
                connection.execute(select(func.count()).select_from(quarantine)).scalar_one(), 1
            )
            self.assertEqual(
                connection.execute(select(func.count()).select_from(prices)).scalar_one(),
                self.source_report["files"]["daily_prices.csv"]["rows"],
            )

    def test_transaction_rolls_back_on_mid_import_failure(self):
        # A changed contract gives a new identity for the same bytes. Inject an
        # I/O failure after batch insertion; the surrounding transaction rolls back.
        original_open = Path.open

        def fail_price_open(path, *args, **kwargs):
            if path.name == "daily_prices.csv" and kwargs.get("encoding") == "utf-8-sig":
                raise OSError("Injected mid-import read failure")
            return original_open(path, *args, **kwargs)

        with patch.object(import_data, "IMPORT_CONTRACT_VERSION", "rollback_test_v1"):
            with patch.object(import_data, "discover", return_value=self.source_report):
                with patch.object(Path, "open", fail_price_open):
                    with self.assertRaises(OSError):
                        import_data.import_source(self.engine, SOURCE)
        with self.engine.connect() as connection:
            self.assertEqual(
                connection.execute(select(func.count()).select_from(batches)).scalar_one(), 1
            )


if __name__ == "__main__":
    unittest.main()
