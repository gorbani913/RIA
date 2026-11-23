"""Application-owned schema marker; no client/business records yet."""

import sqlalchemy as sa
from alembic import op

revision = "0001_app_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "foundation_metadata",
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("value", sa.String(255), nullable=False),
    )
    op.bulk_insert(
        sa.table("foundation_metadata", sa.column("key"), sa.column("value")),
        [{"key": "solution", "value": "ria-app"}],
    )


def downgrade() -> None:
    raise RuntimeError("Destructive downgrade requires a separately reviewed migration")
