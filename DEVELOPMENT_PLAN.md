# Development plan

Work proceeds in reviewable milestones on feature branches. Never merge without the
owner's approval. The first milestone is Phase 0 only; later phases depend on verified
foundation evidence and review. `PROGRESS.md` records current results and blockers.

## Phase 0: repository and architecture foundation

Deliver source-preserving discovery and reports, independent solution scaffolds, health-only
APIs, development Docker infrastructure, documented architecture/security/contracts,
supported repository agent instructions, automated foundation tests and CI, and a foundation
pull request. Inspect remote metadata and history before selecting a branch base; empty
`ls-remote` output alone does not establish authentication or permissions.

The owner additionally authorized new isolated PostgreSQL 17 databases, automated Alembic
migrations, validated synthetic import and independent database integration tests. Preserve
all existing containers/volumes. These extend the infrastructure milestone; research
completion remains a separate, larger requirement.

Exit gates require evidence for all of the following:

- Authoritative GitHub connection, permissions, branch/history/workflow inspection and preserved history.
- Complete source inventory with hashes, quality findings and reconciliation results.
- Both independently buildable foundations and required documentation.
- Supported specialized agent configuration, with validation appropriate to the installed Codex version.
- Executed initial tests and a successful Docker development startup/smoke check.
- CI workflows and a prepared reviewable pull request; branch protection status verified or explicitly unavailable.

An absent Docker daemon, missing GitHub credentials or unexecuted CI is a blocker to the
corresponding acceptance gate, not evidence of success. Complete other reversible work
and document the exact blocker. Do not start business features to mask missing gates.

## Phase 1: market-data pipeline

Add independent Alembic schema, provider interfaces and synthetic adapter, staged/idempotent
ingestion, validation/quarantine, corporate actions, independently reconciled returns,
immutable dataset publication and versioned read APIs. PostgreSQL integration and migration
tests precede publication. Split into schema, ingestion/validation and API PRs when useful.
No unresolved financial discrepancy may pass publication.

The added research requirement establishes this sequence after discovery: ingestion and
validation; canonical security master; price/total-return preparation; performance analytics;
risk analytics; governed benchmark-relative analytics; effective-dated fundamentals and
provider interfaces; investment-ready snapshots; research/screening APIs; RIA-App research
interface. Begin with `METRIC_COVERAGE.md`. The DataPipeline foundation is not complete
until RIA-App retrieves validated reproducible investment-ready analytics. Missing provider
coverage is reported separately from calculation defects; never replace unavailable values
with zero. No third solution is introduced.

## Phase 2: application foundation

Implement verified identity, tenant memberships/roles, object authorization and database
RLS; demonstrate adversarial tenant/client isolation with the real runtime DB role.
Introduce Next.js design system and adviser/client workflows connected to working APIs.
Dashboard AUM requires account holdings and valuation inputs; use empty states until these exist.

## Phase 3: investment management

Version risk questionnaires with separate tolerance/capacity and human approval. Add exact
Decimal models, manually entered/synthetic accounts and transactions, valuation snapshots,
model assignments and immutable benchmark governance. No synthetic holdings become custody data.

## Phase 4: analytics and recommendation-only rebalancing

Implement reproducible performance/risk calculations, benchmark comparisons, constraints,
drift, cash-aware proposed trades and adviser approvals. Independently verify calculations,
classification, timing, fees and cash-flow conventions. Block proposals on unavailable or
unvalidated prices and apply explicit stale-price warnings/controls. No live trading.

## Phase 5: client portal and reporting

Build client-authorized account views, snapshot-based PDF/data exports, report permissions,
firm branding, messaging, notifications and retention controls. Every major screen must use
working APIs. Store calculation, benchmark, input-dataset and artifact versions for reproduction.

## Phase 6: production hardening

Verify security, isolation, load, financial reconciliation, backup restoration, monitoring,
incident response, operational runbooks and deployment rollback. Resolve identity, retention,
hosting and independent regulatory/control review dependencies. No compliance certification
is implied by completing technical checks.

## Phase 7: Alpha Vantage

Verify current licensing, commercial redistribution and category coverage before access.
Implement adapter, bounded rate limiting/retries, backfills, increments and source-specific
reconciliation behind the existing contracts. Continue supporting synthetic test datasets.
Market-data access does not synchronize custodian accounts.

## Review sequence

Architect reviews boundaries and invariants; implementation stays within owned modules;
QA executes checks; security reviews affected trust boundaries; DevOps verifies builds and CI;
prepare the PR with evidence, limitations, migrations and acceptance criteria. Agents may
combine roles for small changes, but must distinguish execution evidence from recommendations.

## Current execution status

Phase 0 merged in PR #1. The synthetic application-ready research milestone is implemented
and verified locally: all100 profiles/3300metric records are published and consumed by
RIA-App over HTTP; field coverage and independent numerical receipts are recorded in
PROGRESS.md and each solution's readiness JSON. This milestone includes the requested safe
folder-selection refresh utility. The next application milestone is identity/tenancy and
adviser/client workflows against these contracts. Real-data ingestion/provider licensing
remain deliberately separate; unavailable source fields are not calculation defects.
