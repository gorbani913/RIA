"""Environment-driven PostgreSQL migrations; no credentials in source control."""

import os

from alembic import context
from sqlalchemy import create_engine, pool

from ria_pipeline.storage import metadata

config = context.config
target_metadata = metadata
database_url = os.environ.get("RIA_PIPELINE_DATABASE_URL")
if not database_url:
    raise RuntimeError("RIA_PIPELINE_DATABASE_URL is required")
if not database_url.startswith("postgresql"):
    raise RuntimeError("Pipeline migrations require PostgreSQL")

if context.is_offline_mode():
    context.configure(url=database_url, target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    supplied_connection = config.attributes.get("connection")
    if supplied_connection is not None:
        context.configure(connection=supplied_connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
    else:
        engine = create_engine(database_url, poolclass=pool.NullPool)
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=metadata)
            with context.begin_transaction():
                context.run_migrations()
