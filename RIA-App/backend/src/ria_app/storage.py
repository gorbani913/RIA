"""Phase 0 metadata only; tenant schemas require their own reviewed migrations."""

from sqlalchemy import Column, MetaData, String, Table

metadata = MetaData()
foundation_metadata = Table(
    "foundation_metadata",
    metadata,
    Column("key", String(80), primary_key=True),
    Column("value", String(255), nullable=False),
)
