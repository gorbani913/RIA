"""Initial pipeline-owned PostgreSQL schema; frozen DDL, no application tables."""

from alembic import op

revision = "0001_pipeline"
down_revision = None
branch_labels = None
depends_on = None

DDL = [
    """
CREATE TABLE ingestion_batches (
	id VARCHAR(64) NOT NULL, 
	classification TEXT NOT NULL, 
	source TEXT NOT NULL, 
	status TEXT NOT NULL, 
	manifest JSONB NOT NULL, 
	row_counts JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (classification = 'SYNTHETIC_DEVELOPMENT_ONLY'), 
	CHECK (source = 'SYNTHETIC'), 
	CHECK (status = 'validated_import_not_published')
)
    """,
    """
CREATE TABLE quarantine_reports (
	id UUID NOT NULL, 
	manifest_hash VARCHAR(64) NOT NULL, 
	classification TEXT NOT NULL, 
	report JSONB NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (classification = 'SYNTHETIC_DEVELOPMENT_ONLY')
)
    """,
    """
CREATE TABLE risk_free_daily (
	batch_id VARCHAR(64) NOT NULL, 
	date DATE NOT NULL, 
	annualized_risk_free_rate_decimal NUMERIC(24, 14) NOT NULL, 
	source TEXT NOT NULL, 
	PRIMARY KEY (batch_id, date), 
	CHECK (source = 'SYNTHETIC'), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE securities (
	batch_id VARCHAR(64) NOT NULL, 
	security_id TEXT NOT NULL, 
	symbol TEXT NOT NULL, 
	name TEXT NOT NULL, 
	security_type TEXT NOT NULL, 
	asset_class TEXT NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	inception_date DATE NOT NULL, 
	exchange TEXT NOT NULL, 
	is_synthetic TEXT NOT NULL, 
	PRIMARY KEY (batch_id, security_id), 
	CHECK (currency = 'USD'), 
	CHECK (is_synthetic = 'True'), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE source_files (
	batch_id VARCHAR(64) NOT NULL, 
	path TEXT NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	bytes INTEGER NOT NULL, 
	rows INTEGER, 
	columns JSONB, 
	PRIMARY KEY (batch_id, path), 
	CHECK (bytes >= 0 AND (rows IS NULL OR rows >= 0)), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE trading_calendar (
	batch_id VARCHAR(64) NOT NULL, 
	date DATE NOT NULL, 
	classification TEXT NOT NULL, 
	PRIMARY KEY (batch_id, date), 
	CHECK (classification = 'synthetic_weekday_calendar_not_exchange_sessions'), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE corporate_actions (
	batch_id VARCHAR(64) NOT NULL, 
	security_id TEXT NOT NULL, 
	ex_date DATE NOT NULL, 
	action_type TEXT NOT NULL, 
	cash_amount_per_share NUMERIC(30, 10) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	split_ratio NUMERIC(24, 14) NOT NULL, 
	PRIMARY KEY (batch_id, security_id, ex_date, action_type), 
	FOREIGN KEY(batch_id, security_id) REFERENCES securities (batch_id, security_id), 
	CHECK (cash_amount_per_share >= 0), 
	CHECK (currency = 'USD'), 
	CHECK (action_type = 'CASH_DISTRIBUTION' AND split_ratio = 1), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE daily_prices (
	batch_id VARCHAR(64) NOT NULL, 
	security_id TEXT NOT NULL, 
	date DATE NOT NULL, 
	open NUMERIC(30, 10) NOT NULL, 
	high NUMERIC(30, 10) NOT NULL, 
	low NUMERIC(30, 10) NOT NULL, 
	close NUMERIC(30, 10) NOT NULL, 
	volume NUMERIC(24, 0) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	source TEXT NOT NULL, 
	PRIMARY KEY (batch_id, security_id, date), 
	FOREIGN KEY(batch_id, security_id) REFERENCES securities (batch_id, security_id), 
	CHECK ("low" > 0 AND "low" <= "open" AND "low" <= "close"), 
	CHECK ("high" >= "open" AND "high" >= "close"), 
	CHECK (volume >= 0), 
	CHECK (currency = 'USD'), 
	CHECK (source = 'SYNTHETIC'), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE daily_returns (
	batch_id VARCHAR(64) NOT NULL, 
	security_id TEXT NOT NULL, 
	date DATE NOT NULL, 
	daily_total_return NUMERIC(24, 14), 
	total_return_index NUMERIC(30, 10) NOT NULL, 
	methodology TEXT NOT NULL, 
	PRIMARY KEY (batch_id, security_id, date), 
	FOREIGN KEY(batch_id, security_id) REFERENCES securities (batch_id, security_id), 
	CHECK (daily_total_return IS NULL OR daily_total_return > -1), 
	CHECK (total_return_index > 0), 
	CHECK (methodology = 'synthetic_total_return_v1'), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE fund_holdings_sample (
	batch_id VARCHAR(64) NOT NULL, 
	security_id TEXT NOT NULL, 
	as_of_date DATE NOT NULL, 
	constituent_id TEXT NOT NULL, 
	weight NUMERIC(24, 14) NOT NULL, 
	PRIMARY KEY (batch_id, security_id, as_of_date, constituent_id), 
	FOREIGN KEY(batch_id, security_id) REFERENCES securities (batch_id, security_id), 
	CHECK (weight >= 0 AND weight <= 1), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE fundamentals_monthly (
	batch_id VARCHAR(64) NOT NULL, 
	security_id TEXT NOT NULL, 
	as_of_date DATE NOT NULL, 
	expense_ratio_decimal NUMERIC(24, 14) NOT NULL, 
	aum_usd NUMERIC(30, 10) NOT NULL, 
	asset_class TEXT NOT NULL, 
	yield_percent NUMERIC(24, 14) NOT NULL, 
	duration_years NUMERIC(24, 14) NOT NULL, 
	PRIMARY KEY (batch_id, security_id, as_of_date), 
	FOREIGN KEY(batch_id, security_id) REFERENCES securities (batch_id, security_id), 
	CHECK (expense_ratio_decimal >= 0 AND aum_usd >= 0 AND duration_years >= 0), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE provider_identifiers (
	batch_id VARCHAR(64) NOT NULL, 
	security_id TEXT NOT NULL, 
	provider TEXT NOT NULL, 
	identifier_type TEXT NOT NULL, 
	identifier TEXT NOT NULL, 
	valid_from DATE NOT NULL, 
	valid_to DATE, 
	PRIMARY KEY (batch_id, security_id, provider, identifier_type, valid_from), 
	FOREIGN KEY(batch_id, security_id) REFERENCES securities (batch_id, security_id), 
	CHECK (provider = 'SYNTHETIC'), 
	CHECK (valid_to IS NULL OR valid_to >= valid_from), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
    """
CREATE TABLE source_model_portfolios (
	batch_id VARCHAR(64) NOT NULL, 
	portfolio_id TEXT NOT NULL, 
	security_id TEXT NOT NULL, 
	target_weight NUMERIC(24, 14) NOT NULL, 
	PRIMARY KEY (batch_id, portfolio_id, security_id), 
	FOREIGN KEY(batch_id, security_id) REFERENCES securities (batch_id, security_id), 
	CHECK (target_weight >= 0 AND target_weight <= 1), 
	FOREIGN KEY(batch_id) REFERENCES ingestion_batches (id)
)
    """,
]


def upgrade():
    for statement in DDL:
        op.execute(statement)


def downgrade():
    raise RuntimeError("Destructive downgrade requires an explicitly reviewed recovery plan")
