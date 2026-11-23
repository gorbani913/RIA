"""Only explicit PostgreSQL URLs; credentials never reside in migration configuration."""

import os

from alembic import context
from sqlalchemy import create_engine, pool

from ria_app.storage import metadata

url = os.environ.get("RIA_APP_DATABASE_URL")
if not url or not url.startswith("postgresql"):
    raise RuntimeError("RIA_APP_DATABASE_URL must identify PostgreSQL")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
