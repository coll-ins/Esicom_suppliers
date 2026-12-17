# Steps 45-50 progress record — 2026-12-17

This record covers the live infrastructure work completed on 2026-12-17. It does not include credentials or connection strings.

## Step 45 — Backup and restore drill (part done)

- Neon project: `sparkling-queen-65415199` (`esicom`), primary branch `br-square-brook-bfk6aqth`, PostgreSQL 18, region `aws-us-west-2`.
- Isolated restore test point: `2026-12-17T21:43:43Z` (five minutes before the drill).
- Created read-only branch `br-polished-butterfly-bfv93qw5` from the production branch at that time.
- Restore validation: connection opened in 2.56 s; 72 tables; 44 applied migrations; last ledger migration `0015_payment_voided_at`; matching row counts for users, customers, products, documents, payments, stock movements, audit log, report runs, and accounting periods; ledger journal debit and credit both 0; sample invoice found; owner profile present.
- Deleted the drill branch after validation.
- Still open: scheduled encrypted office-disk copy, media backup, backup-failure alert test, and Neon history-window confirmation (G-19 requires 7 days).

## Step 46 — Deployment state (live)

- Backend: https://esicom-backend.onrender.com — Render service `esicom-backend` (`srv-dbpuv10ae00c73cphfng`), Docker, auto-deploy from `main`, commit `eff303e`. Health endpoint returns `{"status": "ok"}`. Admin is at `/admin/`.
- Website and dashboard: https://esicomsuppliers-frontend-rgli.vercel.app — Vercel project `esicom_suppliers-frontend-rgli`, root `frontend`, production deployment of commit `eff303e`. Dashboard is at `/dashboard`, upload page at `/upload`.
- No custom domain is used; the free host URLs are the public addresses.
- CORS, public site URL, dashboard URL, and allowed hosts match the Vercel URL above.
- Render env `LEDGER_RUN_DAILY_JOBS` is set to `false` until go-live so empty pre-launch reports do not lock months or fill the archive. Set it back to `true` at Step 49.
- Render service has no persistent disk (the free plan cannot attach one, and the existing Cloudinary key is invalid). Files are now stored in PostgreSQL: set `ESICOM_DATABASE_STORAGE=true` on Render. Private uploads, report archive files and edited website images go to the `ledger_storedfile` table (migration `0016_storedfile`) and survive redeploys and spin-downs. See `backend/config/storage.py`. Verified on the live service: a test upload was stored in `ledger_storedfile`, survived a Render redeploy (same bytes and hash), and `/media/private/...` stayed 404; the test submission and file row were then deleted.

## Pre-go-live cleanup (done)

Removed test records from the production Neon database: 2 documents (test invoice and receipt), 1 payment and allocation, 1 product, 1 walk-in customer, 2 stock movements, 16 audit rows, 4 report runs, 1 locked accounting period (2026-11), 38 job runs, login/password/request test rows, and 2026 document sequences.

Kept: owner account `Esther <esicomsuppliers@gmail.com>`, 23 chart-of-accounts rows, roles and permissions, business settings, system settings, and the public website content.

## Steps 47-50 — Still open (owner-led)

- Step 47: owner runs the 15 UAT scenarios in `uat-go-live-handover.md` and signs.
- Step 48: owner provides the physical stock count (item, quantity, FIFO cost), cash, M-Pesa, bank, and unpaid invoice balances as of 2027-01-01 00:00 Africa/Nairobi; then post the approved opening journal only.
- Step 49: enable daily jobs, run production smoke checks without fake transactions, and monitor the first day.
- Step 50: first reports review, first restore-drill check, temporary account removal, and owner handover sign-off.
