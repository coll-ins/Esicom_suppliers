# Esicom Suppliers — Full Build Audit (Blueprint Version 3)

Audit date: 2026-12-16  
Repository: `coll-ins/Esicom_suppliers` (`origin`, branch `main`)  
Execution source: Esicom Suppliers Full Step-by-Step Build Blueprint Version 3 (15 December 2026)  
Current code baseline: commit after the autopilot completion pass documented below.

This audit records the full build from Step 00 to the latest completion pass. It distinguishes **complete and verified in this repository** from **owner or live-infrastructure work that cannot be completed from the repository alone**.

## 1. Executive result

| Area | Result | Evidence |
| --- | --- | --- |
| Blueprint Steps 00–44 (code and automated checks) | **DONE** | Registers, migrations, services, API, dashboard pages, tests, docs |
| Report downloads, scheduled report emails and refund-due reminders | **DONE** | `/api/ledger/reports/<id>/download/`, scheduled jobs, focused and full tests |
| Owner UI actions (refunds, stock-event approvals) | **DONE** | Dashboard and Returns refund dialog; Stock pending-approval queue |
| Stock-event type selection | **DONE** | Stock and Product screens now choose internal use, damaged, missing or count difference |
| Branding plain-item picker | **DONE** | Branding production form selects products and quantities from current stock |
| ERD and process-flow diagram | **DONE** | `docs/blueprint/erd.md` (entity diagrams plus seven process flows) |
| Full backend suite | **PASS** | **288 passed, 1 warning, exit 0** in 347.03 s |
| Dashboard lint, tests and build | **PASS** | ESLint clean, **37 passed**, Vite build exit 0 |
| Public website build | **PASS** | `BUILD OK: 21 HTML pages and locally stored photography written` |
| Migration drift and Django check | **PASS** | `No changes detected`; `System check identified no issues (0 silenced)` |
| Steps 45–50 (live operations and owner sign-off) | **NOT EXECUTED** | Runbooks and checklists are ready; they need real hosting, DNS, backups, physical stock count and owner signatures |

## 2. Full history by phase

### Steps 00–04 — Read, preserve and plan
- Read the Version 3 blueprint and created the requirements register, gate register, work log, acceptance test plan and architecture decision record.
- Recorded all 30 owner gates and closed them through `decision-log.md`.
- Confirmed the existing stack and no-cost hosting choices (Django/DRF/PostgreSQL, React/Vite dashboard, static Python website build, Vercel, Render, Neon, Brevo).
- Protected pre-existing branches and working changes.

### Steps 05–12 — Platform, schema, security and accounting foundations
- Added safe environment/secrets handling and KES-only money rules.
- Added the Appendix D schema and migration `0005_blueprint_schema` without deleting existing tables.
- Added immutable records, audit log, idempotency keys, gap-free sequences and protected documents.
- Added authentication, customer accounts, reset codes, optional two-step codes, invitations and database-backed RBAC.
- Added the Appendices A chart of accounts, accounting period lock/reopen controls, central balanced journal posting, reversals and reconciliation.
- Added focused tests for each step, including permission denials and exact journal amounts.

### Steps 13–23 — Catalogue, stock, credit, sales, tabs and payments
- Added product catalogue, owner-only price changes and immutable price history.
- Added suppliers, purchases, FIFO stock layers, concurrent stock protection, negative-stock guards and stock purchase journals.
- Added stock events with approval rules, internal-use/damage/loss journals and audit.
- Added customer credit limits, pay-first rules, credit alerts and blocking.
- Added counter/walk-in sales, one-open-tab enforcement, invoices, discounts, delivery lines, due dates, manual payments, allocations, receipts and VAT line calculations with snapshots.
- Added tests for VAT rounding, FIFO consumption, approvals, backdating limits, payment idempotency and document numbering.

### Steps 24–27 — Portal, orders, delivery and backorders
- Added customer portal accounts, catalogue visibility without stock values, portal order placement and confirmation.
- Added delivery planning, assignment, dispatch, out-for-delivery, delivery confirmation, delivery-person scoping and auto-confirm settings.
- Added backorder detection, supplier buy list, stock reservation for backorders and replenishment handling.
- Added delivery posting once only and customer-boundary tests.

### Steps 28–36 — Deposits, returns, branding and expenses
- Added paid portal-order deposits as a liability, pre-delivery cancellation and owner-only refund recording with idempotent reference checks.
- Added the 3-day return window, return-case creation, inspection, passed-stock restocking to the original FIFO layer, faulty write-off and supplier issues.
- Added credit notes with VAT reversal and refund/credit handling.
- Added branding jobs: design versions, approvals, price lock, meetings, files, costs, deposits, WIP, plain-stock FIFO consumption, delivery COGS, cancellation loss.
- Added owner/admin expenses with account validation and cash/M-Pesa/bank journals.
- Added focused Step 28–36 tests and documentation.

### Steps 37–39 — Reports, KRA exports and owner dashboard
- Added immutable daily, weekly (Sunday–Saturday) and monthly report runs with CSV archive files; monthly generation locks the accounting month.
- Added safe report file download endpoint; rejects missing files and paths outside `MEDIA_ROOT/reports`.
- Added manual KRA sales, VAT and purchases exports as CSV and minimal XLSX from transaction snapshots; optional KRA PINs remain blank when absent.
- Added reconciled owner dashboard: sales, payments, account balances, customer balances, overdue invoices, low stock, refunds due, approvals, returns, supplier issues, backorders and branding queues.
- Added dashboard screens for reports archive/download and KRA exports.

### Steps 40–44 — Emails, interfaces, security and regression checks
- Added internal email helpers for new order, design events, credit-limit alerts, low-stock alerts, refund-due reminders, report-ready emails with CSV attachments and scheduled-job failure alerts.
- Added role-aware dashboard screens and navigation checks.
- Added permission, confidentiality and portal-boundary tests.
- Recorded security checks in `docs/blueprint/security-audit.md`; no credentials are committed.
- Full regression runs, Django checks, migration checks, dashboard tests/lint/build and public website build pass.

### Post-Step-44 completion pass (this autopilot run)
Decisions and work completed without new schema migrations or third-party dependencies:
1. **Report download links** — `GET /api/ledger/reports/<id>/download/` returns the archived CSV as an attachment with `Cache-Control: private, no-store`. The path resolver only accepts regular files under `MEDIA_ROOT/reports`. The Reports Archive table shows the file name, a Download link and an **Emailed** column (`emailed_at` date or "Not emailed").
2. **Report scheduling** — jobs run in Africa/Nairobi through the existing middleware and 10-minute ping, plus `run_daily_jobs`:
   - Daily report at 20:00, saved to the archive.
   - Weekly report on Sunday at 20:00 for the completed Sunday–Saturday week, emailed to owner accounts.
   - Monthly report on the 1st at 08:00 for the previous month; locks that month and emails owner accounts.
   - Sends set `ReportRun.emailed_at` only after success. Failures alert the owner and retry on later requests. If no request arrives at the exact minute, the next request catches up the most recent due period.
3. **Refund-due reminders** — emails the owner once per pending cancellation per local day, showing the 24-hour deadline and marking overdue reminders. Reminders stop after `record_refund` marks the refund paid. Owner accounts plus the `LEDGER_OWNER_EMAIL` fallback receive alerts; admin/staff do not.
4. **Owner refund UI** — Dashboard and Returns page show the refund queue with deadline/overdue status and an owner-only "Record refund" dialog (amount, method, reference). The decision uses the existing owner-only `refund.approve` permission.
5. **Pending approvals UI** — Stock page shows owner-only pending staff stock events with product, kind, quantity, requester, note, optional decision reason, Approve and Reject actions.
6. **Stock-event type selection** — "Take out" on Stock and Product screens now offers Internal use (business), Internal use (personal), Damaged, Missing and Count difference, and calls `/api/ledger/stock-events/`. Staff entries wait for owner approval; owner/admin entries post immediately.
7. **Branding plain-item picker** — Start production on a Branding job now lets the user add one or more active products with quantities. It validates stock, sends them to `/branding-jobs/<id>/production/`, consumes FIFO into WIP, and reports errors clearly.
8. **ERD and audit** — `docs/blueprint/erd.md` now contains the full entity diagrams plus seven process flows. This file records the complete audit.

## 3. Current system map

- **Backend (`backend/ledger`)**: Django models, protected/immutable records, RBAC, authentication, accounting/journal, FIFO stock, order/delivery, returns/refunds, branding, expenses, reports, KRA exports, dashboard, email helpers, scheduled jobs.
- **API**: `/api/ledger/` dashboard endpoints; public `/api/quote/`, upload, site-content and health endpoints.
- **Dashboard (`dashboard/`)**: React/Vite staff screens for sales, tabs, stock, buying, documents, payments, customers, returns, branding, expenses, reports/archive/KRA, approvals, settings, audit and leads. Role controls use the permissions returned by `/auth/me/`; the server enforces all permissions.
- **Public website (`frontend/`)**: dependency-free Python build for the page set, upload page, CMS content and quote forms.
- **Jobs/email**: middleware triggers daily reminders and scheduled report/refund jobs; `.github/workflows/daily-ping.yml` keeps the backend awake and triggers jobs; Brevo/Gmail/console email backends are supported.
- **Deployment**: Render Docker backend, persistent disk for media/reports, Neon PostgreSQL, Vercel website and dashboard. See README and deployment runbook.

## 4. Final verification evidence

| Check | Result |
| --- | --- |
| Full backend pytest (`pytest -q`, `config.settings_test`) | **288 passed, 1 warning, exit 0** — 347.03 s. Warning is the existing WeasyPrint HarfBuzz deprecation notice. |
| Focused scheduling and reports tests | 37 passed in earlier focused run; full suite includes all new tests |
| Dashboard `npm run lint` | Clean, exit 0 |
| Dashboard `npm test` | **37 passed**, exit 0 |
| Dashboard `npm run build` | Vite build succeeded, exit 0 (font URL warnings are existing non-fatal warnings) |
| Public website `python frontend/build.py` | `BUILD OK: 21 HTML pages and locally stored photography written`, exit 0 |
| Django check | `System check identified no issues (0 silenced)` |
| Migration drift | `No changes detected` |
| Ruff on changed backend files | `All checks passed!` |
| Secret pattern scan | No credential assignments found; secrets stay in environment variables |

## 5. Decisions made during the autopilot pass (reasoned, no owner input needed)

| Decision | Reason |
| --- | --- |
| Use existing request-triggered job system plus `run_daily_jobs` | Blueprint ADR-005 keeps the existing low-cost scheduler; no new service or secret is needed. |
| Weekly report on Sunday 20:00 covers the Sunday–Saturday week that just ended | A weekly summary cannot include future days; this matches the locked Sunday–Saturday period. |
| Monthly report on the 1st at 08:00 covers the previous month | The report is a monthly close document and locks the closed month. |
| Send report and refund alerts to owner accounts plus `LEDGER_OWNER_EMAIL` fallback | G-20/G-24 owner-email rules; admin/staff do not receive owner-only alerts. |
| Catch up the most recent missed schedule on the next request | Prevents gaps when Render sleeps while keeping misses bounded and predictable. |
| Use existing APIs for refunds, approvals and stock events | No schema change or duplicate workflow was needed; backend permissions and journals stay the single source of truth. |
| Offer stock-event kinds on "Take out" instead of only business internal use | Meets Step 17 rules for staff and owner/admin entries in the UI. |
| Add plain-item selection to branding production start | Step 35 requires plain stock to leave FIFO into WIP; this completes the screen without a new API. |

## 6. What remains for the owner and live infrastructure (Steps 45–50)

These are **not claimed as done** because they require real external systems, business data or signatures:
1. **Step 45 — Backup and DR drill**: configure encrypted Neon/PostgreSQL and media backups, execute an isolated restore drill, record RTO/RPO, checksum and operator initials; arrange the encrypted office-disk copy.
2. **Step 46 — Staging rehearsal**: deploy the approved commit to staging hosting, configure DNS/HTTPS/SPF/DKIM, run smoke tests, dependency scan and penetration-style checks.
3. **Step 47 — Owner UAT**: execute the 15 scenarios in `uat-go-live-handover.md` and sign acceptance.
4. **Step 48 — Opening balances**: confirm cut-off date, physical stock count and FIFO costs, cash/M-Pesa/bank balances and receivables; post only the approved opening journal.
5. **Step 49 — Production go-live**: deploy the approved commit, verify settings/roles/opening balances/schedule, monitor first-day logs, emails, payments, stock and journals, and reconcile end of day.
6. **Step 50 — Handover**: review first reports, verify the first scheduled restore test, remove temporary accounts and sign the handover.

Runbooks, the opening balances feature (Settings → Opening balances) and sign-off spaces are ready in:
- `docs/blueprint/backup-dr-runbook.md`
- `docs/blueprint/deployment-runbook.md`
- `docs/blueprint/uat-go-live-handover.md`
- `docs/handover/README.md` (owner/admin guide, staff quick guide, customer/delivery instructions, operating procedures, opening balances worksheet)
- `docs/blueprint/release-progress-2026-12-17.md` (live state and owner input still needed)

## 7. Limits and deferred scope

See `docs/blueprint/known-limitations.md`. Release 1 excludes Daraja/STK push, automated WhatsApp sending, automated eTIMS submission and a 3D design studio. Scheduled jobs depend on requests reaching the backend; exact-minute execution needs an external scheduler. Live scans, domain authentication and office-disk automation require real infrastructure.

## 8. Handover index

- Requirements: `docs/blueprint/requirements-register.md`
- Gates and decisions: `docs/blueprint/gate-register.md`, `docs/blueprint/decision-log.md`
- Architecture: `docs/blueprint/architecture.md`
- ERD and flows: `docs/blueprint/erd.md`
- Test plan: `docs/blueprint/test-plan.md`
- Security audit: `docs/blueprint/security-audit.md`
- Step details: `docs/blueprint/step*.md`
- Work log: `docs/blueprint/work-log.md`
- Runbooks: `backup-dr-runbook.md`, `deployment-runbook.md`, `uat-go-live-handover.md`
- Known limitations: `docs/blueprint/known-limitations.md`
