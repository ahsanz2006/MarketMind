# Security review

Reviewed 2026-12-06 for the **single-owner, loopback-only research boundary**. Public production and
multi-user security acceptance are withheld. See [production-readiness.md](production-readiness.md)
and the executed final receipt for verification; this document is not a penetration-test certificate.

## Implemented boundary and checks

`api/app.py:authorize` requires a configured token of at least 32 characters and constant-time byte
comparison. The owner comes from settings, never an arbitrary owner header. Portfolio, risk-limit,
transaction, recorded valuation/history/performance, watchlist and alert operations scope queries by
owner; foreign resources return 404. API and disposable PostgreSQL tests exercise 401, ownership,
conflicting IDs, invalid requests and missing data. New watchlist/history tests cover a second configured
owner. A bearer token is a local-owner credential, not a public session/tenant architecture.

Ledger mutations lock the portfolio for validation and insertion, bind SQL values, and replay backdated
events before commit. Same UUID/content is idempotent; conflict-safe PostgreSQL insertion handles
concurrent collisions across portfolios. Unique sequence/indexes and Decimal/Numeric arithmetic protect
ordering and precision. Alembic 0002 enforces ledger shape and rejects updates/deletes; migration 0004
also makes valuation snapshots append-only. New schema creation is explicit, never application-startup
`create_all`. The test fixture was repaired to remove `public` from its search path; tests now initialize
all migrations in their own schema on a fresh disposable cluster.

Input monetary fields reject nonfinite, negative or excess-scale values; UTC-aware, nonfuture ledger
times are required. Output financial amounts/prices/shares are decimal strings. Writes have a 64 KiB
actual-body limit including streamed requests. Query limits are bounded where documented. Some ledger
reads still replay the complete portfolio; there is no load-tested public resource isolation.

Provider JSON HTTP uses fixed HTTPS hosts, no redirects, request/payload limits, bounded retries,
Retry-After handling and persistent host-wide quotas. Auth and JSON/schema failures return safe static
errors; exception bodies/URLs/auth headers are not echoed. News evidence URLs are normalized but never
fetched by the event-study command. `http(s)` provenance does not prove safety, relevance or primary
verification; a future frontend must validate/escape links/text. No LLM executes instructions from news.

Snapshots retain hashes/manifests and atomic current pointers. Model UUID syntax is constrained and
SHA256 is checked **before** trusted local joblib deserialization. Hashes do not make arbitrary pickle
safe: only trusted local researchers may write the model directory. API data is mounted read-only in
Compose; model serving never accepts uploaded artifacts. There is no cryptographically signed registry
or separately approved active pointer; immutable model IDs are the current selection boundary.

Settings use SecretStr for credentials; SQL engine parameter hiding is enabled. Provider failures and
job error history store categories rather than raw exception messages. JSON logging has static
operational events and suppresses noisy provider/SQL clients; it is not a general-purpose redactor for
arbitrary future log messages. Configured-secret scans and file exclusions are checked in the final
receipt. A configured-secret scan cannot prove absence of every unknown credential. Synthetic test
tokens/passwords are deliberately labeled and are not deployment secrets.

Compose binds API/DB ports to loopback, requires a nonempty database password, drops backend Linux
capabilities, uses no-new-privileges, a nonroot API, read-only API root/data and bounded CPU/memory.
Raw data, state, .env and model files are excluded from the image build context. The Python/PostgreSQL
images use digests; uv's build-stage image and GitHub action references still use version tags.
Only YAML/structural checks were executable here; no image, runtime isolation or vulnerability scan
was validated because Docker is unavailable.

## Material gaps and operating restrictions

- No OIDC, roles, public sessions, CSRF/session lifecycle, tenant identity binding, TLS termination,
  token rotation or per-owner public rate limiting. Keep API/DB local and token server-side in the
  future frontend proxy. CORS is not broadly enabled. No public deployment is authorized by this audit.
- No encrypted backup/restore exercise, tested recovery objective, retention/deletion policy or durable
  disaster-recovery proof. pg_dump/pg_restore are absent from the provided standalone PostgreSQL binary
  set. Runbook commands are procedures, not execution evidence.
- No load/penetration testing, supply-chain/image vulnerability scan, centralized security audit sink,
  request-correlation system, operational metrics/SLOs or multi-host quota enforcement.
- No verified primary-source event workflow, approved predictive policy, independent signed model
  promotion/rollback lifecycle, or clearance for market/news/model redistribution.
- Known local analytics limitations remain: managed DuckDB memory is not a process RSS guarantee;
  library pools must be configured before numerical imports; no public resource-exhaustion guarantee
  follows from the single-host lease or row bounds.

These gaps block production acceptance. They are not grounds to invent data, approve a failed model,
or weaken stale/missing-input abstention.
