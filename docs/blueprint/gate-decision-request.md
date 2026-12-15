# Gate decision request — owner answers needed

Blueprint Version 3, Step 03. Prepared 2026-12-15 by the builder.

The blueprint forbids the builder from filling a gate with an assumption. Each gate below has a recommended answer that fits the blueprint and the existing repository. Approval must be explicit and in writing. You can approve all recommendations, or give a different answer for any gate.

| Gate | Recommended owner answer |
| --- | --- |
| G-01 | Release 1 portal payment path: (b) customer pays offline, staff records the payment. Portal shows the invoice request and payment instructions. Daraja stays disabled in Release 1. |
| G-02 | Purchase VAT is non-recoverable and added to the inventory cost. No separate input VAT account. Purchases debit Inventory and credit Cash/M-Pesa/Bank. |
| G-03 | Refund journals: (a) paid return -> debit Sales returns (and reverse VAT on the opted-in lines), credit Cash/M-Pesa/Bank when the refund is paid; (b) unpaid return -> debit Sales returns, credit Accounts receivable; (c) customer-caused partial/no refund -> post the owner-approved amount with the same accounts; (d) cancelled prepaid order -> debit Customer deposits, credit Cash/M-Pesa/Bank when refund is paid. Track unpaid refunds as a workflow status; no new refund-payable account. |
| G-04 | Return causes: company fault, transit damage, manufacturing defect, wrong item, customer damage, other. Company fault, transit damage, manufacturing defect and wrong item get a full refund. Customer damage and other are decided by the owner. |
| G-05 | Standard order auto-confirm: 48 hours after the order is marked "out for delivery". Branding jobs never auto-confirm. |
| G-06 | Free delivery areas (Kilimani and Hurlingham) are owner-editable settings. Existing orders keep the fee quoted when placed. |
| G-07 | Discounts are allocated across lines in proportion to line gross before per-line VAT. VAT is calculated on the discounted gross of opted-in lines. Delivery-charge lines carry VAT only when the owner ticks VAT on that line. Lines not opted into VAT have no VAT. |
| G-08 | Default invoice due date is 14 days from the invoice date. Owner can set customer-specific terms or a different due date. An invoice is overdue after its due date. |
| G-09 | Owner-reserved settings: VAT rate and default, staff backdate days, order auto-confirm hours, free delivery areas, account mappings, numbering formats, alert recipients, report schedule, expense categories and role permissions. |
| G-10 | Admin is denied every disputed permission: user/role management, reopening periods, changing credit limits, approving refunds, giving discounts, overriding delivery charges, changing account mappings and exporting audit history. Those stay owner-only. Product selling price stays owner-only. |
| G-11 | Whole-number quantities only. Product unit is a label (piece, pack, ream, box). No fractional quantities and no sub-unit conversion. |
| G-12 | Customer credit terms default to the G-08 due date. Crossing the credit limit sends an alert only; the owner decides whether to block. A customer may have more than one overdue invoice. A blocked customer can get credit again only when the owner unblocks them. |
| G-13 | No over-allocation: a payment may not exceed the invoice balance. Payment must reference an invoice. There is no unallocated-funds workflow in Release 1. |
| G-14 | Two-step authentication is optional per owner/admin user, using an email code. The owner can reset an admin's two-step. The owner recovers their own two-step by email code. |
| G-15 | Owner and admin assign deliveries. Delivery person sees name, phone, address, items and requested date. No photo or signature proof in Release 1. A failed or partial delivery is recorded as a note and the order stays "out for delivery" until the owner reschedules. |
| G-16 | Numbering stays per document type and year, never reused: ESI-INV, ESI-RCP, ESI-QTN, ESI-CN (existing) and new ESI-PUR, ESI-JOB, ESI-ORD, ESI-RET, ESI-JRN. No reset and no branch sharing. |
| G-17 | Go-live date and cut-off: 1 January 2027 at 00:00 Africa/Nairobi. Stock count and balances are cut off at that moment. Owner verifies quantities and costs. (Change this date if needed.) |
| G-18 | Hosting stays on the current stack: Render Docker web service (Oregon), Vercel for website and dashboard, Neon PostgreSQL, Brevo email, Namecheap domain. Total recurring cost stays within USD 12/month with no contract. |
| G-19 | Backups: Neon point-in-time history for 7 days, plus a daily encrypted backup copied to the office 1 TB disk each working day. RPO 24 hours, RTO 4 hours, restore test weekly. Encryption key kept in the owner's password manager and a sealed printed copy in the office. |
| G-20 | Reports in Africa/Nairobi time: daily report at 20:00, weekly summary Sunday at 20:00, monthly report on the 1st at 08:00 and emailed to the owner's Esicom email. Office-disk copy each working day. Failures alert the owner by email. |
| G-21 | Self-signup requires email verification before ordering. Staff may edit customer email with an audit entry. Duplicate email is rejected and the owner resolves it. |
| G-22 | Branding files: PDF, JPG, PNG, WebP and SVG, up to 10 MB each, kept permanently. Customer can download approved design versions only. Only owner/admin can make an internal note or file customer-visible. |
| G-23 | Expense fields: category, account, amount, payment method, reference, date, note. Receipt attachment is optional. Owner and admin may record expenses; staff cannot. Expense categories map to existing accounts 6000, 6100, 6200 and 6900; new accounts need owner approval. |
| G-24 | Owner email is a configured setting. Admin receives no copies. Low-stock alert sends once per threshold crossing (reset when stock rises above the reorder level). Overdue alert is a daily list to the owner only. |
| G-25 | Only the owner may export audit history. Admin cannot export it. |
| G-26 | Opening-balance evidence: signed stock count sheet with unit cost per item, bank and M-Pesa statements, unpaid invoice list by customer, list of other assets and liabilities with support, and written owner approval. |
| G-27 | The tab stays open after an invoice is created; billed items are marked billed. A tab closes only when all its items are billed and all its invoices are paid. New items collected while an earlier invoice is unpaid stay on the same tab. |
| G-28 | The three-day return window is 72 hours from the delivered timestamp, using the calendar clock. Timestamps are stored in UTC and shown in Africa/Nairobi. |
| G-29 | Public website keeps the current approved content: quote-only with no prices, current local photos, the current quote form fields, inbox esicomsuppliers@gmail.com, WhatsApp click-to-chat 254728942669, and the confirmed address. |
| G-30 | Pre-go-live data comes from the current production database. Records before the go-live cut-off stay viewable and read-only and are not journalled. No import from other sources. |
