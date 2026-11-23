# RIA wealth management platform

Application-ready synthetic investment research in two independently buildable solutions:

- `RIA-DataPipeline`: validated ingestion, financial analytics, immutable publication and authenticated research APIs.
- `RIA-App`: independent HTTP research consumer and SaaS foundation; tenant business workflows are next.
- `RIA-Data`: original, immutable **synthetic development data**. Every observation
  is fabricated, including benchmarks, fund assets, sample holdings, and risk-free rates.

No real accounts, investment advice, trading, or production financial services are
implemented. The pipeline publishes research under `/api/v1`; the app consumes it over HTTP.
The source universe has 100 synthetic securities with 33 metric records per security.
See the [verified research report](RIA-DataPipeline/docs/research-readiness.json) for actual
coverage, expected unavailable fields and independent numerical reconciliation.

Setup commands: [SETUP.md](SETUP.md). Research availability: [METRIC_COVERAGE.md](METRIC_COVERAGE.md).

Read [PROGRESS.md](PROGRESS.md) for verified status and [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)
for milestone gates. Architecture and security decisions are documented in
[ARCHITECTURE.md](ARCHITECTURE.md) and [SECURITY_MODEL.md](SECURITY_MODEL.md).

## Local development

Python 3.12+ and Docker Compose v2 are required. Each solution can be installed
and run independently; see its `infrastructure/README.md` and [TESTING.md](TESTING.md).
The Next.js frontend is deferred until authenticated backend APIs exist.

Discovery uses only the Python standard library. See [DATA_INVENTORY.md](DATA_INVENTORY.md)
for the exact reproducible command, observed counts, file hashes, and findings.

## Repository workflow

Authoritative remote: https://github.com/gorbani913/RIA (private).
Use feature branches and review pull requests. No automatic merging.
Never commit `.env` files or alter `RIA-Data`. `.gitattributes` preserves its bytes.

Specialist instructions use the documented `.codex/agents/*.toml` format;
see [.codex/README.md](.codex/README.md).
