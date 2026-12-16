# Step 45 — Encrypted backups and disaster-recovery runbook

> Operational runbook. Backup provider setup, encryption keys and restore drills must be executed on the real infrastructure (G-18, G-19, G-20).

## What must be backed up
- PostgreSQL database (managed Neon/Postgres). Use the provider's encrypted automated backups plus a scheduled `pg_dump`.
- Private media files: uploads, branding files, expense receipts, report archive (`media/reports/`).
- Environment configuration references only; never plaintext secrets.

## Encryption and retention
- Encryption at rest and in transit; key stored in the secret manager with a documented recovery holder.
- Retention, RPO, RTO and restore-test frequency follow G-19 (record the approved values in `docs/blueprint/decision-log.md`).
- Working-day copy to the office 1 TB disk; copy must be encrypted before it leaves the server.

## Restore procedure (drill)
1. Provision an isolated restore database and media directory.
2. Restore the latest encrypted backup and decrypt with the recovery key.
3. Run `python manage.py migrate --check` and `python manage.py check`.
4. Run integrity checks: trial balance equals zero (`ledger.controls.reconcile()`), stock balances equal FIFO layers (`StockBalance` vs layers), sample journal and invoice lookups, report archive files present.
5. Run the application smoke tests (login, dashboard, POS, payment, report view).
6. Record: backup timestamp, artifact size/checksum, restore duration (RTO), data loss window (RPO), reconcile output, operator initials.
7. Confirm the office-disk copy can be restored independently and that key recovery is documented.

## Failure alerts
- Backup job failure or missed office copy raises an alert to the responsible person (email/monitoring). Verify the alert path during setup.
