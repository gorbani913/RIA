# Security model

Status: threat model and implementation requirements. The foundation and authorized
PostgreSQL 17 migration/synthetic-import extension contain no client-data API and do not
implement production identity, tenant isolation or compliance. New infrastructure must use
distinct databases, users, credentials, names and volumes without changing prior resources.

## Trust boundaries

Untrusted browsers and source-provider data enter independently validated APIs/adapters.
The application database, pipeline database, artifact storage and identity provider have
separate credentials and privileges. Market-data APIs are read-only to the application.
Internet-facing deployment requires TLS and trusted proxy configuration; development
Compose is local-only and is not a production security posture.

## Principal threats and required controls

| Threat | Required mitigation and verification |
| --- | --- |
| Tenant or client data exposure | Verified identity, server-derived membership, object checks, RLS and adversarial DB/API tests |
| Forged tenant context | Ignore tenant IDs as proof; validate selected membership and use transaction-local DB context |
| Pool/background scope leakage | Scope every transaction/job; test connection reuse, retries, exports and notification fanout |
| Financial input poisoning | Preserve originals, validate references/numeric values/actions/returns, quarantine failures, gated publication |
| Mutation of approved definitions | Database-enforced immutable versions and children; test direct SQL and alternate write paths |
| Stale or synthetic data presented as actual | Timestamp, classification and version propagation; stale-price controls and report verification |
| Credential or PII disclosure | Secret store, redacted structured logs, safe errors, minimal health payloads and scanning |
| Malicious uploads | Size/type controls, safe names, isolated parsing/scanning, authorized downloads, no executable source execution |
| Unauthorized recommendations/execution | Explicit adviser approval; no brokerage integration or automated advice delivery |
| Data loss/audit tampering | Least privilege, append-only events, backups and restore drills; restricted retention/deletion roles |
| Request abuse | Bounded pagination, timeouts, upload limits and identity-aware rate limits |

## Planned authorization

Validate OIDC issuer, audience, signature, expiry and token purpose using a selected provider.
Do not implement production password/token cryptography from scratch. Browser session
design must address secure/HttpOnly/SameSite cookies, CSRF, logout, revocation and MFA.
Tenant IDs supplied by a browser select a candidate scope only; the server verifies active
membership and role. Client access also requires client/account/household authorization.

Roles are platform administrator, firm administrator, adviser and client. Platform operations
require explicit audited privileges; platform role does not silently confer unrestricted
access to client records. Advisers access assigned clients, and firm administrators are
limited to their firm. Object-level checks apply to detail/list/search/download routes.

Database RLS must use both visibility and write policies. Runtime roles are non-owner,
non-superuser and lack BYPASSRLS. Transaction-local tenant context prevents pooled-session
leakage. Composite foreign keys include tenant IDs. Tests must run as the actual runtime
role rather than a migration owner, which could bypass intended controls.

## Audit, messaging and reports

Audit events record trusted actor, tenant, action, object/version, UTC time and correlation
ID. Record approval/override justification and immutable input references. Do not copy
secrets or full sensitive documents/messages into general logs. Message participants,
report recipients and artifact downloads require object authorization. Retention, supervision,
legal hold and deletion requirements need policy and independent review before launch.

## Operations

Keep secrets out of Git; commit examples with placeholders only. Separate runtime and
migration secrets, rotate credentials and restrict database/network access. Dependency
scans and lockfiles supplement review. CI uses least-privilege permissions and avoids
giving untrusted PR code deployment credentials. Production deployment, backup encryption,
restore tests, incident response, monitoring and recovery targets remain future gates.

No statement here certifies SEC, FINRA, SOC 2 or other legal/regulatory compliance. Current
applicable obligations and control sufficiency require independent qualified verification.
