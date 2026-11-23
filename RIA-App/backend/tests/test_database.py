"""Independent application database test; never targets the development database."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text


@pytest.mark.integration
def test_postgres17_migrations_and_solution_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    url = os.environ.get("RIA_APP_TEST_DATABASE_URL")
    if not url:
        pytest.skip("RIA_APP_TEST_DATABASE_URL is not configured")
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT current_database()")).scalar_one() == "ria_app_test"
        assert connection.execute(text("SHOW server_version_num")).scalar_one().startswith("17")
        assert (
            connection.execute(
                text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
            ).scalar_one()
            is False
        )
    monkeypatch.setenv("RIA_APP_DATABASE_URL", url)
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")
    command.check(cfg)
    with engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT value FROM foundation_metadata WHERE key = 'solution'")
            ).scalar_one()
            == "ria-app"
        )
        assert connection.execute(text("SELECT to_regclass('daily_prices')")).scalar_one() is None
    engine.dispose()
