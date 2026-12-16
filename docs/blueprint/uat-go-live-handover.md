# Steps 47, 48 and 50 — UAT, opening balances, go-live and handover

> These steps are owner-led and need the real business data and sign-off. This file is the checklist to execute and sign.

## Step 47 — Owner-led UAT scenarios
Use test products, suppliers, customers and non-production payment references. For each scenario record expected result, actual result, evidence and owner initials.

| # | Role | Scenario |
| --- | --- | --- |
| 1 | Owner | Add product, change selling price, see cost price in reports. |
| 2 | Staff | Counter sale, take payment, print/email receipt; staff cannot see cost or supplier data. |
| 3 | Staff | Open a customer tab, add lines, bill and close the tab. |
| 4 | Owner | Purchase from a supplier, receive stock FIFO layers, record supplier VAT. |
| 5 | Owner | Internal use and damaged stock; staff request waits for owner approval. |
| 6 | Staff | Create return within 3 days, inspect passed and faulty goods, supplier issue created. |
| 7 | Owner | Cancel paid order before delivery, record refund with reference. |
| 8 | Owner | Place portal order with backorder need, receive stock, deliver, sale and COGS post once. |
| 9 | Staff | Branding request, design versions, approval locks price, production consumes stock, delivery posts revenue and COGS. |
| 10 | Owner | Record expense (rent/transport), confirm staff denied. |
| 11 | Owner | Daily/weekly/monthly report generation, month lock, correction links to original, KRA exports open in Excel. |
| 12 | Owner | Dashboard reconciles to ledger; alerts show low stock, refunds due, approvals, backorders. |
| 13 | Delivery | Delivery person sees only assigned deliveries and marks Delivered. |
| 14 | Customer | Portal shows own profile, catalogue (no stock), orders, invoices and receipts only. |
| 15 | Owner | Opening balance preview and owner approval of exact figures and cut-off date. |

Owner UAT acceptance: ____________________  Date: ____________

## Step 48 — Go-live preparation and opening balances
1. Confirm cut-off date/time and G-17/G-26/G-30 decisions.
2. Physical stock count with quantity and FIFO cost per item; reconcile to count sheets.
3. Reconcile cash, M-Pesa and bank balances to statements.
4. Prepare unpaid invoices and opening receivables by customer.
5. Load opening balances with the approved opening journal only (e.g. stock Dr 1200 / Cr 3100 Opening balance equity, cash/bank Dr / Cr 3100, receivables Dr 1100 / Cr 3100). Do not import pre-go-live activity as new journals.
6. Keep the pre-go-live archive read-only and explicitly non-journalled.
7. Owner approves the exact opening figures and date before posting.

## Step 49 — Production go-live and first-day controls
- Final verified backup, deploy the approved commit, run migrations, run smoke tests with no fake sales or payments.
- Verify owner account, roles, settings, stock opening balances and report schedule.
- Monitor logs, email queue, scheduler, payments, stock movements and journals through the first business day.
- Reconcile end-of-day cash/M-Pesa/bank, sales, receivables and stock. Owner confirms go-live.

## Step 50 — Post-go-live review and handover
- Review first daily report and first weekly report when due.
- Review low-stock, approval, refund, overdue, email and backorder queues.
- Verify office backup copy and perform the first scheduled restore test.
- Remove temporary development/test accounts; review the access list.
- Deliver: admin/user guide, staff quick guide, customer/delivery instructions, POS/tabs/payments/returns procedure, purchasing/FIFO/stock-count procedure, branding procedure, accounting/report/period-lock procedure, backup/DR runbook, deployment/rollback/incident runbook, access/role matrix and gate register, known-limitations register.
- Record deferred future scope separately: Daraja/STK push, WhatsApp notifications, 3D design studio.
- Owner handover sign-off: ____________________  Date: ____________
