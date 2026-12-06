# Deployment verification and runbook

Docker Desktop is available and native ARM64 PostgreSQL actually started. Local account/ledger/migration/restore tests run against an isolated PostgreSQL container. The application image build and isolated Compose API/worker/restart checks passed: reports/docker-runtime-v2.json. The API/worker exited cleanly, database/session/ledger state survived restart, duplicate scheduled jobs were prevented, and request correlation/worker heartbeat were observed. Initial empty read-only startup and missing deployed logging were fixed and retested; a structural parse alone was not treated as acceptance.

On this Mac, add `/Applications/Docker.app/Contents/Resources/bin` to PATH so both docker and docker-credential-desktop resolve. Generate the ignored .env privately, configure source keys/contact there, and validate configuration without printing expanded secrets:

```sh
docker compose config --quiet
docker compose build
docker compose up -d db
docker compose --profile tools run --rm migrate
docker compose up -d api
docker compose --profile tools up -d worker
```

PostgreSQL and API ports bind to loopback. No x86 platform emulation is forced. Image digests pin the Python/PostgreSQL bases; uv and GitHub action tags still need an operator supply-chain policy. The API is nonroot, read-only at root/data, with dropped capabilities and no-new-privileges. The worker gets writable data/state, two CPUs and a higher process-memory limit; analytics still use a 2 GB managed budget/two threads and one heavy job. Default worker command now starts the worker, not its help page.

Use `EQUITY_AUTH_MODE=accounts` behind configured HTTPS termination and explicit CORS origins. Bootstrap the first admin with the private-input CLI. Public registration defaults off. Account mode never falls back to the old local token. Do not expose PostgreSQL publicly. Secrets are environment/runtime inputs, not build arguments or image files. The optional NLP/boosting worker runtime must be installed separately before enabling jobs that require it; the default API image omits these extras.

Provider-enabled workers schedule completed-session prices, news under the free quota, daily statement reconciliation/macro/features, weekly current profiles, valuations and review alerts. Candidate predictions require a trusted `var/candidate-selection.json` referencing local frozen artifacts. Optional monthly retraining is explicitly enabled and uses only development data before 2024; it cannot approve a model. No event or article causes uncontrolled training. Failed jobs retain safe categories, retry at schedule cadence and dead-letter after three failures; `equity retry-job NAME` is the trusted operator recovery command. Database advisory and shared-state host leases prevent duplicate scheduled analytics. SIGTERM stops new ticks after the active task finishes.

Validation uses a separate Compose project, loopback ports 55435/58000 and named data/state volumes, with provider calls disabled. It must not reset working database volumes or raw files. After migration and bootstrap, test health, account login/identity, rejected local-token access, role gates, worker job records, graceful stop, restart and persistence. Keep readiness 503 if research data is absent; do not bypass it for a green demo. The final runtime receipt states which of these ran.

TLS/public ingress, offsite backup operations, container vulnerability scanning, realistic load/penetration tests and data/model rights clearance remain deployment acceptance gaps. A successful local image or CI does not establish those controls.
