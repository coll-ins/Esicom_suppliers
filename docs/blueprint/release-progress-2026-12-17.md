# Steps 45-50 progress record — 2026-12-17

This record covers the live infrastructure work completed on 2026-12-17 and the pre-go-live preparation finished afterwards. It does not include credentials or connection strings.

## Step 45 — Backup and restore drill (part done)

- Neon project: `sparkling-queen-65415199` (`esicom`), primary branch `br-square-brook-bfk6aqth`, PostgreSQL 18, region `aws-us-west-2`.
- Isolated restore test point: `2026-12-17T21:43:43Z` (five minutes before the drill).
- Created read-only branch `br-polished-butterfly-bfv93qw5` from the production branch at that time.
- Restore validation: connection opened in 2.56 s; 72 tables; 44 applied migrations; last ledger migration `0015_payment_voided_at`; matching row counts for users, customers, products, documents, payments, stock movements, audit log, report runs, and accounting periods; ledger journal debit and credit both 0; sample invoice found; owner profile present.
- Deleted the drill branch after validation.
- Still open: scheduled encrypted office-disk copy, media backup, backup-failure alert test, and Neon history-window confirmation (G-19 requires 7 days).

## Step 46 — Deployment state (live)

- Backend: https://esicom-backend.onrender.com — Render service `esicom-backend` (`srv-dbpuv10ae00c73cphfng`), Docker, auto-deploy from `main`. Latest verified commit: `9b4223c`. Health endpoint returns `{"status": "ok"}`. Admin is at `/admin/`.
- Website and dashboard: https://esicomsuppliers-frontend-rgli.vercel.app — Vercel project `esicom_suppliers-frontend-rgli`, root `frontend`, production build includes the dashboard at `/dashboard` and upload page at `/upload`. The live dashboard bundle contains the Opening balances screen.
- No custom domain is used; the free host URLs are the public addresses.
- CORS, public site URL, dashboard URL, and allowed hosts match the Vercel URL above.
- Render env `LEDGER_RUN_DAILY_JOBS` is set to `false` until go-live so empty pre-launch reports do not lock months or fill the archive. Set it back to `true` at Step 49.
- Render service has no persistent disk (the free plan cannot attach one, and the existing Cloudinary key is invalid). Files are stored in PostgreSQL: `ESICOM_DATABASE_STORAGE=true` on Render. Private uploads, report archive files and edited website images go to the `ledger_storedfile` table (migration `0016_storedfile`) and survive redeploys and spin-downs. See `backend/config/storage.py`. Verified live: a test upload was stored in `ledger_storedfile`, survived a Render redeploy (same bytes and hash), and `/media/private/...` stayed 404; the test submission and file row were then deleted.
- Latest migration on Neon: `0017_openingbalance` (applied in deploy `f6ae419`).
- Production data check after deploy `f6ae419`: 1 owner user (`Esther`, active, no temp/UAT users), 23 accounts, 0 journals, 0 opening balances, 0 products, 0 customers, 0 documents, 0 payments, 0 report runs, 0 job runs, 0 stored files. Four old `deploy-check.docx` test uploads marked "Safe to delete" were removed; 4 older file submissions (ids 6-9) remain because they are not clearly test records.
- Live pre-go-live smoke checks: backend health, website, upload page and dashboard all return 200. `GET /api/ledger/opening-balance/` without login returns 403.
- Deployment email fix (`9b4223c`): the GitHub Actions **PostgreSQL backend tests** workflow had failed on every push for over 30 runs. Root causes fixed: opening-balance posting locked a nullable outer join (PostgreSQL rejects `FOR UPDATE` there); the direct `record_sale` path lacked a transaction for `select_for_update`; closing a streaming file response inside a `TestCase` closed the PostgreSQL connection for later tests; and the isolated concurrency test file did not seed the chart of accounts. Both **Backend tests** and **PostgreSQL backend tests** now pass, and Render, Vercel and the live health/site endpoints serve `9b4223c`.

## Pre-go-live cleanup (done)

Removed test records from the production Neon database: 2 documents (test invoice and receipt), 1 payment and allocation, 1 product, 1 walk-in customer, 2 stock movements, 16 audit rows, 4 report runs, 1 locked accounting period (2026-11), 38 job runs, login/password/request test rows, 2026 document sequences, and 4 old deploy-check uploads.

Kept: owner account `Esther <esicomsuppliers@gmail.com>`, 23 chart-of-accounts rows, roles and permissions, business settings, system settings, and the public website content.

## Steps 47-48 — UAT and opening balances preparation (done)

- **Opening balances feature built** (`backend/ledger/opening_balances.py`, model `OpeningBalance`, migration `0017_openingbalance`, API `/api/ledger/opening-balance/` + `preview/` + `approve/` + `post/`, dashboard screen under **Settings → Opening balances**). Owner-only worksheet covers stock quantity and FIFO unit cost, cash, M-Pesa, bank, receivables by customer, other assets and liabilities. Preview shows balanced journal lines. Save draft, type name to approve the exact figures (digest locked), then post once: one opening journal dated at cut-off plus FIFO opening stock layers. Posted figures are locked; product with stock history is refused; staff/admin cannot access it.
- **Tests:** 8 new opening balance tests pass; full backend suite 337 passed with the temporary fast hasher (the one security-config test failed only because of the fast hasher and passed separately with normal settings); dashboard 37 tests, lint and build pass.
- **Browser QA on a scratch SQLite database (owner and staff):** Owner added stock, cash, receivables, assets and liabilities, previewed (total debits = credits = 24,500; equity 22,500), saved, approved and posted journal `ESI-JRN-2027-0001`; stock layers, product cost prices and `controls.reconcile()` matched. Staff had no Settings link, was redirected from `/dashboard/settings`, and the opening-balance API returned 403. Two UI bugs found and fixed: Add row buttons crashed (passed objects instead of row factories), desktop account selects truncated names, and the phone preview table overflowed (now fits 390 px with no horizontal page scroll).
- **UAT checklist updated** in `uat-go-live-handover.md` with live URLs, setup steps, expected results, and the new opening balances flow. The 15 scenarios and acceptance signature still need the owner.
- **Opening balances worksheet template** added at `docs/handover/opening-balances-worksheet.md`; owner must fill it from the physical count and statements, approve the exact figures and cut-off date, then post.

## Dashboard visual refresh and form automation (done)

- Editorial black-and-white theme across the dashboard: warm off-white page, ink black sidebar/buttons/tables, thin rules, sharp corners, and small blue and gold accents (primary action, active menu, key totals, focus ring). Login photo is monochrome.
- Shared components updated (`ui.jsx`, `Layout.jsx`, `index.css`), so all existing screens inherit the new look.
- Form automation: Sell opens with Walk-in customer selected; payment method is remembered across Sell, Payments, Quick Sale and Expenses. Payment form pre-fills the full amount due and follows invoice ticks. Stock take-out fills the reason from the selected type and remembers the delivery note. Expenses use one-tap type buttons that set the category and account; rare fields sit under "More options". Product form hides pack, cost and VAT under "More options". Home has quick-action buttons. Customer phone search pre-fills the phone field when adding a new customer.
- Checked in browser on a scratch SQLite database: login, Home, Sell and Expenses on desktop; Expenses at 390 px phone width. Dashboard lint, 37 tests and build pass.

## Step 50 — Handover documents (ready; sign-off pending)

Delivered in `docs/handover/`:

- `README.md` — handover index and live addresses.
- `user-guide.md` — owner/admin guide.
- `staff-quick-guide.md` — staff and delivery quick guide.
- `customer-delivery-instructions.md` — customer portal and delivery instructions.
- `operating-procedures.md` — POS/tabs/payments/returns, purchasing/FIFO/stock count, branding, accounting/reports/period lock, opening balances, backups/rollback.
- `opening-balances-worksheet.md` — printable cut-off worksheet and approval sheet.

Existing runbooks linked from the index: backup/DR, deployment/rollback/incident, role matrix, gate register, known limitations.

## Remaining owner input (Steps 47-50)

### Step 47 — Owner UAT and acceptance
- Run the 15 scenarios in `uat-go-live-handover.md` as owner/staff/delivery/customer using temporary test data and payment references.
- Check the new **Settings → Opening balances** screen with preview only (do not post UAT figures).
- Record actual result/evidence and sign the owner UAT acceptance line.

### Step 48 — Opening balances (owner data and approval)
- Provide the signed physical stock count with quantity and FIFO unit cost per item.
- Provide cash count, M-Pesa statement balance, bank statement balance at cut-off, unpaid customer invoices by customer, and other assets/liabilities with support.
- Confirm the cut-off date: 2027-01-01 00:00 Africa/Nairobi (or change it with owner instruction), and written approval of the exact figures.
- Before entering: add products with **Starting stock 0** and add customers who owe money.
- In **Settings → Opening balances**: enter figures, preview, save draft, type owner name and approve, then post once. Record the journal number and digest in this record.

### Step 49 — Go-live execution (owner timing)
- Take a final verified backup, approve the release commit, and confirm go-live timing.
- Set `LEDGER_RUN_DAILY_JOBS=true` on Render at go-live.
- Confirm the 10-minute ping or external scheduler is active.
- Owner performs first-day checks and confirms go-live after end-of-day reconciliation.

### Step 50 — Post-go-live review and handover sign-off
- Review the first daily and weekly reports when due.
- Review low-stock, approval, refund, overdue, email and backorder queues.
- Arrange and verify the encrypted office-disk backup copy and run the first scheduled restore test (also closes the rest of Step 45).
- Remove temporary UAT accounts/test records; only the owner account exists today.
- Owner signs the handover line in `uat-go-live-handover.md` and `docs/handover/README.md`.
