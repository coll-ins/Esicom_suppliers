# Esicom Suppliers — owner and admin guide

## 1. Sign in

1. Open the dashboard: https://esicomsuppliers-frontend-rgli.vercel.app/dashboard
2. Sign in with your owner email and password.
3. The first request after the Render free service has slept can take up to one minute.

The owner sees every screen. Admin users see the same day-to-day screens but not
owner-only Settings or Owner approval actions. Staff only see counter screens.
Delivery persons only see deliveries assigned to them.

## 2. Settings (owner only)

Open **Settings** in the left menu.

- **Business details:** KRA PIN, M-Pesa paybill/till, bank details. Empty fields are not printed on documents.
- **Money rules:** VAT %, payment terms and quotation validity days.
- **What staff may do:** allow or block staff voiding and staff VAT-exempt changes.
- **Opening balances:** the Step 48 worksheet. See section 6 below.
- **Staff:** add staff/admin users, reset passwords or two-step login, block access.
- **My account:** change your own password and two-step login.

## 3. Daily owner checks

1. Open **Home** and **Dashboard** to see sales, cash, M-Pesa, bank, stock alerts, refunds due, approvals and backorders.
2. Review **Documents** and **Payments** for the day.
3. Check **Stock** and **Buy list** for low stock.
4. Check **Expense**, **Returns** and **Branding** for items waiting for owner approval or action.
5. Approve or reject requests: internal use, damaged stock, credit limits, returns/refunds and price changes as your role allows.

## 4. Products, suppliers and stock

- Add products under **Stock** with selling price, cost price, unit and reorder level.
- For go-live opening stock, add the product with **Starting stock 0**, then enter the real count and unit cost in **Settings → Opening balances**.
- Record supplier purchases under **Buy list / Receive stock** with unit cost and supplier VAT. Stock is consumed oldest cost first (FIFO).
- Use **Take out** for internal use or damaged stock. Staff requests wait for owner approval.
- Do not edit old issued documents. Use void, credit note, return or reversal instead.

## 5. Selling, tabs, payments and returns

See `operating-procedures.md` for the full procedure. Short version:

- **Record a sale** for a counter sale or credit invoice. Take payment and print or email the receipt.
- **Customers → Tab** for open customer tabs. Add lines, then bill and close the tab.
- **Payments** records customer payments against invoices or tabs.
- **Returns** within 3 days: inspect passed and faulty goods, then create the supplier issue when needed.

## 6. Opening balances (Step 48, owner only)

Do this once before real trading starts.

1. In **Stock**, add every product you will sell with **Starting stock 0**. In **Customers**, add customers who owe money.
2. Open **Settings → Opening balances**. The agreed cut-off is **2027-01-01 00:00 Africa/Nairobi** unless the owner changes it there.
3. Enter:
   - stock: product, physical count quantity and FIFO unit cost;
   - cash in hand, M-Pesa balance and bank balance;
   - unpaid customer invoices by customer;
   - other assets and liabilities with their account and a short description.
4. Click **Preview opening journal**. Check the totals and every journal line. Debits must equal credits.
5. Click **Save draft**. Type your name and click **Approve exact figures**.
6. Click **Post opening balances** and confirm. This posts one opening journal and sets starting stock. It is locked after posting.

If you change the figures after approval, the draft opens again and you must approve again. A product that already has stock records cannot be used for opening stock.

## 7. Reports and period lock

- **Reports** generates daily, weekly and monthly reports, plus KRA sales, VAT and purchases exports.
- Daily report covers 20:00 to 20:00. Weekly report covers Sunday to Saturday and is generated Sunday at 20:00. Monthly report covers the previous month and is generated on the 1st at 08:00.
- Generating a monthly report locks that month. Reopen a locked month only with a reason; the action is audited.
- Corrections create a corrected report linked to the original. The report archive is kept in the database storage and survives redeploys.
- Reports are emailed to owner accounts when the daily job runs.

## 8. File uploads and database storage

- Customer uploads and report files are stored in the PostgreSQL database (`ledger_storedfile`) because the Render free plan has no persistent disk. They survive restarts and redeploys.
- Private uploads are listed under **File uploads**. Customers receive a reference like `ES-F12`.
- Private files are not public. Staff downloads need a signed-in dashboard user.

## 9. Security and audit

- Use a strong password and enable two-step login for owner/admin accounts under **My account**.
- Sessions expire and repeated failed logins are limited.
- Owner can view the **Audit log** for logins, edits, approvals, payments, voids and journals.
- Remove temporary UAT accounts at handover.

## 10. Backups and recovery

- Neon keeps the managed database history. Follow `backup-dr-runbook.md` for the scheduled dump, encrypted office-disk copy and restore test.
- Report problems with the commit, time, screen and what you saw. Follow `deployment-runbook.md` for rollback and incident steps. Never delete journal entries or paid documents; correct them with reversals or credit notes.
