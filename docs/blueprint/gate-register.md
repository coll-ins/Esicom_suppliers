# Gate register — Blueprint Version 3, Part 3

Source: Esicom Suppliers Full Step-by-Step Build Blueprint, Version 3 (15 December 2026).
Recorded by: Builder, Step 00. Date: 2026-12-15.

Rules:
- No gate is closed by silence, by "use your judgment", or by a builder assumption.
- Each closed gate must record: exact owner answer, decision owner, date/time (Africa/Nairobi), implementation rule, affected tests, and a link to the written approval.
- An open gate blocks every dependent step. Step 03 stays NOT DONE while any gate is open, and no later step may start.

Status legend: OPEN = no written owner decision recorded.

| Gate | Decision needed | Blocking effect | Status | Owner answer | Approver / date | Evidence link |
| --- | --- | --- | --- | --- | --- | --- |
| G-01 | Release 1 portal payment path. Choose (a) invoice request only for approved-credit profiles, (b) customer pays offline and staff records payment, or (c) remove portal checkout until a manual process is defined. Daraja stays disabled in Release 1 unless expressly moved into scope. | Steps 24–26, release | OPEN | | | |
| G-02 | Purchase VAT accounting: recoverable, non-recoverable, or varies by purchase. Decide the account/journal treatment and whether an extra account is needed. | Steps 10, 11, 15, 16, 23, 38, final accounting sign-off | OPEN | | | |
| G-03 | Refund accounting and customer-caused returns. Approve journals for (a) refund of a paid sale return, (b) unpaid-sale credit note, (c) partial/no refund for customer-caused damage, (d) cancelled prepaid order. Decide if a refund-payable/customer-credit account is needed and how VAT is reversed. | Steps 11, 28, 31–32, ledger sign-off | OPEN | | | |
| G-04 | Approved return cause list (for example company fault, transit damage, manufacturing defect, wrong item, customer damage, other) and which causes may get full, partial or no refund. Owner keeps final decision for customer-caused cases. | Step 30 | OPEN | | | |
| G-05 | Standard order auto-confirm duration in hours, and which event starts it ("out for delivery" or another event). Branding jobs are excluded. | Step 26 | OPEN | | | |
| G-06 | Free delivery areas: permanently hard-code Kilimani and Hurlingham, or make them owner-editable settings. If editable: who can change them, and do existing orders keep the quoted fee. | Steps 21, 25 | OPEN | | | |
| G-07 | VAT and discounts: how order/job discounts are allocated across lines before per-line VAT rounding, VAT on delivery-charge lines, and VAT treatment when a line is not opted into VAT. | Steps 19–23, 31, 38, tax sign-off | OPEN | | | |
| G-08 | Invoice due date and overdue definition: fixed days from invoice date, customer terms, or owner-selected due date. State the default and whether owner/admin can change it. No automatic customer reminders. | Steps 21, 22, 37, 39 | OPEN | | | |
| G-09 | Exact list of settings reserved to the owner. | Steps 05, 09, 41 | OPEN | | | |
| G-10 | Exact admin authority for: creating users/changing roles, reopening periods, changing customer credit limits, approving refunds, giving discounts, quoting/overriding delivery charges, changing account mappings, exporting audit history. Unapproved permissions stay denied. Product selling price stays owner-only. | Steps 09, 41, 43 | OPEN | | | |
| G-11 | Stock quantity precision and units: supported units, whether fractional quantities are allowed, and any unit conversions. No float quantities. | Steps 13–16, 19–21, 25–27, 29–30, 33–35, 48 | OPEN | | | |
| G-12 | Customer credit and invoice terms: initial payment terms/due dates, over-limit behaviour (alert only or block after owner decision), multiple overdue invoices, and how a blocked customer resumes credit. | Steps 18, 21–22, 24–25 | OPEN | | | |
| G-13 | Payment over-allocation and unallocated funds: what happens when a customer overpays or pays without an invoice reference. Do not silently apply excess to another invoice. | Step 22 | OPEN | | | |
| G-14 | Optional owner/admin two-step authentication: method (authenticator app or email code), recovery process and who can reset it. | Step 08 (if MFA is enabled) | OPEN | | | |
| G-15 | Delivery assignment and proof: who assigns deliveries, required delivery-person details, whether proof/photo/signature is required, and how a failed/partial delivery is recorded. | Steps 26, 42 | OPEN | | | |
| G-16 | Numbering formats for invoice, receipt, credit note, purchase, job, order, return and journal: reset policy, uniqueness, and whether numbering is shared across branches. | Steps 07, 11, 15, 21, 22, 25, 29, 31, 34 | OPEN | | | |
| G-17 | Go-live date/time in Africa/Nairobi, stock count cut-off, balances cut-off, and who verifies opening quantities and costs. | Step 48, production cutover | OPEN | | | |
| G-18 | Hosting and operating choices within USD 12/month, no contract: provider/plan, region, database, file storage, email provider, container runtime, monitoring, secrets management. | Steps 02, 40, 45, 46 | OPEN | | | |
| G-19 | Backup retention (cloud and office disk), restore-test frequency, RPO, RTO, and encryption key recovery. | Step 45, go-live | OPEN | | | |
| G-20 | Report generation times in Africa/Nairobi, business days/holidays handling, office-disk destination, and who is alerted when a copy or email fails. | Steps 37, 40, 45 | OPEN | | | |
| G-21 | Customer self-signup verification: must email be verified before ordering, may staff edit customer email, how duplicate customer accounts are resolved. | Steps 08, 24 | OPEN | | | |
| G-22 | Branding files and meeting visibility: permitted file types, maximum sizes, retention, whether customer can download approved files, and who can change an internal note/file to customer-visible. | Step 33 | OPEN | | | |
| G-23 | Expense evidence and categories: entry fields, whether receipt attachment is mandatory or optional, who can enter/approve expenses, and whether new expense categories/accounts may be created. | Step 36 | OPEN | | | |
| G-24 | Overdue and low-stock alert recipients: owner email as a configured value (not hard-coded), whether admin receives copies, and whether low-stock alerts send once per threshold crossing or repeatedly. | Steps 39, 40 | OPEN | | | |
| G-25 | Audit log export permissions: who may export audit history, and whether admin may export. Financial and security audit events must not be editable by normal users. | Steps 07, 41, 43 | OPEN | | | |
| G-26 | Opening-balance supporting documents: required evidence for stock counts, receivables, cash, M-Pesa, bank, liabilities and other assets at cut-off. | Step 48 | OPEN | | | |
| G-27 | Tab lifecycle after invoice and partial payment: when an open tab closes or carries forward after an invoice is generated and paid in full or in part, and how new collections/deliveries are handled while an earlier invoice is unpaid (one-open-tab rule). | Steps 20–22 | OPEN | | | |
| G-28 | Three-day return reporting clock: calendar or business days, cut-off time on the final day, time-zone handling (store UTC, display Africa/Nairobi). | Step 29 | OPEN | | | |
| G-29 | Public website content, catalogue publication and enquiry routing: approved content/assets, public product categories/items, prices shown or quote-only, photos, quote form fields and attachments, inbox/owner workflow, exact WhatsApp click-to-chat number. Only confirmed details: Chaka Place Building, Argwings Kodhek Road, Nairobi; esicomsuppliers@gmail.com. No invented claims or numbers. | Step 42, public-site release | OPEN | | | |
| G-30 | Pre-go-live historical data: exact source database/files, record types, date range, attachments, customer matching rules, role visibility. Confirm there is data to import or approve an empty historical archive. History stays viewable and read-only and creates no journals. | Steps 06, 24, 48, final data sign-off | OPEN | | | |
