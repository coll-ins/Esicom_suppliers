# Steps 47, 48 and 50 — UAT, opening balances, go-live and handover

> These steps are owner-led and need the real business data and sign-off. This file is the checklist to execute and sign. Guides are in `docs/handover/`.

## Live addresses

- Website: https://esicomsuppliers-frontend-rgli.vercel.app
- Dashboard: https://esicomsuppliers-frontend-rgli.vercel.app/dashboard
- Upload page: https://esicomsuppliers-frontend-rgli.vercel.app/upload
- Backend health: https://esicom-backend.onrender.com/api/health/

## Step 47 — Owner-led UAT scenarios

### Before you start

1. Sign in as owner. Create temporary test users for the roles you want to test under **Settings → Staff** (staff and delivery; use names starting with `UAT`). A customer portal account can be created from the website with a test email.
2. Use test products, suppliers, customers and non-production payment references. A product with starting stock automatically creates opening stock; add a second product with starting stock 0 for testing the opening balance preview.
3. Record test evidence (screen name, reference numbers, date). Remove temporary test data/accounts after UAT (Step 50) before opening balances are posted.

For each scenario record expected result, actual result, evidence and owner initials.

| # | Role | Scenario | Expected result | Actual result / evidence | Owner initials |
| --- | --- | --- | --- | --- | --- |
| 1 | Owner | Add product, change selling price, see cost price in reports. | Product saved; price history kept; cost visible only to owner; report shows updated price. | | |
| 2 | Staff | Counter sale, take payment, print/email receipt; staff cannot see cost or supplier data. | Sale, stock and journal post once; receipt prints/emails; cost and supplier screens hidden. | | |
| 3 | Staff | Open a customer tab, add lines, bill and close the tab. | Lines stay on open tab; billing creates invoice; tab closes after payment. | | |
| 4 | Owner | Purchase from a supplier, receive stock FIFO layers, record supplier VAT. | Purchase, FIFO layer and journal post; supplier VAT recorded. | | |
| 5 | Owner | Internal use and damaged stock; staff request waits for owner approval. | Staff request shows pending; owner approval posts stock and journal once. | | |
| 6 | Staff | Create return within 3 days, inspect passed and faulty goods, supplier issue created. | Return recorded; passed/faulty inspection saved; supplier issue can be opened. | | |
| 7 | Owner | Cancel paid order before delivery, record refund with reference. | Cancellation and refund recorded with reference; stock and ledger corrected. | | |
| 8 | Owner | Place portal order with backorder need, receive stock, deliver, sale and COGS post once. | Backorder tracked; delivery posts revenue and FIFO cost once. | | |
| 9 | Staff | Branding request, design versions, approval locks price, production consumes stock, delivery posts revenue and COGS. | Design versions kept; price locked after approval; production and delivery post once. | | |
| 10 | Owner | Record expense (rent/transport), confirm staff denied. | Expense posts journal; staff role cannot record expenses. | | |
| 11 | Owner | Daily/weekly/monthly report generation, month lock, correction links to original, KRA exports open in Excel. | Reports generated (including with database storage); month locks; correction linked; Excel files open. | | |
| 12 | Owner | Dashboard reconciles to ledger; alerts show low stock, refunds due, approvals, backorders. | Dashboard figures match ledger; alerts show open items. | | |
| 13 | Delivery | Delivery person sees only assigned deliveries and marks Delivered. | Only assigned deliveries visible; mark Delivered works. | | |
| 14 | Customer | Portal shows own profile, catalogue (no stock), orders, invoices and receipts only. | Own data visible; no stock counts or other customers' data. | | |
| 15 | Owner | Opening balance preview and owner approval of exact figures and cut-off date. | **Settings → Opening balances** preview balances; save draft; owner name approves; cut-off date correct; posting is not done with UAT figures. | | |

Owner UAT acceptance: ____________________  Date: ____________

## Step 48 — Go-live preparation and opening balances

1. Confirm cut-off date/time and G-17/G-26/G-30 decisions. Agreed: **2027-01-01 00:00 Africa/Nairobi**.
2. Complete `docs/handover/opening-balances-worksheet.md`: physical stock count with quantity and FIFO cost per item, reconciled to count sheets.
3. Reconcile cash, M-Pesa and bank balances to statements.
4. Prepare unpaid invoices and opening receivables by customer.
5. In the dashboard, add products with **Starting stock 0** and add customers who owe money.
6. Open **Settings → Opening balances**. Enter the approved worksheet figures. Click **Preview opening journal** and check the totals and lines.
7. Click **Save draft**. Owner types their name and clicks **Approve exact figures**.
8. Owner clicks **Post opening balances** and confirms. Only the approved opening journal posts (stock Dr 1200, cash/M-Pesa/bank Dr 1000/1010/1020, receivables Dr 1100, other assets Dr; liabilities Cr; Cr 3100 Opening balance equity for the balance).
9. Verify stock on-hand matches the count and the ledger balances. Record the journal number, digest and approval in `release-progress-2026-12-17.md`.
10. Keep pre-go-live records read-only and non-journalled. Do not import pre-go-live activity as new journals.

Owner approval of exact figures and date: ____________________  Date: ____________

## Step 49 — Production go-live and first-day controls

- Final verified backup, deploy the approved commit, run migrations, run smoke tests with no fake sales or payments.
- Verify owner account, roles, settings, stock opening balances and report schedule.
- Set Render environment `LEDGER_RUN_DAILY_JOBS=true` at go-live (it is `false` before go-live to avoid empty reports).
- Keep the 10-minute ping active so daily jobs run, or schedule `python manage.py run_daily_jobs`.
- Monitor logs, email queue, scheduler, payments, stock movements and journals through the first business day.
- Reconcile end-of-day cash/M-Pesa/bank, sales, receivables and stock. Owner confirms go-live.

Owner go-live confirmation: ____________________  Date: ____________

## Step 50 — Post-go-live review and handover

- Review first daily report and first weekly report when due.
- Review low-stock, approval, refund, overdue, email and backorder queues.
- Verify office backup copy and perform the first scheduled restore test.
- Remove temporary development/test accounts (UAT users and test customers/products); review the access list.
- Deliver the handover pack in `docs/handover/README.md`: owner/admin guide, staff quick guide, customer/delivery instructions, operating procedures, backup/DR runbook, deployment/rollback/incident runbook, access/role matrix and gate register, known-limitations register.
- Record deferred future scope separately: Daraja/STK push, WhatsApp notifications, 3D design studio.
- Owner handover sign-off: ____________________  Date: ____________
