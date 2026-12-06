# Production readiness and acceptance gates

Audited 2026-12-06. **NOT PRODUCTION READY.** Verified scope is a local, single-owner research backend
with manual USD accounting and unapproved WAIT outputs. Successful tests do not approve financial
models, verify all external feeds, or establish a running deployment.

## Executed verification

`uv sync --locked` ran successfully with CPython 3.12.16. Optional boosting/NLP groups were restored
using the locked environment. Ruff lint, Ruff formatting, mypy, compileall, OpenAPI regeneration,
Compose YAML structure and the full automated suite are recorded in the final machine-readable receipt
`docs/reports/completion-checks.json`. Test counts/timing in that receipt supersede intermediate runs.
No skipped PostgreSQL/optional-runtime tests are represented as successful infrastructure checks.

The final full suite had **87 passed, zero skipped, one Starlette/httpx deprecation warning,
14.26 seconds**, with **75% statement coverage**. This includes cached FinBERT probability/replay,
optional boosting smoke, fresh PostgreSQL migrations/concurrency and the synthetic complete backend
workflow. It is not fresh sentiment accuracy, full branch coverage or production validation.
Intermediate failed attempts were corrected and retained in progress/log notes; they were not reported
as successful checks. The final receipt records the exact check outputs and scope.

Disposable PostgreSQL 16.16 was freshly initialized on loopback port 55433, with a unique test schema
per suite and search_path limited to that schema. Tests run clean migration from base to head,
`head -> base -> head` rollback/reapply, append-only protections, owner isolation, backdated rollback,
idempotency, concurrent overspend, watchlists and recorded-history behavior. Earlier fixtures incorrectly
included `public`; that fallback was removed and its legacy disposable migration metadata restored.
Application/user database URLs were not used for integration testing. The audit cluster is stopped at
handoff, not represented as an active service.

The full **synthetic** workflow test exercises adapter ingestion, immutable bars, feature construction,
training, hash-verified prediction, WAIT read contract, technicals/scanner, owned ledger, valuation,
historical risk and immutable NAV capture. Real archives support frozen-model metrics and complete news
coverage calculations. Prior successful live Yahoo/FinBERT receipts remain prior evidence; this audit
did not perform a new live SEC/FRED/Finnhub collection or manufacture missing financial/event outcomes.

## Gate ledger

| Mandatory gate | Status | Evidence or work still required |
|---|---|---|
| Backend syntax/lint/format/types/contracts | Verified in current receipt | Run commands below; regenerate OpenAPI after API changes. |
| USD ledger identities/concurrency/ownership | Verified within tested scope | Decimal replay, isolated PostgreSQL and regression tests; no tax/FX/correction-event claim. |
| Clean migrations and rollback | Verified on fresh standalone PostgreSQL | Explicit 0001–0004 migrations; no create_all. Container DB execution remains unverified. |
| Original source preservation | Hash-checked | Price ZIP/news CSV must match original hashes; no original file rewrite. |
| Resource management | Partial | DuckDB budget capped at 2 GB/2 threads, audit uses 1 GB/1 thread, numerical pools bounded before initialization, heavy CLI/jobs serialized. No OS RSS guarantee/load-test proof. |
| Point-in-time fundamental/macro/news/event coverage | BLOCKED | First releases/fiscal calendars, vintage history, NLP vintage/entity/event truth absent. Proxy timestamps disclosed. |
| Out-of-sample model/baseline acceptance | FAILED | Existing market candidate loses key linear/naive baselines. No accepted financial or enhanced model. |
| Independent policy approval | BLOCKED | No approved valuation/absolute/downside/event evidence integration; output remains WAIT. |
| Market-wide scanner and permanent universe | BLOCKED | Only current watchlist ranking. Membership/delistings/security master missing. |
| Historical NAV and portfolio performance | Partial | Recorded values only, approximate Dietz, conservative XIRR, simple benchmark. Exact flow-time TWR, FX and authoritative backfill absent. |
| Continuous live provider operation | Partial | Scheduler/leases/retries contract-tested; no sustained installed worker or complete score/inference/event chain. SEC contact/FRED/Finnhub keys absent. |
| Stable API for every future screen | Partial | Typed key contracts and OpenAPI available; generic research dictionaries, partial list pagination/filtering and blocked empirical content remain. |
| Authentication/security for public use | FAILED | Local bearer only. OIDC/roles/sessions/TLS/central limits/tenant lifecycle not implemented. |
| Docker build and Compose runtime | NOT EXECUTED | Docker CLI/runtime unavailable. YAML assertions are not a build, migration-container or healthcheck execution. |
| Remote CI and clean deployment | NOT EXECUTED | No configured remote run or deployed service receipt; workflow YAML is not CI execution. |
| Backup/restore and recovery | NOT EXECUTED | Procedure exists; standalone binary set has no pg_dump/pg_restore, and encrypted restore has not been exercised. |
| Model rollout/rollback | Partial | Immutable UUID/hash/review files; no approved active pointer, signed promotion or tested operational rollback. |
| Observability and reliability SLOs | Partial | Job state/static structured logs and readiness exist; no metrics platform, centralized audit trail, alert delivery, load/fault/soak evidence. |
| Data/model redistribution rights | Unresolved | Public availability/pinning does not authorize external display or commercial distribution. |

## Reproduce local checks

```
uv sync --locked
uv run ruff check src tests scripts migrations
uv run ruff format --check src tests scripts migrations
uv run mypy src/equity
uv run python -m compileall -q src tests scripts migrations
uv run equity export-openapi
```

Point `TEST_DATABASE_URL` only at disposable PostgreSQL and run `uv run pytest`. It explicitly skips DB
tests if the variable is absent. Optional cached FinBERT/boosting tests need
`uv sync --locked --extra boosting --extra nlp`. On this Mac, `uv` launches drop the shell's
DYLD_LIBRARY_PATH, so pass the bundled runtime path with uv's `--env-file` option. The final receipt
records the actual invocation; it contains no database password or API token. Direct `.venv/bin/pytest`
with the documented shell environment is another local path. Do not count optional skips as model checks.

To repeat research diagnostics, run `uv run python scripts/audit_models.py` and
`uv run python scripts/audit_coverage.py` serially. The former creates isolated unapproved development
artifacts, never tunes/promotes the frozen final candidate. The latter strictly scans the multi-GB CSV
with spill rather than collecting it. The range probe is a partial external coverage observation, not a
full dataset inspection.

## Remaining acceptance sequence

Acquire missing credentials/evidence, reconcile first releases and permanent security/action history,
predeclare a fresh evaluation protocol, and validate matched modality increments, calibration, uncertainty
and economic policy. Keep WAIT until independent approval. Install Docker, run clean image/Compose/CI
and resource/security checks, exercise encrypted backup restore and model rollback, and complete the
public identity/security/licensing work before any public production claim. Future frontend work can
integrate local APIs but cannot make these acceptance gates disappear.
