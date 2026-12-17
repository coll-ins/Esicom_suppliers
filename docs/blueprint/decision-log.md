# Owner decision log — Blueprint Version 3

Decision owner: coll-ins (owner, `mainacollins184@gmail.com`).
Approval date and time: 2026-12-15 (Africa/Nairobi), recorded in the builder session.
Process: each gate was presented to the owner with options, impact and a recommendation in `docs/blueprint/gate-decision-request.md`; the owner chose an answer for each gate individually.

| Gate | Exact approved rule | Affected steps | Affected acceptance tests |
| --- | --- | --- | --- |
| G-01 | Portal payment path is (b): customer pays offline; staff records payment. Portal shows invoice request and payment instructions. Daraja is disabled in Release 1. | 24, 25, 26 | Portal checkout tests: no Daraja control; pay-offline instructions shown; order posts no sale before delivery |
| G-02 | Purchase VAT is non-recoverable and added to inventory cost. No input VAT account. Purchase journal: Dr Inventory (cost + VAT), Cr Cash/M-Pesa/Bank. | 10, 11, 15, 16, 23, 38 | Purchase journal exact amounts; inventory layer unit cost includes VAT; KRA purchase export uses stored VAT field |
| G-03 | Refund and credit-note journals use existing accounts only. Paid return: Dr Sales returns (VAT reversal on opted-in lines), Cr payment account when refund paid. Unpaid return: Dr Sales returns, Cr Accounts receivable. Customer-caused partial/no refund: owner-approved amount posted the same way. Cancelled prepaid order: Dr Customer deposits, Cr payment account when refund paid. Unpaid refunds tracked by status, no new account. | 11, 28, 31, 32 | Refund/credit-note journal tests; no double cash-out; refund workflow status tests |
| G-04 | Causes: company_fault, transit_damage, manufacturing_defect, wrong_item, customer_damage, other. Full refund for first four. Owner decides customer_damage and other. | 30 | Cause validation test; full-refund rule test; owner-decision test |
| G-05 | Standard order auto-confirm: 24 hours after "out for delivery". Branding jobs never auto-confirm. | 26 | 24-hour boundary test at 23:59:59 and 24:00:00; branding exclusion test |
| G-06 | Kilimani and Hurlingham are owner-editable settings. Existing orders keep quoted fee. | 21, 25 | Settings edit tests; order snapshot of delivery fee test |
| G-07 | Discount allocated pro-rata by line gross before per-line VAT; VAT on discounted gross of opted-in lines; delivery line VAT only when ticked; non-opted lines no VAT. | 19–23, 31, 38 | Exact discount allocation and VAT fixtures; credit-note VAT reversal; export reconciliation |
| G-08 | Default due date invoice date + 14 days; owner may override due date or customer terms; overdue after due date. | 21, 22, 37, 39 | Due-date default/override tests; overdue boundary test |
| G-09 | Owner-only settings: VAT rate and default, staff backdate days, order auto-confirm hours, free delivery areas, account mappings, numbering formats, alert recipients, report schedule, expense categories, role permissions. | 05, 09, 41 | Owner allowed / admin denied tests for each setting |
| G-10 | Admin denied: user/role management, period reopen, credit limits, refund approval, discounts, delivery-charge override, account mappings, audit export. Owner-only. Selling price owner-only. | 09, 41, 43 | Denied API/UI tests for every listed permission |
| G-11 | Whole-number quantities only. Unit label only (piece, pack, ream, box). No fractional quantities, no sub-unit conversion. | 13–16, 19–21, 25–27, 29–30, 33–35, 48 | Fraction rejection tests (for example 1.5 rejected); schema integer check |
| G-12 | Default terms follow G-08. Limit crossing alerts owner only. Multiple overdue invoices allowed. Blocked customer needs owner action to resume credit. | 18, 21, 22, 24, 25 | Limit boundary/alert test; block/unblock tests |
| G-13 (revised 2026-12-17) | Payment must reference an invoice. Apply no more than its balance. Record any excess as refund due, never as credit or allocation to another invoice. Credit the excess to Customer Deposits (2100) until refund is paid. The owner contacts the customer, assigns staff for internal follow-up, and decides whether payouts are full or partial; any remainder stays due. Notify the owner when due and assigned staff when assigned; do not email the customer automatically. On payout debit 2100 and credit the cash/M-Pesa/bank account used. | 22, 40 | Invoice-reference and allocation tests; refund-pending lifecycle and internal notices; balanced 2100 liability/refund journals; owner-only assignment and payout; duplicate-refund prevention |
| G-14 | Optional email-code two-step for owner/admin. Owner resets admin two-step; owner recovers own by email code. | 08 | Enable/verify/recovery tests; staff/customer cannot enable |
| G-15 | Owner/admin assign deliveries. Delivery person sees name, phone, address, items, requested date. No proof upload in Release 1. Failed delivery note keeps order out for delivery until rescheduled. | 26, 42 | Assignment permission tests; failed-delivery status test |
| G-16 | Numbering: ESI-INV, ESI-RCP, ESI-QTN, ESI-CN, ESI-PUR, ESI-JOB, ESI-ORD, ESI-RET, ESI-JRN. Per type and year; never reused; no reset; no branch sharing. | 07, 11, 15, 21, 22, 25, 29, 31, 34 | Sequence uniqueness tests; no reuse after void; concurrency test |
| G-17 | Go-live 2027-01-01 00:00 Africa/Nairobi; cut-off for stock count and balances at that moment; owner verifies. | 48 | Opening cut-off tests; pre-cut-off events excluded from journals |
| G-18 | Stack: Render Docker (Oregon), Vercel, Neon PostgreSQL, Brevo, Namecheap domain. Monthly cost ≤ USD 12, no contract. | 02, 40, 45, 46 | Cost evidence in ADR; deployment config review |
| G-19 | Neon PITR 7 days + daily encrypted office-disk copy each working day. RPO 24h, RTO 4h, weekly restore test. Key in password manager + sealed printed copy. | 45 | Backup log, restore timing test, key recovery test |
| G-20 | Daily 20:00, weekly Sunday 20:00, monthly 1st 08:00 Africa/Nairobi. Monthly emailed to owner Esicom email. Daily office copy. Failures alert owner email. | 37, 40, 45 | Scheduler time tests; failure alert test |
| G-21 | Email verification before ordering. Staff email edit audited. Duplicate email rejected; owner resolves. | 08, 24 | Verification gate test; duplicate rejection test |
| G-22 | Branding files PDF/JPG/PNG/WebP/SVG, max 10 MB each, permanent. Downloads only for approved versions. Only owner/admin change visibility. | 33 | Upload type/size tests; download denial tests; visibility permission tests |
| G-23 | Expense fields category, account, amount, method, reference, date, note. Receipt optional. Owner/admin record; staff denied. Accounts 6000/6100/6200/6900; new accounts need owner approval. | 36 | Staff denial tests; journal tests; optional receipt test |
| G-24 | Owner email configured. Admin no copies. Low-stock alerts once per threshold crossing. Overdue alert daily list to owner only. | 39, 40 | Recipient tests; threshold-crossing repeat test; no customer overdue email test |
| G-25 | Owner and admin may export audit history. | 07, 41, 43 | Owner/admin export allowed; staff/customer/delivery denied |
| G-26 | Opening evidence: signed stock count sheet with unit cost, bank and M-Pesa statements, unpaid invoice list, asset/liability list with support, written owner approval. | 48 | Opening evidence checklist test; approval gate test |
| G-27 | Tab stays open after invoicing; billed items marked billed. New items stay on the same tab while an invoice is unpaid. Tab closes only when all items billed and all invoices paid. | 20, 21, 22 | Tab lifecycle tests; one-open-tab tests; partial-payment tab state tests |
| G-28 | 3 business days from delivery, weekends excluded; deadline 23:59:59 Africa/Nairobi on the third business day; timestamps stored UTC and shown Africa/Nairobi. | 29 | Boundary tests on Friday/Saturday delivery; 3rd business day end-of-day test |
| G-29 | Public site keeps current content: quote-only, no prices, current photos, current quote form, inbox esicomsuppliers@gmail.com, WhatsApp 254728942669, confirmed address. | 42 | Public page and claim checks; quote routing tests |
| G-30 | Pre-go-live source is the current production database. Records before cut-off are viewable, read-only and not journalled. No other import source. | 06, 24, 48 | Read-only archive tests; no journal created from history test |

## Implementation impact notes

- G-05 changed from the recommendation (48h to 24h): default auto-confirm setting is 24 hours.
- G-25 changed from the recommendation: admin audit export is allowed.
- G-28 changed from the recommendation: business days (Monday–Friday), not calendar hours.
- G-02 and G-03 keep the supplied account list without additions. Appendix A stays as supplied.

## Owner-approved change records

### G-13 revision — 2026-12-17

- **Decision owner:** coll-ins (owner).
- **Approval evidence:** Written owner decisions in the Codex project conversation on 2026-12-17 (Africa/Nairobi): “Yes, record excess as refund due”; “Notify owner and assigned staff; owner records refund paid”; “Yes, use 2100 until refund”; “Owner selects an assigned staff member”; “the owner will contact the customer for repayment”; “No, owner contacts them manually; send internal alerts only.” Record entered at 03:30 Africa/Nairobi; the conversation metadata does not expose the exact time each answer arrived.
- **Previous rule:** Reject payment above invoice balance; no unallocated-funds workflow.
- **New rule:** Require an invoice reference; apply only up to selected invoice balances; hold the excess as a refund due, not customer credit; post it to 2100 until refunded; notify the owner when recorded and the owner-selected staff member when assigned; owner contacts the customer and records actual payouts, in full or in parts at the owner's discretion. Any unpaid remainder stays due. Do not automatically email the customer or apply the excess to another invoice. Credit-note handling remains unchanged.
- **Reason:** The owner wants the company to receive and return overpayments after they are recorded, with responsible people and the customer notified.
- **Affected steps:** 22 (manual payment/refund), 40 (notifications), 44 (regression evidence), plus release reporting and handover where applicable.
- **Required tests:** Payment over invoice balance; no invoice reference; split cash/receivable/customer-deposit journal; pending refund display; owner/staff recipient rules; owner-only assignment and payout; payment method/reference validation; duplicate-payout prevention; reports exclude pending refunds from paid refunds; legacy records unchanged.
- **Backfill plan:** Prospective behavior only. Do not rewrite historic payments or journals automatically. Before production activation, reconcile existing overpayments and credits from the production records with the owner/accountant and document any corrections separately.
- **Implementation status:** Approved; implementation and second-pass review pending.
