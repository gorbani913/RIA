# Repository instructions

Build only the user-authorized milestone. Phase 0 was merged in PR #1. The current
milestone completes synthetic investment research, immutable publication, authenticated
read-only APIs, the independent application HTTP consumer, and safe dataset refresh.
Read PROGRESS.md, RESEARCH_METHODOLOGY.md and DEVELOPMENT_PLAN.md first.

## Boundaries and financial rules

- RIA-Data is immutable source evidence. Never edit, normalize, or execute its files.
- RIA-DataPipeline owns market data; RIA-App consumes versioned HTTP contracts.
  Do not share tables, ORM models, migrations, or database credentials.
- Use Decimal for money, prices, quantities, and weights; serialize as strings.
- Preserve provenance and synthetic/actual/hypothetical/backtested classifications.
- Investigate reconciliation discrepancies; never silently repair or publish failures.
- Models and benchmarks are separate from client holdings. Approved versions are immutable.
- Rebalancing is recommendation-only. No trading or client custody integration is implemented.
- Tenant IDs from requests are never authorization. Business endpoints require verified
  identity, tenant membership, role, and object access before they can be introduced.
- Do not claim compliance, account synchronization, production readiness, or successful
  checks without evidence. Never commit credentials, private client data, or local .env files.

## Development and review

Use feature branches and pull requests; never force-push or merge without explicit
user approval. Preserve existing history and unrelated changes. Database changes
must use the owning solution's Alembic migrations; no destructive changes without approval.

For significant changes, delegate bounded work to the specialist roles under
.codex/agents. Architect reviews boundaries first; implementation owns explicit
files; QA independently verifies; security reviews relevant risks; DevOps verifies
CI and deployment. No simultaneous writes to the same files. These are ordinary
task delegates, not background autonomous processes. Inherit the parent model and
permissions. Follow current runtime concurrency limits.

Run the commands in TESTING.md for affected solutions and the data-discovery
checks when data contracts change. Update PROGRESS.md with exact commands, outcomes,
commit/PR references, blockers, and the next milestone. CI definitions alone are
not passing CI evidence. Health endpoints prove liveness only.

Do not add frontend screens until working authorized backend APIs exist.
