"""Versioned investment research publication, immutable snapshots and source lineage."""

from alembic import op

revision = "0002_research"
down_revision = "0001_pipeline"
branch_labels = None
depends_on = None

DDL = [
    """CREATE TABLE calculation_methodologies (
	version TEXT NOT NULL,
	definition JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (version)
)""",
    """CREATE TABLE research_datasets (
	id VARCHAR(64) NOT NULL,
	source_batch_id VARCHAR(64) NOT NULL,
	as_of DATE NOT NULL,
	methodology_version TEXT NOT NULL,
	benchmark_policy_version TEXT NOT NULL,
	classification TEXT NOT NULL,
	calendar_id TEXT NOT NULL,
	source TEXT NOT NULL,
	status TEXT NOT NULL,
	manifest JSONB NOT NULL,
	security_count INTEGER NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	published_at TIMESTAMP WITH TIME ZONE,
	PRIMARY KEY (id),
	CHECK (status IN ('draft', 'published')),
	CHECK (security_count > 0),
	CHECK (status <> 'published' OR published_at IS NOT NULL),
	FOREIGN KEY(source_batch_id) REFERENCES ingestion_batches (id),
	FOREIGN KEY(methodology_version) REFERENCES calculation_methodologies (version)
)""",
    """CREATE TABLE research_aliases (
	name TEXT NOT NULL,
	dataset_version VARCHAR(64) NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (name),
	FOREIGN KEY(dataset_version) REFERENCES research_datasets (id)
)""",
    """CREATE TABLE research_publication_events (
	id UUID NOT NULL,
	dataset_version VARCHAR(64) NOT NULL,
	action TEXT NOT NULL,
	details JSONB NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(dataset_version) REFERENCES research_datasets (id)
)""",
    """CREATE TABLE research_snapshots (
	dataset_version VARCHAR(64) NOT NULL,
	security_id TEXT NOT NULL,
	symbol TEXT NOT NULL,
	name TEXT NOT NULL,
	security_type TEXT NOT NULL,
	asset_class TEXT NOT NULL,
	currency TEXT NOT NULL,
	latest_price NUMERIC(30, 10) NOT NULL,
	price_as_of DATE NOT NULL,
	fundamentals_as_of DATE,
	expense_ratio_decimal NUMERIC(24, 14),
	aum_usd NUMERIC(30, 10),
	payload JSONB NOT NULL,
	PRIMARY KEY (dataset_version, security_id),
	FOREIGN KEY(dataset_version) REFERENCES research_datasets (id)
)""",
    """CREATE TABLE research_benchmark_assignments (
	dataset_version VARCHAR(64) NOT NULL,
	security_id TEXT NOT NULL,
	benchmark_security_id TEXT,
	policy_version TEXT NOT NULL,
	effective_from DATE NOT NULL,
	effective_to DATE,
	rationale TEXT NOT NULL,
	status TEXT NOT NULL,
	PRIMARY KEY (dataset_version, security_id),
	FOREIGN KEY(dataset_version, security_id) REFERENCES research_snapshots (dataset_version
    , security_id),
	FOREIGN KEY(dataset_version) REFERENCES research_datasets (id)
)""",
    """CREATE TABLE research_fundamentals (
	dataset_version VARCHAR(64) NOT NULL,
	security_id TEXT NOT NULL,
	field TEXT NOT NULL,
	observation_date DATE,
	effective_from DATE,
	effective_to DATE,
	value NUMERIC,
	text_value TEXT,
	status TEXT NOT NULL,
	reason TEXT,
	source TEXT NOT NULL,
	classification TEXT NOT NULL,
	unit TEXT NOT NULL,
	PRIMARY KEY (dataset_version, security_id, field),
	FOREIGN KEY(dataset_version, security_id) REFERENCES research_snapshots (dataset_version
    , security_id),
	CHECK (status IN ('available', 'unavailable')),
	CHECK (value IS NULL OR value NOT IN ('NaN'::numeric, 'Infinity'::numeric
    , '-Infinity'::numeric)),
	FOREIGN KEY(dataset_version) REFERENCES research_datasets (id)
)""",
    """CREATE TABLE research_metrics (
	dataset_version VARCHAR(64) NOT NULL,
	security_id TEXT NOT NULL,
	name TEXT NOT NULL,
	value NUMERIC,
	status TEXT NOT NULL,
	reason TEXT,
	start_date DATE,
	end_date DATE NOT NULL,
	observations INTEGER NOT NULL,
	unit TEXT NOT NULL,
	PRIMARY KEY (dataset_version, security_id, name),
	FOREIGN KEY(dataset_version, security_id) REFERENCES research_snapshots (dataset_version
    , security_id),
	CHECK (status IN ('available', 'unavailable')),
	CHECK ((status = 'available' AND value IS NOT NULL AND reason IS NULL)
    OR (status = 'unavailable' AND value IS NULL AND reason IS NOT NULL)),
	CHECK (observations >= 0),
	CHECK (value IS NULL OR value NOT IN ('NaN'::numeric, 'Infinity'::numeric
    , '-Infinity'::numeric)),
	FOREIGN KEY(dataset_version) REFERENCES research_datasets (id)
)""",
    """CREATE TABLE research_series (
	dataset_version VARCHAR(64) NOT NULL,
	security_id TEXT NOT NULL,
	kind TEXT NOT NULL,
	points JSONB NOT NULL,
	PRIMARY KEY (dataset_version, security_id, kind),
	FOREIGN KEY(dataset_version, security_id) REFERENCES research_snapshots (dataset_version
    , security_id),
	CHECK (kind IN ('daily', 'weekly', 'monthly', 'calendar_year', 'rolling')),
	FOREIGN KEY(dataset_version) REFERENCES research_datasets (id)
)""",
]

GUARDS = """
CREATE FUNCTION research_freeze_child() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE old_id text; new_id text;
BEGIN
  IF TG_OP <> 'INSERT' THEN old_id := OLD.dataset_version; END IF;
  IF TG_OP <> 'DELETE' THEN new_id := NEW.dataset_version; END IF;
  IF EXISTS (SELECT 1 FROM research_datasets WHERE id IN (old_id, new_id)
    AND status = 'published') THEN
    RAISE EXCEPTION 'Published research is immutable';
  END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END $$;

CREATE FUNCTION research_freeze_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM research_datasets WHERE status = 'published') THEN
    RAISE EXCEPTION 'Cannot truncate published research or its source';
  END IF;
  RETURN NULL;
END $$;

CREATE FUNCTION research_guard_dataset() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE snapshot_count integer; metric_count integer; source_count integer;
BEGIN
  IF TG_OP <> 'INSERT' AND OLD.status = 'published' THEN
    RAISE EXCEPTION 'Published dataset is immutable';
  END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  IF NEW.status = 'published' THEN
    SELECT count(*) INTO snapshot_count FROM research_snapshots WHERE dataset_version = NEW.id;
    SELECT count(*) INTO metric_count FROM research_metrics WHERE dataset_version = NEW.id;
    SELECT count(*) INTO source_count FROM securities WHERE batch_id = NEW.source_batch_id;
    IF snapshot_count <> NEW.security_count OR snapshot_count <> source_count
       OR metric_count <> NEW.security_count * 33 THEN
      RAISE EXCEPTION 'Cannot publish incomplete research';
    END IF;
    IF EXISTS (SELECT 1 FROM research_snapshots WHERE dataset_version = NEW.id
        AND (price_as_of > NEW.as_of OR fundamentals_as_of > NEW.as_of))
       OR EXISTS (SELECT 1 FROM research_metrics WHERE dataset_version = NEW.id
    AND end_date > NEW.as_of) THEN
      RAISE EXCEPTION 'Cannot publish future observations';
    END IF;
    IF EXISTS (SELECT 1 FROM research_snapshots p WHERE p.dataset_version = NEW.id
      AND NOT EXISTS (SELECT 1 FROM securities s WHERE s.batch_id = NEW.source_batch_id
                      AND s.security_id = p.security_id)) THEN
      RAISE EXCEPTION 'Snapshot has no source security';
    END IF;
    IF (SELECT count(*) FROM research_series
    WHERE dataset_version = NEW.id) <> NEW.security_count * 5
       OR (SELECT count(*) FROM research_benchmark_assignments
    WHERE dataset_version = NEW.id) <> NEW.security_count
       OR (SELECT count(*) FROM research_fundamentals
    WHERE dataset_version = NEW.id) <> NEW.security_count * 22 THEN
      RAISE EXCEPTION 'Cannot publish missing research series or benchmark coverage';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION research_freeze_source() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE old_id text; new_id text;
BEGIN
  IF TG_OP <> 'INSERT' THEN
    IF TG_ARGV[0] = 'id' THEN old_id := OLD.id; ELSE old_id := OLD.batch_id; END IF;
  END IF;
  IF TG_OP <> 'DELETE' THEN
    IF TG_ARGV[0] = 'id' THEN new_id := NEW.id; ELSE new_id := NEW.batch_id; END IF;
  END IF;
  IF EXISTS (SELECT 1 FROM research_datasets WHERE source_batch_id IN (old_id, new_id)
    AND status = 'published') THEN
    RAISE EXCEPTION 'Published source evidence is immutable';
  END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END $$;

CREATE FUNCTION research_guard_alias() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE candidate date; previous date; candidate_time timestamptz; previous_time timestamptz;
BEGIN
  IF TG_OP = 'DELETE' OR TG_OP = 'TRUNCATE' THEN
    RAISE EXCEPTION 'Research aliases cannot be removed';
  END IF;
  IF TG_OP = 'UPDATE' AND NEW.name <> OLD.name THEN
    RAISE EXCEPTION 'Research aliases cannot be renamed';
  END IF;
  SELECT as_of, published_at INTO candidate, candidate_time FROM research_datasets
    WHERE id = NEW.dataset_version AND status = 'published';
  IF candidate IS NULL THEN RAISE EXCEPTION 'Alias requires a published dataset'; END IF;
  IF TG_OP = 'UPDATE' AND NEW.name = 'latest' THEN
    SELECT as_of, published_at INTO previous, previous_time FROM research_datasets
    WHERE id = OLD.dataset_version;
    IF ROW(candidate, candidate_time, NEW.dataset_version) < ROW(previous, previous_time
    , OLD.dataset_version) THEN RAISE EXCEPTION 'Latest cannot regress'; END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION research_guard_methodology() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM research_datasets WHERE methodology_version = OLD.version
    AND status = 'published') THEN
    RAISE EXCEPTION 'Published methodology is immutable';
  END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END $$;

CREATE FUNCTION research_audit_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Publication audit events are append only'; END $$;
"""

CHILDREN = (
    "research_snapshots",
    "research_metrics",
    "research_series",
    "research_fundamentals",
    "research_benchmark_assignments",
)
SOURCES = (
    "securities",
    "provider_identifiers",
    "daily_prices",
    "daily_returns",
    "corporate_actions",
    "fundamentals_monthly",
    "fund_holdings_sample",
    "source_model_portfolios",
    "risk_free_daily",
    "trading_calendar",
    "source_files",
)


def upgrade() -> None:
    for statement in DDL:
        op.execute(statement)
    op.execute(GUARDS)
    for table in CHILDREN:
        op.execute(
            f"CREATE TRIGGER freeze_published BEFORE INSERT OR UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION research_freeze_child()"
        )
    for table in SOURCES:
        op.execute(
            f"CREATE TRIGGER freeze_published_source BEFORE INSERT OR UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION research_freeze_source('batch_id')"
        )
    op.execute(
        "CREATE TRIGGER freeze_source_batch BEFORE UPDATE OR DELETE ON ingestion_batches "
        "FOR EACH ROW EXECUTE FUNCTION research_freeze_source('id')"
    )
    for table in (
        *CHILDREN,
        *SOURCES,
        "ingestion_batches",
        "research_datasets",
        "calculation_methodologies",
    ):
        op.execute(
            f"CREATE TRIGGER freeze_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION research_freeze_truncate()"
        )
    op.execute(
        "CREATE TRIGGER guard_dataset BEFORE INSERT OR UPDATE OR DELETE ON research_datasets "
        "FOR EACH ROW EXECUTE FUNCTION research_guard_dataset()"
    )
    op.execute(
        "CREATE TRIGGER guard_alias BEFORE INSERT OR UPDATE OR DELETE ON research_aliases "
        "FOR EACH ROW EXECUTE FUNCTION research_guard_alias()"
    )
    op.execute(
        "CREATE TRIGGER guard_alias_truncate BEFORE TRUNCATE ON research_aliases "
        "FOR EACH STATEMENT EXECUTE FUNCTION research_guard_alias()"
    )
    op.execute(
        "CREATE TRIGGER guard_method BEFORE UPDATE OR DELETE ON calculation_methodologies "
        "FOR EACH ROW EXECUTE FUNCTION research_guard_methodology()"
    )
    op.execute(
        "CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON research_publication_events "
        "FOR EACH ROW EXECUTE FUNCTION research_audit_append_only()"
    )
    op.execute(
        "CREATE TRIGGER append_only_truncate BEFORE TRUNCATE ON research_publication_events "
        "FOR EACH STATEMENT EXECUTE FUNCTION research_audit_append_only()"
    )


def downgrade() -> None:
    raise RuntimeError("Destructive downgrade requires a separately approved recovery plan")
