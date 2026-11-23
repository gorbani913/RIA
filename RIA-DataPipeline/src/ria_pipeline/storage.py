"""Pipeline-owned PostgreSQL tables; schema changes are applied by Alembic only."""

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

metadata = MetaData()
MONEY = Numeric(30, 10)
RATE = Numeric(24, 14)

batches = Table(
    "ingestion_batches",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("classification", Text, nullable=False),
    Column("source", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("manifest", JSONB, nullable=False),
    Column("row_counts", JSONB, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    CheckConstraint("classification = 'SYNTHETIC_DEVELOPMENT_ONLY'"),
    CheckConstraint("source = 'SYNTHETIC'"),
    CheckConstraint("status = 'validated_import_not_published'"),
)
quarantine = Table(
    "quarantine_reports",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("manifest_hash", String(64), nullable=False),
    Column("classification", Text, nullable=False),
    Column("report", JSONB, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    CheckConstraint("classification = 'SYNTHETIC_DEVELOPMENT_ONLY'"),
)


def batch_column() -> Column[str]:
    return Column("batch_id", String(64), ForeignKey("ingestion_batches.id"), primary_key=True)


def security_columns() -> list[Column[str]]:
    return [batch_column(), Column("security_id", Text, primary_key=True)]


def security_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["batch_id", "security_id"], ["securities.batch_id", "securities.security_id"]
    )


securities = Table(
    "securities",
    metadata,
    *security_columns(),
    Column("symbol", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("security_type", Text, nullable=False),
    Column("asset_class", Text, nullable=False),
    Column("currency", String(3), nullable=False),
    Column("inception_date", Date, nullable=False),
    Column("exchange", Text, nullable=False),
    Column("is_synthetic", Text, nullable=False),
    CheckConstraint("currency = 'USD'"),
    CheckConstraint("is_synthetic = 'True'"),
)
identifiers = Table(
    "provider_identifiers",
    metadata,
    *security_columns(),
    Column("provider", Text, primary_key=True),
    Column("identifier_type", Text, primary_key=True),
    Column("identifier", Text, nullable=False),
    Column("valid_from", Date, primary_key=True),
    Column("valid_to", Date),
    security_fk(),
    CheckConstraint("provider = 'SYNTHETIC'"),
    CheckConstraint("valid_to IS NULL OR valid_to >= valid_from"),
)
prices = Table(
    "daily_prices",
    metadata,
    *security_columns(),
    Column("date", Date, primary_key=True),
    *(Column(name, MONEY, nullable=False) for name in ("open", "high", "low", "close")),
    Column("volume", Numeric(24, 0), nullable=False),
    Column("currency", String(3), nullable=False),
    Column("source", Text, nullable=False),
    security_fk(),
    CheckConstraint('"low" > 0 AND "low" <= "open" AND "low" <= "close"'),
    CheckConstraint('"high" >= "open" AND "high" >= "close"'),
    CheckConstraint("volume >= 0"),
    CheckConstraint("currency = 'USD'"),
    CheckConstraint("source = 'SYNTHETIC'"),
)
returns = Table(
    "daily_returns",
    metadata,
    *security_columns(),
    Column("date", Date, primary_key=True),
    Column("daily_total_return", RATE),
    Column("total_return_index", MONEY, nullable=False),
    Column("methodology", Text, nullable=False),
    security_fk(),
    CheckConstraint("daily_total_return IS NULL OR daily_total_return > -1"),
    CheckConstraint("total_return_index > 0"),
    CheckConstraint("methodology = 'synthetic_total_return_v1'"),
)
actions = Table(
    "corporate_actions",
    metadata,
    *security_columns(),
    Column("ex_date", Date, primary_key=True),
    Column("action_type", Text, primary_key=True),
    Column("cash_amount_per_share", MONEY, nullable=False),
    Column("currency", String(3), nullable=False),
    Column("split_ratio", RATE, nullable=False),
    security_fk(),
    CheckConstraint("cash_amount_per_share >= 0"),
    CheckConstraint("currency = 'USD'"),
    CheckConstraint("action_type = 'CASH_DISTRIBUTION' AND split_ratio = 1"),
)
fundamentals = Table(
    "fundamentals_monthly",
    metadata,
    *security_columns(),
    Column("as_of_date", Date, primary_key=True),
    Column("expense_ratio_decimal", RATE, nullable=False),
    Column("aum_usd", MONEY, nullable=False),
    Column("asset_class", Text, nullable=False),
    Column("yield_percent", RATE, nullable=False),
    Column("duration_years", RATE, nullable=False),
    security_fk(),
    CheckConstraint("expense_ratio_decimal >= 0 AND aum_usd >= 0 AND duration_years >= 0"),
)
fund_holdings = Table(
    "fund_holdings_sample",
    metadata,
    *security_columns(),
    Column("as_of_date", Date, primary_key=True),
    Column("constituent_id", Text, primary_key=True),
    Column("weight", RATE, nullable=False),
    security_fk(),
    CheckConstraint("weight >= 0 AND weight <= 1"),
)
models = Table(
    "source_model_portfolios",
    metadata,
    batch_column(),
    Column("portfolio_id", Text, primary_key=True),
    Column("security_id", Text, primary_key=True),
    Column("target_weight", RATE, nullable=False),
    security_fk(),
    CheckConstraint("target_weight >= 0 AND target_weight <= 1"),
)
risk_free = Table(
    "risk_free_daily",
    metadata,
    batch_column(),
    Column("date", Date, primary_key=True),
    Column("annualized_risk_free_rate_decimal", RATE, nullable=False),
    Column("source", Text, nullable=False),
    CheckConstraint("source = 'SYNTHETIC'"),
)
calendar = Table(
    "trading_calendar",
    metadata,
    batch_column(),
    Column("date", Date, primary_key=True),
    Column("classification", Text, nullable=False),
    CheckConstraint("classification = 'synthetic_weekday_calendar_not_exchange_sessions'"),
)
source_files = Table(
    "source_files",
    metadata,
    batch_column(),
    Column("path", Text, primary_key=True),
    Column("sha256", String(64), nullable=False),
    Column("bytes", Integer, nullable=False),
    Column("rows", Integer),
    Column("columns", JSONB),
    CheckConstraint("bytes >= 0 AND (rows IS NULL OR rows >= 0)"),
)
SOURCE_TABLES = {
    "securities.csv": securities,
    "security_identifiers.csv": identifiers,
    "daily_prices.csv": prices,
    "daily_total_returns.csv": returns,
    "corporate_actions.csv": actions,
    "fundamentals_monthly.csv": fundamentals,
    "fund_holdings_sample.csv": fund_holdings,
    "model_portfolios.csv": models,
    "risk_free_daily.csv": risk_free,
}

# Published research is provider-neutral; source imports remain private to this solution.
methodologies = Table(
    "calculation_methodologies",
    metadata,
    Column("version", Text, primary_key=True),
    Column("definition", JSONB, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
)
research_datasets = Table(
    "research_datasets",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("source_batch_id", String(64), ForeignKey("ingestion_batches.id"), nullable=False),
    Column("as_of", Date, nullable=False),
    Column(
        "methodology_version", Text, ForeignKey("calculation_methodologies.version"), nullable=False
    ),
    Column("benchmark_policy_version", Text, nullable=False),
    Column("classification", Text, nullable=False),
    Column("calendar_id", Text, nullable=False),
    Column("source", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("manifest", JSONB, nullable=False),
    Column("security_count", Integer, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
    Column("published_at", DateTime(timezone=True)),
    CheckConstraint("status IN ('draft', 'published')"),
    CheckConstraint("security_count > 0"),
    CheckConstraint("status <> 'published' OR published_at IS NOT NULL"),
)


def research_key() -> list[Column[str]]:
    return [
        Column("dataset_version", String(64), ForeignKey("research_datasets.id"), primary_key=True),
        Column("security_id", Text, primary_key=True),
    ]


research_snapshots = Table(
    "research_snapshots",
    metadata,
    *research_key(),
    Column("symbol", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("security_type", Text, nullable=False),
    Column("asset_class", Text, nullable=False),
    Column("currency", Text, nullable=False),
    Column("latest_price", MONEY, nullable=False),
    Column("price_as_of", Date, nullable=False),
    Column("fundamentals_as_of", Date),
    Column("expense_ratio_decimal", RATE),
    Column("aum_usd", MONEY),
    Column("payload", JSONB, nullable=False),
)
research_metrics = Table(
    "research_metrics",
    metadata,
    *research_key(),
    Column("name", Text, primary_key=True),
    # Unbounded NUMERIC preserves the exact canonical finite statistical value.
    Column("value", Numeric),
    Column("status", Text, nullable=False),
    Column("reason", Text),
    Column("start_date", Date),
    Column("end_date", Date, nullable=False),
    Column("observations", Integer, nullable=False),
    Column("unit", Text, nullable=False),
    ForeignKeyConstraint(
        ["dataset_version", "security_id"],
        ["research_snapshots.dataset_version", "research_snapshots.security_id"],
    ),
    CheckConstraint("status IN ('available', 'unavailable')"),
    CheckConstraint(
        "(status = 'available' AND value IS NOT NULL AND reason IS NULL) OR "
        "(status = 'unavailable' AND value IS NULL AND reason IS NOT NULL)"
    ),
    CheckConstraint("observations >= 0"),
    CheckConstraint(
        "value IS NULL OR value NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric)"
    ),
)
research_series = Table(
    "research_series",
    metadata,
    *research_key(),
    Column("kind", Text, primary_key=True),
    Column("points", JSONB, nullable=False),
    ForeignKeyConstraint(
        ["dataset_version", "security_id"],
        ["research_snapshots.dataset_version", "research_snapshots.security_id"],
    ),
    CheckConstraint("kind IN ('daily', 'weekly', 'monthly', 'calendar_year', 'rolling')"),
)
fundamental_attributes = Table(
    "research_fundamentals",
    metadata,
    *research_key(),
    Column("field", Text, primary_key=True),
    Column("observation_date", Date),
    Column("effective_from", Date),
    Column("effective_to", Date),
    Column("value", Numeric),
    Column("text_value", Text),
    Column("status", Text, nullable=False),
    Column("reason", Text),
    Column("source", Text, nullable=False),
    Column("classification", Text, nullable=False),
    Column("unit", Text, nullable=False),
    ForeignKeyConstraint(
        ["dataset_version", "security_id"],
        ["research_snapshots.dataset_version", "research_snapshots.security_id"],
    ),
    CheckConstraint("status IN ('available', 'unavailable')"),
    CheckConstraint(
        "value IS NULL OR value NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric)"
    ),
)
benchmark_assignments = Table(
    "research_benchmark_assignments",
    metadata,
    *research_key(),
    Column("benchmark_security_id", Text),
    Column("policy_version", Text, nullable=False),
    Column("effective_from", Date, nullable=False),
    Column("effective_to", Date),
    Column("rationale", Text, nullable=False),
    Column("status", Text, nullable=False),
    ForeignKeyConstraint(
        ["dataset_version", "security_id"],
        ["research_snapshots.dataset_version", "research_snapshots.security_id"],
    ),
)
research_aliases = Table(
    "research_aliases",
    metadata,
    Column("name", Text, primary_key=True),
    Column("dataset_version", String(64), ForeignKey("research_datasets.id"), nullable=False),
    Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
)
research_events = Table(
    "research_publication_events",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("dataset_version", String(64), ForeignKey("research_datasets.id"), nullable=False),
    Column("action", Text, nullable=False),
    Column("details", JSONB, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    ),
)
