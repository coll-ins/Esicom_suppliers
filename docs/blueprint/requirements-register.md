# Requirements register — Blueprint Version 3

Source: Esicom Suppliers Full Step-by-Step Build Blueprint, Version 3 (15 December 2026).
Recorded by: Builder, Step 00. Date: 2026-12-15.
Version status: Version 3 replaces Version 2 as the execution source of truth. The Version 3 revision log marks Version 1 and Version 2 as superseded. Version 2 locked business rules are carried forward in Version 3, Part 2.

Columns:
- ID: stable requirement ID.
- Rule: locked rule, summarised without changing its meaning. The blueprint text is the authority.
- Steps: implementation step(s) that deliver the rule.
- Verification: automated test, manual check, or evidence required.
- Gate: owner gate that blocks the rule, where applicable.

## Part 1 — Execution contract and change control

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-1.3-01 | Execute steps in order, one at a time, with second-pass review and recorded evidence before "DONE". | All (00–50) | Work log entries, commit per DONE step | — |
| R-1.5-01 | Confirm repo root, branch, remotes and working tree before edits. Preserve uncommitted work. Never force-push, reset or stash-drop user work. | 00, 01, all | Pre-flight record in work log | — |
| R-1.5-02 | Use a feature branch. Never commit directly to the protected production branch. | All | Branch record | — |
| R-1.5-03 | Keep secrets out of source, screenshots, logs, commits and fixtures. | 05, 43 | Secret scan | — |
| R-1.6-01 | Every locked-rule change has change ID, old/new rule, reason, owner approval, affected steps/tests and backfill plan. | Ongoing | Decision log | — |

## Part 2 — Locked business requirements

### 2.1 People, roles and access

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.1-01 | Roles: owner, admin, staff, delivery person, profile customer, walk-in customer. Owner is the only initial user. | 08, 09, 41 | Role matrix tests | — |
| R-2.1-02 | Roles and permissions are stored in the database. Owner adds a person and selects a role through the app. | 06, 09, 41 | DB-backed permission test, owner UI test | — |
| R-2.1-03 | Owner has full access. Admin has the same access except settings reserved to owner. | 09, 41 | Positive/negative permission tests | G-09, G-10 |
| R-2.1-04 | Staff can make sales, manage tabs, record confirmed payments by tapping Paid, back-date up to 7 days, inspect returns. Staff cannot see cost prices, supplier or printer details; cannot set prices, give discounts or record expenses. | 05, 09, 13, 14, 17, 30, 36, 43 | API denial tests, UI denial tests, payload inspection | G-10 |
| R-2.1-05 | Delivery people see only assigned deliveries and can mark those Delivered. | 09, 26, 42 | Object-ownership tests | G-15 |
| R-2.1-06 | Owner/admin stock entries post immediately and are audited. Staff internal-use and damaged/missing/count-difference entries need owner approval before stock or books change. | 07, 09, 17 | Approval lifecycle tests, audit tests | — |
| R-2.1-07 | Staff return inspections post immediately and are audited. | 09, 30 | Inspection + audit tests | — |
| R-2.1-08 | Customers log in with email and password and can use forgot-password. Owner/admin may enable optional two-step code. | 08 | Auth and reset tests | G-14, G-21 |
| R-2.1-09 | Customers can self-register or be added by owner/staff. Self-registered customers must pay first until owner approves credit. | 08, 18, 24 | Signup and pay-first tests | G-21 |
| R-2.1-10 | Owner sets customer credit limit. Crossing the limit alerts the owner; the owner decides whether to block the customer. | 18, 39 | Boundary and alert tests | G-12 |

### 2.2 Selling and pricing

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.2-01 | Walk-in customers pay at the sale by cash, M-Pesa code or bank reference. Walk-in never receives credit. | 19 | POS tests: unpaid/credit walk-in rejected | — |
| R-2.2-02 | No sale at zero or negative stock. No sale at zero or negative selling price. | 13, 16, 19, 21 | Negative-stock and negative-price tests | — |
| R-2.2-03 | Only profile customers may be invoiced and pay later. | 18, 19, 21 | Rejection tests | — |
| R-2.2-04 | Sale is recognised at handover (counter) or at delivery (portal order or branding job). | 19, 25, 26, 35 | Journal timing tests | — |
| R-2.2-05 | One open tab per profile customer. Items added when collected or delivered. On payment day an invoice shows the amount due. Tab close/carry-forward follows G-27. | 20, 21, 22 | One-open-tab DB constraint test, snapshot tests | G-27 |
| R-2.2-06 | Each product has one current selling price, changed only by the owner, with full price-change history. | 13 | Price history and forbidden-role tests | G-09, G-10 |
| R-2.2-07 | A tab item keeps the price from when it was added. Later items use the new price. | 13, 20, 21 | Snapshot-price tests | — |
| R-2.2-08 | Owner may discount an order or branding job. Admin discount denied until G-10 approves it. Staff cannot discount. | 21, 34, 41 | Permission and calculation tests | G-10 |
| R-2.2-09 | VAT is OFF by default, enabled per line only when the customer asks, and its state is unmistakable. | 05, 21, 23 | Fresh-default test, per-line flag tests | G-07 |
| R-2.2-10 | VAT-inclusive prices. At the set rate (16% default): VAT per line = gross × rate ÷ (100 + rate), rounded to nearest shilling; net = gross − VAT. Rate is a setting. | 23 | Exact rounding fixtures | G-07 |
| R-2.2-11 | Delivery is free in Kilimani and Hurlingham. Elsewhere the owner quotes a delivery charge shown as a separate invoice line and posted to account 4200. | 21, 25 | Delivery line and journal tests | G-06 |

### 2.3 Payments

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.3-01 | Release 1 records payments manually. Any staff member may tap Paid. Confirmation prompt asks "Has this invoice really been paid?". | 22 | Confirmation prompt test; cancel creates no payment | — |
| R-2.3-02 | After confirmation, payment method is required. M-Pesa code or bank reference is required for those methods. | 22 | Validation tests | — |
| R-2.3-03 | Profile customers may pay an invoice in parts. Each payment has its own receipt. | 22 | Part-payment and receipt tests | G-13 |
| R-2.3-04 | Confirmed payment sends the customer a thank-you email with the invoice and receipt attached. | 22, 40 | Email test evidence | — |
| R-2.3-05 | Overdue invoice alert goes to the owner only. No automatic overdue reminders to customers. | 37, 39, 40 | Alert recipient tests; no-customer-reminder test | G-08, G-24 |
| R-2.3-06 | Daraja is a later capability (invoice select, M-Pesa prompt, auto allocation/receipt, company notification). Not enabled in Release 1. | 25, 44 | Negative test: no Daraja flow in Release 1 | G-01 |
| R-2.3-07 | A manual payment must reference selected invoice(s). Apply only up to their open balances; any excess is a refund liability in account 2100 and cannot pay another invoice. Owner contacts the customer, assigns staff for follow-up, and records payouts in full or in parts at the owner's discretion; any remainder stays due. Notify owner when due and assigned staff when assigned; no automatic customer email. | 22, 40 | Missing invoice reference and excess split tests; 2100 journal/reversal; queue/assignment access; owner-only payout; internal notification tests | G-13 |

### 2.4 Stock and purchasing

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.4-01 | Stock is costed FIFO. Every receipt creates a cost layer. Sales consume oldest layers first and keep layer-consumption details. | 15, 16 | FIFO unit tests, layer consumption records | — |
| R-2.4-02 | Stock must never fall below zero. Enforce in application logic and at database/transaction level. | 06, 16 | DB constraint test, concurrency test | — |
| R-2.4-03 | Purchases are paid immediately. Record supplier, products, quantities, unit cost, VAT, payment method and reference. Supplier KRA PIN is optional. | 15 | Purchase validation tests | G-02, G-11 |
| R-2.4-04 | Internal use supports every product. Business use posts to an expense; personal use posts to owner drawings. Neither may make stock negative. | 17 | Journal and insufficient-stock tests | — |
| R-2.4-05 | Damaged, missing and count-difference stock are events. The system creates the stock movement and journal after approval. | 17 | Event lifecycle and rollback tests | — |
| R-2.4-06 | Low-stock alerts use each product reorder level. | 13, 17, 39 | Threshold tests | — |

### 2.5 Time, backdating and period locks

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.5-01 | Every event stores occurrence time and recording time. | 05, 06, 07, all posting steps | Schema and API tests | — |
| R-2.5-02 | Staff may back-date up to 7 days. Owner/admin may back-date to any date, subject to the period lock. | 05, 07, 10, 36 | Backdate permission tests | — |
| R-2.5-03 | Generating a month report locks that month against back-dated edits only. Viewing and payments remain available. | 10, 37 | Period lock tests | — |
| R-2.5-04 | Owner may reopen a locked month with a reason. The corrected report is saved beside the original; the original is never overwritten. | 10, 37 | Reopen audit test; report append-only test | — |
| R-2.5-05 | A payment made in February for a January invoice is recorded in February. The January report stays as sent. | 10, 22, 37 | Period and report tests | — |
| R-2.5-06 | Reporting weeks run Sunday through Saturday. | 37 | Weekly boundary tests | — |

### 2.6 Portal orders and delivery

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.6-01 | Order submission places items on the profile customer tab and emails the company. WhatsApp is later, not Release 1. | 25 | Order tests, email evidence | — |
| R-2.6-02 | Customer can request invoice or payment through the confirmed Release 1 process. Daraja follows G-01. | 24, 25 | Portal payment-choice tests | G-01 |
| R-2.6-03 | Self-registered customers must pay first until credit is approved. | 18, 25 | Order rejection tests | — |
| R-2.6-04 | Order status path: placed → confirmed → out for delivery → delivered. | 25, 26 | Status transition tests | — |
| R-2.6-05 | Orders over available stock are accepted as backorders. Customer is not told stock is short and never sees stock levels. Customer selects a delivery date; owner confirms or changes it. Company buys the shortfall and delivers the whole order on the confirmed date. Owner gets an internal to-buy alert. | 25, 27, 39 | Backorder tests, payload inspection, internal alert test | G-11, G-12 |
| R-2.6-06 | Customer or company may tap Delivered. One confirmation is enough. Standard orders auto-confirm after the owner-set hours. Branding jobs never auto-confirm. | 26 | Delivery confirmation and auto-confirm tests | G-05 |
| R-2.6-07 | Sale posts on delivery. Before delivery, cancellation has no accounting effect. | 26, 28 | Journal timing tests | — |
| R-2.6-08 | Pre-delivery money is held in Customer deposits. A paid order cancelled before delivery becomes refund pending; owner contacts customer, refunds by agreed method and records method/reference. | 28 | Deposit, cancellation and refund tests | G-03 |
| R-2.6-09 | Customer has 3 days after delivery to report a problem or ask for a return. | 29 | Boundary tests | G-28 |

### 2.7 Returns

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.7-01 | Returned goods enter inspection and cannot be resold while in inspection. | 29, 30 | Stock availability tests | — |
| R-2.7-02 | Any staff member may inspect and record passed/faulty outcome, cause and notes. | 30 | Staff inspection test, audit record | G-04 |
| R-2.7-03 | A faulty item is written off and the supplier is flagged with a supplier issue. | 30 | Supplier issue test, write-off journal | G-03 |
| R-2.7-04 | A passed item is restocked at its original cost into the original layer. | 30 | Layer trace test | — |
| R-2.7-05 | Refund is paid within 24 hours after inspection is completed. Company-caused fault gets a full refund. Customer-caused fault is decided by the owner. | 31, 32 | 24-hour boundary tests, refund amount tests | G-03 |
| R-2.7-06 | For an unpaid customer, posting the return creates a credit note and removes the returned items from the customer tab. | 31 | Credit note and tab tests | G-03 |

### 2.8 Branding jobs

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.8-01 | Branding jobs: Esicom buys plain items, sends them to an external printer and charges the customer more. Supplier/printer identities and costs are internal secrets. | 33, 34, 35 | Payload secrecy tests | G-22 |
| R-2.8-02 | Job statuses: requested → proposal → design rounds → approved → in production → delivered. | 33, 34, 35 | Status transition tests | — |
| R-2.8-03 | Customer submits separate front and back appearance descriptions plus a logo file, text, or both. At least one of logo or text is required. Each submission is a numbered design version. | 33 | Validation and version tests | G-22 |
| R-2.8-04 | Company approves a design or replies with what is doable. Customer approves one exact version; that approval locks the price. | 33, 34 | Version approval and price-lock tests | — |
| R-2.8-05 | Every meeting stores date/time, attendees, agreements and files shown. Each note/file is customer-visible or internal; internal is the default. | 34 | Meeting and visibility tests | G-22 |
| R-2.8-06 | Price may change through meetings until approval. Owner can discount. Owner decides per job whether a deposit is required. Deposits post to Customer deposits. | 34 | Price-lock, discount and deposit journal tests | G-10 |
| R-2.8-07 | Plain items leave inventory FIFO and enter Work in progress. The printer is paid immediately and the charge is added to WIP. At delivery, revenue posts and job cost moves to COGS. | 35 | WIP ledger and delivery journal tests | — |
| R-2.8-08 | If cancelled after items are sent to the printer, the owner decides case by case. The amount charged posts as sales; job cost moves to COGS; unrecovered cost appears as a loss on that job. | 35 | Cancellation and job profit/loss tests | — |
| R-2.8-09 | Standard return rules apply after delivery. | 29, 30, 31, 35 | Return tests on branding jobs | — |

### 2.9 Reports, alerts and platform

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-2.9-01 | Report archive is append-only: reports/YYYY-MM/week-NN/ holds daily reports and weekly summary; the month folder holds the monthly report emailed to the owner's Esicom email; a copy goes to the office disk. | 37, 45 | Archive and email tests | G-20 |
| R-2.9-02 | Monthly report includes P&L, sales, COGS, expenses, credit given, collections, outstanding invoices by business customer, inventory value, internal use, losses, supplier issues and branding-job profit. | 37 | Monthly report reconciliation test | — |
| R-2.9-03 | Returns pack supports manual KRA filing: per-invoice sales with customer KRA PIN and VAT, monthly VAT totals, and purchases with supplier PIN and VAT, in Excel/CSV. No eTIMS integration. | 38 | Export reconciliation tests | G-02, G-07 |
| R-2.9-04 | Customer KRA PIN is optional and requested only when VAT is wanted on an invoice. | 23, 38 | Validation tests | G-07 |
| R-2.9-05 | Owner dashboard shows today sales/payments, customer debts and overdue age, low stock/reorder alerts, cash/M-Pesa/bank balances, pending approvals, refunds due and return write-offs. | 39 | KPI reconciliation tests | G-08, G-24 |
| R-2.9-06 | Email alerts cover payment received, new order/quote, design submitted/approved, credit-limit exceeded and low stock. WhatsApp is later. | 39, 40 | Email tests | G-24 |
| R-2.9-07 | Hosting: cloud server, no-contract monthly plan capped at USD 12/month. App runs in containers for host portability. Domain from Namecheap. Email uses SPF and DKIM. | 02, 40, 45, 46 | Cost evidence, DNS evidence, container portability test | G-18 |
| R-2.9-08 | Encrypted backups are pulled to the office 1 TB disk every working day. | 45 | Backup logs and office copy evidence | G-19 |
| R-2.9-09 | Records are permanent; nothing is deleted. Pre-go-live data stays viewable but is not journalled. | 06, 07, 24, 48 | Immutability and archive tests | G-30 |
| R-2.9-10 | Books start on the go-live date. Opening balances include stock with item cost, cash, M-Pesa, bank, unpaid customer invoices, other debts and assets, subject to owner approval. | 48 | Opening balance reconciliation | G-17, G-26 |
| R-2.9-11 | Functional and transaction currency is KES only. USD is out of scope. | 05 | Currency rejection tests / negative scope check | — |
| R-2.9-12 | Public file upload accepts PDF, DOCX, JPG, PNG or WebP up to 200 MB and stores files privately. Optional conversion is limited to 30 MB. Attach files only up to 15 MB; larger uploads are referenced in the Esicom notice for authenticated dashboard retrieval. The UI distinguishes a stored upload from a confirmed email-service notice. Network/provider delivery time varies; two-second end-to-end delivery is not guaranteed. | 42, 46 | Upload size boundary, conversion guard, private-path, mail success/failure and 200 MB staging rehearsal | G-18 |

## Part 3 — Owner decision gates

All 30 gates are recorded by ID in `docs/blueprint/gate-register.md`. Each gate maps to the steps listed there. Status: OPEN.

## Part 4 — System-wide technical and data rules

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-4.1-01 | All money is whole Kenyan shillings (integer KES). Never use binary floating point for money. | 06, 11, 44 | Schema and money tests | — |
| R-4.1-02 | Use a defined decimal/integer quantity representation only after G-11. Never use float quantities. | 06, 13 | Quantity validation tests | G-11 |
| R-4.1-03 | Every calculation defines rounding and stores inputs and result. VAT rounding is per applicable line, nearest shilling, using the approved rate. | 23 | Rounding fixtures | G-07 |
| R-4.1-04 | Persist line price, quantity, discount, VAT flag, VAT rate, net, VAT and gross snapshots at the transaction point. | 06, 20, 21, 23 | Snapshot tests | G-07 |
| R-4.1-05 | Use database transactions for posting, stock movements, allocations and source status changes. | 07, 11, 16 | Rollback tests | — |
| R-4.2-01 | Store timestamps in UTC. Render and interpret business dates/times in Africa/Nairobi. | 05 | Timezone tests | — |
| R-4.2-02 | Store occurred_at (event time) and recorded_at (recording time). | 05, 06 | Schema tests | — |
| R-4.2-03 | Never infer a backdate from created_at. Backdating is an explicit permission-controlled business date. | 07 | Backdate tests | — |
| R-4.2-04 | Period checks use the effective business date and locked-period state. A February payment on a January invoice belongs to February. | 10, 22 | Period tests | — |
| R-4.3-01 | Every sensitive action records actor, role, action, object type/id, timestamp, before/after, reason where required, request ID and source/device context where available. | 07 | Audit event tests | — |
| R-4.3-02 | All business records are retained permanently; nothing is deleted. Posted financial records are immutable. Correct with reversal and replacement. Never hard-delete a posted sale, payment, refund, journal, stock movement or report. | 07, 12 | Immutability tests, reversal tests | — |
| R-4.3-03 | Every retryable write has an idempotency key with a database uniqueness constraint in the correct scope. | 07 | Duplicate retry tests | — |
| R-4.3-04 | Repeated same key + same payload returns the original result. Same key with different payload is rejected and audited. | 07 | Idempotency replay and conflict tests | — |
| R-4.3-05 | Idempotency checks occur inside the same transaction as the posting action. | 07, 11 | Concurrency/rollback tests | — |
| R-4.4-01 | FIFO stock layers record quantity received, quantity remaining, unit cost, source and receipt time. | 06, 15, 16 | Schema and FIFO tests | — |
| R-4.4-02 | Each outgoing movement references one or more FIFO layers and stores consumed quantity and unit cost. | 16 | Layer consumption tests | — |
| R-4.4-03 | Lock stock balance/layers during concurrent consumption to prevent double sale of the last unit. | 16 | Concurrency test | — |
| R-4.4-04 | Application and database constraints prevent negative on-hand stock. Do not rely on front-end checks. | 06, 16 | DB constraint test | — |
| R-4.4-05 | Customer-facing portal responses never expose on-hand, available, reserved or shortfall quantities. | 24, 25, 27 | Payload inspection tests | — |
| R-4.5-01 | All journals are written by one posting service. Business modules must not write journal lines directly. | 11 | Code review, direct-write denial test | — |
| R-4.5-02 | Each journal has equal debits and credits, whole-KES amounts, effective date, posted timestamp, source record, idempotency key and reversal reference where relevant. | 11 | Journal invariant tests | — |
| R-4.5-03 | Posting service checks source status, actor permission, gate/configuration prerequisites, idempotency, open period and required stock availability. | 11 | Negative posting tests | G-02, G-03 |
| R-4.5-04 | Journal and stock movement commit atomically when both come from the same event. | 11, 16 | Rollback test | — |
| R-4.5-05 | No unapproved account mapping. A missing account or unresolved tax/refund treatment stops posting with an actionable error. | 11 | Missing-mapping rejection test | G-02, G-03, G-07 |
| R-4.6-01 | Confidentiality boundaries follow the Part 4.6 table as a minimum baseline. Any data not explicitly granted to a role is denied by default. | 09, 14, 24, 33, 43 | Role isolation tests | G-09, G-10 |
| R-4.7-01 | Use the premium business/POS design direction: black/white/neutral surfaces, deep blue primary accent, restrained thin gold details. Do not invent product data or operational metrics. | 41, 42 | UI review evidence | — |
| R-4.8-01 | Excluded unless separately approved: USD/multi-currency, eTIMS/KRA automation, WhatsApp notifications, Daraja in Release 1, 3D design studio, unapproved integrations, paid services, extra roles, branches or workflows. | 05, 25, 40, 42, 44 | Negative scope checks | G-01, G-18 |

## Part 5 — Implementation steps

All 51 steps (00–50) and their checks, evidence and blockers are tracked in `docs/blueprint/work-log.md`. Each step row maps to the rules above.

## Part 6 — Role and accounting matrices

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-6.1-01 | Minimum role matrix (Owner, Admin, Staff, Delivery person, Profile customer, Walk-in). Ambiguous permission is denied until G-09/G-10. Never infer permission from a visible button. | 09, 41, 42, 43 | Positive and denied tests for every cell | G-09, G-10 |
| R-6.2-01 | Accounting event matrix: every row (counter sale, COGS, credit sale, payment, pre-delivery payment, prepaid delivery, delivered COGS, purchase, plain goods to printer, printer charge, branding revenue, branding COGS, internal use business/personal, stock loss, unpaid return, passed/faulty inspection, refund, cancelled prepaid refund, expense, opening entry) has a posting test. | 11, 12, 44 | Automated journal fixture per row | G-02, G-03, G-07 |

## Appendix A — Chart of accounts and journal rules

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-A-01 | Create the exact account codes and names (1000–6900 as listed in Appendix A). Preserve supplied codes. Add input VAT or refund payable accounts only after G-02/G-03 approval. | 10, 11 | Chart export, uniqueness test | G-02, G-03 |
| R-A.1-01 | Implement automated positive and negative tests for every source-to-journal row, including source record, stock effect, allocation, audit event and reversal path. | 11, 12, 44 | Test evidence | — |
| R-A.2-01 | Trial balance invariant: total debits equal total credits at every committed posting and for any closed set of posted journals. Reject before commit when unbalanced. | 11, 12, 44 | Trial balance assertions | — |

## Appendix D — Data model baseline

| ID | Rule | Steps | Verification | Gate |
| --- | --- | --- | --- | --- |
| R-D.1-01 | Preserve existing tables: customer, tab, sale_line, product, stock_movement, document, document_line, payment, payment_allocation, refund, sequence, reminder_sent, quote_request, profile, login_attempt, password_reset_code, audit_log, request_key, alert, job_run. Do not delete or recreate them. | 06 | Schema comparison and data preservation tests | G-30 |
| R-D.2-01 | Add the new tables in Appendix D.2 (system_setting, role/permission/user_role, approval_request, product_price_history, supplier, purchase/purchase_line, stock_layer, stock_balance, layer_consumption, stock_event, return_case/line/inspection, supplier_issue, account, journal_entry/line, accounting_period, expense, sales_order/order_line, backorder_need, order_cancellation, branding_job, design_version, job_meeting, job_file, job_cost, report_run; Daraja tables future-only). | 06 | Migration and schema tests | G-30 |
| R-D.3-01 | Add required columns: sale_line.sold_at and apply_vat; stock_movement.occurred_at and recorded_at; payment.paid_at; document_line.apply_vat; order_line.apply_vat. | 06 | Migration tests | — |
| R-D.4-01 | Integrity: one open tab per profile customer via DB uniqueness; journal idempotency/source uniqueness; unique document numbers; FKs for source-to-journal, source-to-stock, return-to-layer, order-to-deposit, job-to-WIP; integer money; quantity rules per G-11; no serializer leaks internal fields. | 06, 07, 09 | Constraint and permission tests | G-11 |

## Appendix B — Requirement traceability checklist (families)

| Family | Steps | Required proof |
| --- | --- | --- |
| People and permissions | 08–09, 41–43 | Auth, RBAC, approval and secret-boundary tests |
| Sales / pricing / tabs | 13, 18–22 | Price history, one open tab, price snapshot, POS and invoice tests |
| Payments | 22 | Confirmation, methods, references, partial allocations, receipts and idempotency |
| VAT | 21, 23, 31, 38 | Per-line flag, inclusive calculation, tax snapshots, credit-note reversal, export reconciliation |
| Purchasing / FIFO | 14–16 | Purchase paid at once, layers, concurrency, costs, supplier privacy |
| Internal use / losses | 17 | Business vs personal account, approvals, stock invariants |
| Backdating / periods | 10, 21, 36–37 | UTC/Nairobi, 7-day staff limit, owner/admin date access, period lock/reopen |
| Orders / deposits / delivery | 24–28 | Order status, backorder, reservation, delivered trigger, deposits, cancellation |
| Returns / refunds | 29–32 | 3-day request, inspection, original-cost restock, supplier issue, refund timing, journal |
| Branding | 33–35 | Front/back design, file, versions, exact approval, WIP, printer confidentiality, job profit |
| Reports / alerts | 37–40 | Daily/weekly/monthly, archive, owner dashboard, email, manual KRA exports |
| Hosting / backup | 02, 45–46 | Monthly cap, containers, Namecheap, SPF/DKIM, encrypted daily office copy, restore |
| Opening balances / historical archive | 06, 24, 48 | G-30 source mapping, read-only history, go-live cut-off, stock cost, balances, owner approval |
| Public website and catalogue | 42 | Approved pages, products, price visibility, quote routing, contact details, WhatsApp CTA |
| Release controls | 43–50 | Security audit, full tests, staging, UAT, production, first-day reconciliation, handover |
