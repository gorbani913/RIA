# RIA wealth management platform

Phase 0 foundation for two independently buildable solutions in one repository:

- `RIA-DataPipeline`: discovery, validation, PostgreSQL import; research analytics and publication next.
- `RIA-App`: adviser/client SaaS foundation; business capabilities are planned.
- `RIA-Data`: original, immutable **synthetic development data**. Every observation
  is fabricated, including benchmarks, fund assets, sample holdings, and risk-free rates.

No real accounts, investment advice, trading, or production financial services are
implemented. The current APIs expose process health only.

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
