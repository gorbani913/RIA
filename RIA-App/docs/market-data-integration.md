# Application market-data integration

RIA-App consumes the independently deployed pipeline through its versioned HTTP contract.
It never reads pipeline database tables or imports pipeline storage/calculator code.
Current data are entirely synthetic. The research frontend and tenant/business workflows
are subsequent work; this integration supplies their validated security-data boundary.

## Configuration and readiness

From the repository root, initialize ignored credentials and the API-only transport:

```powershell
python scripts/init_dev_env.py
python scripts/ensure_market_network.py
python scripts/refresh_market_data.py --source D:/RIA/RIA-Data
```

Use the actual source directory. The credential helper preserves existing passwords and
appends missing settings, with the same RIA_MARKET_DATA_API_KEY in both solution .env files.
It does not silently reconcile inconsistent existing keys or rotate database passwords.
Never expose the service key to browser code, URLs or repository history.

Start the app and run the consumer in its real container:

```powershell
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml up --build -d --wait api
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml exec -T api python -m ria_app.market_data
```

The app's RIA_MARKET_DATA_URL is http://ria-market-data:8101 on the labeled
ria-market-data-v1 network. Only APIs share that network; PostgreSQL containers remain
on isolated project networks with unexposed host ports. The app receives a URL and
service key, never pipeline DB credentials. The pipeline API reads using a separate
SELECT-only role; operators alone perform migrations/import/publication.

The CLI resolves a published dataset, searches securities, retrieves a profile and validates
the wire contract. A successful ready report includes dataset version, synthetic
classification, sample security and available metric keys without printing credentials.
It is stronger evidence than /health/live. Actual IDs/results are recorded in PROGRESS.md.

## Version-safe usage

MarketDataClient in backend/src/ria_app/market_data.py uses only standard HTTP/JSON/Decimal
facilities. Resolve latest once for a screen/workflow, then reuse that client session:

```python
import os

from ria_app.market_data import MarketDataClient

client = MarketDataClient(
    os.environ["RIA_MARKET_DATA_URL"],
    os.environ["RIA_MARKET_DATA_API_KEY"],
)
dataset = client.resolve_latest()
securities = client.search(asset_class="US Large Equity")
profile = client.profile(securities["data"][0]["security_id"])
```

The first response pins its immutable version/classification; subsequent requests retain
that version and reject unexpected changes. resolve_latest(refresh=True) intentionally
starts a new selection. Do not combine results from different pinned versions in one
comparison, portfolio calculation or report. Explicit historical versions remain accessible
when later source batches/corrections are published.

Prices, monetary attributes, returns and statistics cross HTTP as finite decimal strings.
Use decimal_value for exact Decimal conversion. Availability and measurement period are
part of each metric, not display decorations: null/insufficient/provider/benchmark/undefined
values must stay unavailable. Never render them as 0 or silently drop their coverage share.
Structured weights retain finite decimal-string constituents and may be partial/signed;
the generic consumer does not assume they total one or represent a long-only portfolio.

The client rejects malformed metadata/numeric values, incompatible API versions, redirects
and oversized responses. Timeouts/retries are bounded; auth errors are not retried. It does
not forward credentials to redirect targets or expose upstream response bodies as app errors.
See API_CONTRACTS.md for endpoint/filter/pagination semantics.

## Current synthetic coverage

All 100 securities have source price/return histories. The source has 70 funds with generic
synthetic expenses/AUM/yield/duration. Expense ratio is not identified as gross or net.
The development benchmark policy covers 88 securities, including labeled proxy
self-comparisons; 12 lack a same-class proxy and retain unavailable relative metrics.
Strict ten-year trailing history is insufficient. Sector/geographic and many sourced
fundamental fields remain unavailable instead of fabricated. Inspect METRIC_COVERAGE.md
and RESEARCH_METHODOLOGY.md before choosing UI labels or calculation assumptions.

Provider adapters and new pipeline versions may later supply real market data through the
same HTTP/availability contract. Classification changes must be explicit when a new version
is selected. Real provider access/licensing and synthetic-only raw-schema changes still
require implementation; current ingestion is not a live provider integration.

## Application boundary

This global market-research service key is not user/tenant authorization. Add verified
identity, membership, role/object permissions and application RLS before exposing client
records or model-edit workflows. Security-level research is not client account holdings,
actual portfolio performance, custody synchronization, investment approval or live trading.

Verify every security and all required research fields over real HTTP:

```powershell
docker compose --env-file RIA-App/infrastructure/.env -f RIA-App/infrastructure/compose.yaml exec -T api python -m ria_app.verify_research
```

This checks the complete published universe, pinned provenance, 33 required metric
fields per security and fundamental availability records without accessing the
pipeline database. App CI executes this same command against the real producer.
