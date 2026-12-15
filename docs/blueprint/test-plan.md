# Acceptance-test plan — Blueprint Version 3, Step 04

Date: 2026-12-15.
Requirement IDs come from `docs/blueprint/requirements-register.md`. Gate decisions come from `docs/blueprint/decision-log.md`.

## 1. Traceability method

Each requirement ID maps to:
1. one or more blueprint steps (see requirements register);
2. the implementation location listed in the per-step completion report (model/API/UI file);
3. the required test type below;
4. evidence recorded in `docs/blueprint/work-log.md` for that step.

No requirement is unmapped. Every gate is closed, so no acceptance test remains gate-blocked.

## 2. Test types required per rule family

| Test type | Applies to | Required assertion |
| --- | --- | --- |
| Positive | Every allowed action | Action succeeds and state matches rule |
| Negative | Every forbidden action, bad input | Rejected with no state change |
| Permission (allowed + denied) | Every sensitive action across owner, admin, staff, delivery person, customer, walk-in | Role gets exact allowed result; other roles get denial via direct API, not only UI |
| Financial exact-amount | Every posting, payment, refund, discount, VAT line | Exact integer KES debit and credit per account; balanced journal; trial balance zero |
| Rounding | VAT per line, discount allocation (G-07) | Exact shilling results from fixtures |
| Concurrency | Last-unit stock sale, one-open-tab, concurrent sequence numbers, duplicate plain sale | Exactly one wins; others rejected cleanly |
| Failure/rollback | Multi-step posting, stock + journal, approval | Full rollback on any failure |
| Retry/idempotency | Every retryable write | Same key + same payload returns original; same key + different payload rejected and audited |
| Audit | Every sensitive action | Actor, role, action, object, before/after, timestamp, reason where required |
| Immutability | Posted documents, payments, journals, stock movements, reports | Update/delete denied through API and service; corrections only by reversal/replacement |
| Stock | FIFO layers, negative stock, inspection, restock | On-hand equals sum of layer remaining plus approved movements; never negative |
| Time/period | UTC storage, Africa/Nairobi display, 7-day staff backdate, month lock/reopen | Boundary timestamps accepted/rejected exactly |
| Confidentiality | Payloads, exports, HTML, logs | No cost/supplier/printer/stock/internal fields for non-authorised roles |
| UI/accessibility | Role screens, mobile widths | Control performs stated action; keyboard reachable; workspace recovery |

## 3. Release test matrix by role

| Role | Must pass (positive) | Must be denied |
| --- | --- | --- |
| Owner | All management, pricing, discounts, period reopen, refund approval, credit limit, settings, audit export | None (except system invariants) |
| Admin | All owner actions except G-09/G-10 reserved settings and selling price; audit export allowed per G-25 | User/role management, period reopen, credit limit change, refund approval, discount, delivery-charge override, account mapping change, selling price change, reserved settings |
| Staff | Sales, tabs, payments via Paid, backdate ≤7 days, return inspection, create approval requests | Cost/supplier/printer data, price change, discount, expenses, audit log, other reports |
| Delivery person | View assigned deliveries only, mark Delivered | Any other delivery, any cost/financial data |
| Profile customer | Own profile, eligible catalogue, own orders/invoices/receipts/returns/branding submissions, pay-first until approved | Another customer's data, stock levels, internal notes, cost, supplier, printer, staff data |
| Walk-in | Pay-at-sale counter purchase | Credit, invoices, tabs, portal access |

## 4. Acceptance tests per requirement

| Requirement IDs | Acceptance tests | Test level |
| --- | --- | --- |
| R-2.1-01 to R-2.1-10 | Role matrix positive/negative; role assignment via owner UI; permission denial by direct API; staff secret boundary; delivery object scope; owner/admin immediate post vs staff pending; inspection immediate post; login/logout/reset; self-signup pay-first; credit limit alert | API + UI + DB |
| R-2.2-01 to R-2.2-11 | Walk-in credit rejected; zero/negative stock or price rejected; profile-only invoice; sale recognition timing (handover vs delivery); one open tab; price change history; snapshot price retention; discount permissions per G-10; VAT off default and per-line flag; exact VAT fixtures at 16% and changed rate; free delivery settings and quoted fee snapshot | API + unit + UI |
| R-2.3-01 to R-2.3-06 | Cancel confirmation no payment; method/reference required; partial payments and receipts; thank-you email with attachments; overdue owner-only list; no customer overdue email; no Daraja in Release 1 | API + unit + UI |
| R-2.4-01 to R-2.4-06 | FIFO layer creation and consumption; negative-stock DB guard; purchase immediate payment and optional KRA PIN; business vs personal internal use journals; damaged/missing/count approval lifecycle; reorder threshold alert | API + DB + unit |
| R-2.5-01 to R-2.5-06 | occurred_at/recorded_at; 7-day staff limit and owner override; month lock on report generation; reopen reason audit; Feb payment on Jan invoice; Sunday–Saturday week | Unit + API |
| R-2.6-01 to R-2.6-09 | Order adds to tab and emails company; portal payment path per G-01; pay-first order block; status transitions; backorder accepted with no stock leak; 24h auto-confirm, branding excluded; delivery-only sale posting; deposit liability and cancellation refund; 3-business-day return window | API + unit + UI |
| R-2.7-01 to R-2.7-06 | Inspection isolate; staff inspection; faulty write-off and supplier issue; passed restock original layer; 24h refund timer; unpaid return credit note and tab removal | API + unit |
| R-2.8-01 to R-2.8-09 | Printer secrecy; job status path; front/back descriptions and logo/text validation; version numbering and exact version approval; meeting visibility default internal; price lock and deposit posting; FIFO to WIP, printer charge WIP, delivery revenue/COGS; cancellation owner decision and job loss; returns on branding jobs | API + unit + UI |
| R-2.9-01 to R-2.9-11 | Report archive append-only; monthly report contents; KRA exports exact totals; optional KRA PIN; dashboard KPIs reconcile; alert emails; hosting/container/DNS evidence; encrypted office backup evidence; pre-go-live read-only; opening balance evidence; KES only | API + unit + ops evidence |
| R-4.1-01 to R-4.1-05 | Integer money checks; quantity integer only; rounding fixtures; snapshot fields stored; transaction rollback | Unit + DB |
| R-4.2-01 to R-4.2-04 | Timezone tests; occurred/recorded fields; explicit backdate; period check on business date | Unit + API |
| R-4.3-01 to R-4.3-05 | Audit fields; permanent records; unique idempotency key; replay/conflict; in-transaction check | API + DB |
| R-4.4-01 to R-4.4-05 | Layer fields; consumption references; concurrent final-unit sale; DB negative guard; no portal stock values | DB + concurrency + payload |
| R-4.5-01 to R-4.5-05 | Single posting service; balanced journal fields; posting preconditions; atomic journal + stock; missing mapping stops posting | Unit + API |
| R-4.6-01 | Confidentiality payload and endpoint tests for all roles | API + UI |
| R-4.7-01 | Design token and UI review evidence; no invented metrics | UI review |
| R-4.8-01 | Negative tests for excluded scope (no Daraja, no WhatsApp send, no eTIMS, no USD, no 3D studio) | Code search + API |
| R-6.1-01 | Every role matrix cell tested allowed and denied | API + UI |
| R-6.2-01, R-A.1-01, R-A.2-01 | One exact journal fixture per accounting event row; trial balance zero; reversal path | Unit + DB |
| R-A-01 | Chart of accounts exact codes/names and uniqueness | DB |
| R-D.1-01 to R-D.4-01 | Existing tables preserved with row counts; new tables and columns; DB uniqueness/check/FK constraints; serializer leak checks | Migration + DB |
| Appendix B families | Checklist evidence per family listed in requirements register | All levels |

## 5. Blocked tests

None. All gates G-01 to G-30 are closed (see gate register). Tests are only limited by step order: a test for a later step is not run until that step starts.

## 6. Release test matrix (manual + automated)

| Area | Automated suite | Manual/UI evidence |
| --- | --- | --- |
| Backend API/unit | `pytest` in `backend/` | Step completion reports |
| Dashboard | `npm test`, `npm run lint` | Role screenshots per Step 41/42 |
| Frontend build | `python frontend/build.py` | Public page check per Step 42 |
| Migrations | `makemigrations --check`, migration tests on restored copy | Before/after row counts |
| Security | Role denial tests, secret scan, dependency scan | Step 43 report |
| Backups/restore | Restore rehearsal commands | Step 45/46 evidence |
| UAT | Owner sign-off matrix | Step 47 evidence |
