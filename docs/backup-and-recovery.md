# Backup and recovery

The backend now has an executed encrypted PostgreSQL restore test. `services/backup.py` uses a pg_dump custom archive with an exported repeatable-read snapshot, validates its archive listing, encrypts with established Fernet authenticated encryption and stores a ciphertext SHA256 receipt plus schema/count/record hashes. Keys and encrypted archives are owner-only and ignored by Git. Original historical data is untouched.

```sh
# Docker CLI and credential helper must be on PATH.
uv run equity backup-database CONTAINER --key-file var/backup-keys/local.key --destination var/backups
uv run equity restore-database CONTAINER ARCHIVE restore_unique_name --key-file var/backup-keys/local.key
```

The configured database URL identifies the source role/database and the host connection used for verification. The container must be that same PostgreSQL server. The helper refuses a plaintext archive over 128 MiB and bounds decryption; it is designed for this local account/portfolio database. It is not a streaming multi-GB disaster-recovery system. Keep the private encryption key separately from backups, provision encrypted offsite copies, and test the operator-managed larger-backup solution before expanding beyond this bound.

Restoration accepts only new `restore_*` database names. CREATE DATABASE fails if the target already exists; the helper has no DROP/overwrite route. Fernet authentication completes before SQL restoration, and pg_restore errors are not echoed into public logs. A failed restore database remains isolated for private inspection. Run Alembic upgrade head on a restored compatible database before service cutover; inspect migration/version checks and reconcile the ledger before changing application configuration.

Executed evidence: `reports/backup-restore-v2.json`, `tests/integration/test_backup.py`. Seven labeled synthetic transactions included deposit, fractional purchase, dividend, split, partial sale/fees, withdrawal and fee. Restoration matched schema 0005, per-table row counts/hashes and full Decimal replay (cash, holdings and valuation). Existing-target rejection and authenticated ciphertext-corruption rejection passed. The existing working database was not overwritten or used as a test fixture.

The measured synthetic exercise took about 1.24 seconds; this is not an RTO guarantee. No scheduled offsite retention, disaster-sized restore, key-loss recovery, whole Data/model archive restoration or production RPO/RTO has been demonstrated. Target a backup cadence and retention policy appropriate to actual ledger update frequency, then measure restore time with realistic volume. Database backups alone do not preserve immutable raw/curated data and trusted model artifacts; retain those manifests/files separately with verified hashes.
