# Esicom Suppliers — operating procedures

## 1. Counter sales, tabs and payments

1. **Counter sale:** Record a sale. Add products and quantities. Take payment by cash, M-Pesa or bank. Save and print or email the receipt. Cash sales post revenue and FIFO cost of goods at once.
2. **Credit invoice:** Choose the customer, confirm the price and terms, save the invoice. The due date uses the customer or business payment terms. Stock leaves FIFO at invoice time.
3. **Customer tab:** Open or find the customer tab. Add lines during the visit. Bill the tab to an invoice, then record payment and close the tab. Only one open tab per customer.
4. **Payments:** Record payment against a specific invoice or customer account. Use the real M-Pesa/bank reference. If a payment was entered by mistake, void it with a reason instead of editing it.
5. **Voids and credit notes:** Issued documents are never edited or deleted. Void an unpaid or wrong document before delivery; for a delivered/paid sale use a credit note or return. Every reversal needs a reason and is audited.
6. **Refunds:** A paid order cancelled before delivery gets a refund record with method and reference. Refunds above the limit wait for owner approval.
7. **End of day:** Compare cash in hand, M-Pesa and bank against the day's payments and expenses. Report any difference to the owner.

## 2. Purchasing, FIFO and stock count

1. **Suppliers:** Add supplier name, phone and KRA PIN when available.
2. **Purchases:** Record supplier invoice with lines (product, quantity, unit cost, supplier VAT). Receiving posts stock layers at that unit cost and posts the purchase journal.
3. **FIFO:** Sales and stock take-out consume the oldest layer first. Do not type a cost on a sale; the system takes FIFO cost.
4. **Take out:** Use **Stock → Take out** for internal use or damaged stock. Staff requests wait for owner approval. Posting uses an inventory loss or internal-use account as set in the flow.
5. **Stock count (go-live):** Count every item physically. Record item, quantity and FIFO unit cost on `opening-balances-worksheet.md`. Reconcile to count sheets and get owner sign-off before entering **Settings → Opening balances**.
6. **Stock count (ongoing):** Count by product. Compare to **Stock** on-hand. Adjust only through an approved stock event or stock take; never edit stock rows directly.
7. **Low stock:** Check **Buy list** and low-stock alerts. Reorder level is set per product.

## 3. Branding jobs

1. Owner or staff creates a branding job with customer, design details and required date.
2. Design versions are recorded with front/back description, text and optional logo file. Files are stored privately and survive redeploys.
3. Customer approval of a design locks the price. Further changes need owner action.
4. Deposits are recorded as customer deposits until delivery posts revenue and FIFO cost of goods.
5. Production consumes stock from FIFO into work in progress.
6. Delivery posts revenue and cost of goods once. Cancel with owner approval and reason; do not delete the job.

## 4. Accounting, reports and period lock

1. **Chart of accounts:** Fixed list from the blueprint (1000 Cash, 1010 M-Pesa, 1020 Bank, 1100 Receivables, 1200 Inventory, 1900 Other assets, 2000 VAT payable, 2100 Customer deposits, 2900 Other liabilities, 3100 Opening balance equity, 4000 Sales, 5000 COGS, expenses 6000-6900).
2. **Journals:** Every money event posts a balanced journal. Never edit a posted journal; reverse or correct it with a reason.
3. **Opening journal:** Only the owner-approved opening balances feature posts to 3100 Opening balance equity at cut-off. Pre-go-live records stay read-only and are not journalled.
4. **Reports:** Generate daily, weekly or monthly reports from **Reports**. Monthly generation locks that month. Corrections create a corrected report linked to the original report run. KRA sales, VAT and purchases exports open in Excel.
5. **Report archive:** Saved in PostgreSQL storage (`ledger_storedfile`) under `reports/...`; survives redeploys. Staff download needs login.
6. **Daily jobs:** Daily report at 20:00, weekly on Sunday at 20:00 for the ending week, monthly on the 1st at 08:00 for the previous month (Africa/Nairobi). Set `LEDGER_RUN_DAILY_JOBS=true` on Render at go-live. Jobs run when a request reaches the backend; keep the 10-minute ping active.
7. **Period reopen:** Owner may reopen a locked month with a written reason. The reopen is audited. Re-lock after the correction.
8. **Trial balance:** The dashboard and reconciliation checks show that debits equal credits. Investigate any imbalance immediately.

## 5. Opening balances at go-live (Step 48)

1. Confirm cut-off: **2027-01-01 00:00 Africa/Nairobi** (G-17). Confirm supporting documents (G-26): signed stock count sheet with unit cost, bank and M-Pesa statements, unpaid invoice list by customer, other assets/liabilities support and written owner approval.
2. In **Stock**, create products with **Starting stock 0**. In **Customers**, create customers who owe money.
3. In **Settings → Opening balances**, enter stock, cash, M-Pesa, bank, receivables, other assets and liabilities.
4. Preview. Check totals, equity and that debits equal credits.
5. Save draft. Owner types their name and clicks **Approve exact figures**.
6. Owner clicks **Post opening balances** and confirms. The screen shows the journal number and locked status.
7. Verify stock on-hand and dashboard/ledger reconcile.
8. Record the approved sheet, preview totals, journal number, date and owner initials in the release record.

If opening balances were approved by mistake before posting, save the corrected draft; approval clears and must be repeated. After posting, corrections need a reversal journal approved by the owner; never edit the posted opening journal.

## 6. Backups, rollback and incidents

- Before go-live and before risky changes, take a verified backup per `docs/blueprint/backup-dr-runbook.md`.
- Deploy by pushing to `main`; Render builds and runs migrations, Vercel builds the website/dashboard.
- Roll back the app image or Vercel deployment without deleting financial data. Never reverse a migration after real transactions start; fix with a forward migration or reversal journal.
- For payment, stock, journal or email incidents, record time, user, document/reference and evidence, contain the issue (void/correct), then reconcile. Report to the owner the same day.
