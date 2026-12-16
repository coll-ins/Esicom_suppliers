# Steps 28-36 — Deposits, returns, refunds, branding and expenses

Service functions live in `backend/ledger/services.py`; API routes in `backend/ledger/api.py` and `backend/ledger/urls.py`.
Focused tests: `backend/ledger/tests/test_step28_to_36.py`.

## Step 28 — Customer deposits and pre-delivery cancellation
- Pre-delivery money (`place_portal_order(..., paid_now=N, payment_method="cash"|"mpesa"|"bank")`) posts **Dr 1000 cash, 1010 M-Pesa or 1020 bank, Cr 2100 Customer deposits**. Unknown methods are rejected. No revenue or COGS.
- On delivery `_post_order_sale` debits **2100** for the deposit paid and **1100** for the unpaid remainder, then credits **4000** sales, **4200** delivery income, **2000** VAT and posts COGS **5000 / 1200**.
- `cancel_order(user, order, reason)` cancels before delivery with no sale or COGS journal. `OrderCancellation` keeps the reason, actor and time. A paid order gets `refund_status = pending`; an unpaid order gets `none`.
- `record_refund(owner, order, method, reference, amount)` (permission `refund.approve`, owner-only per G-10; admin and staff are denied) posts **Dr 2100 / Cr 1000 cash, 1010 M-Pesa or 1020 bank**, marks the refund paid, audits `before={"refund_status": "pending"}` and `after={"refund_status": "paid", ...}`, and is idempotent when the same reference is sent twice.
- API: `POST /api/ledger/orders/<pk>/cancel/`, `POST /api/ledger/cancellations/<pk>/refund/`.

## Step 29 — Return request window and return-case creation
- `create_return_case(user, invoice, items, delivered_at, reason)` enforces the **3-calendar-day** window from `delivered_at`.
- Rejects wrong customer/invoice/order association, quantities above the delivered-but-unreturned quantity, and unknown products.
- Returned lines start `in_inspection`; sellable stock is not increased.
- API: `GET/POST /api/ledger/return-cases/`.

## Step 30 — Return inspection and supplier issue
- `inspect_return_line` (existing, extended): any staff member with `return.inspect` inspects immediately and is audited.
- **Passed**: stock goes back to the original FIFO layer at the original unit cost (or a new layer at the product cost if no layer is linked); balance and `StockMovement(RETURN)` are updated.
- **Faulty**: line marked `written_off`; journal **Dr 5100 Inventory losses / Cr 1200 Inventory**; a `SupplierIssue` is opened when the cause is a supplier cause (`manufacturing_defect`, `transit_damage`, `wrong_item`) and the product has a purchase history.

## Steps 31-32 — Credit notes and refund execution
- Credit notes and VAT reversal continue to use `services.credit_note` (Steps 12/21/23), keeping the original invoice unchanged and recording approval links.
- Refund timer and duplicate control are covered by `record_refund` (Step 32): the same reference cannot create a second outflow, and a different reference on a paid cancellation is rejected.
- Dashboard `refund_due` lists pending cancellations for the owner.

## Step 33 — Branding request, design versions and file controls
- `create_branding_job` requires an item description and stores front/back on each `DesignVersion`.
- `submit_design_version` requires both front and back descriptions and at least one of logo file or design text. Each submission gets the next sequential version number and is never edited.
- Approval locks the exact version; another version cannot be approved afterwards.
- Notes/files are internal by default; customer visibility requires an explicit `visibility="customer"` value.

## Step 34 — Branding proposal, meetings, price lock and deposits
- `update_branding_price` edits price/discount only before approval. Discounts need `discount.give` (owner only per G-10).
- `approve_design_version` sets the approved version, `locked_at`, and the approved statuses. Price is frozen after that.
- `record_job_meeting` stores date/time, attendees, agreement and visibility (default internal).
- A job deposit posts **Dr 1000 cash, 1010 M-Pesa or 1020 bank / Cr 2100 Customer deposits**, using `payment_method` (default cash).

## Step 35 — Branding production, WIP, delivery and cancellation
- `start_branding_production(user, job, items=[(product, qty), ...])` consumes plain stock FIFO (`source_type=branding_wip`) and posts **Dr 1200–... → 1250 WIP / Cr 1200 Inventory** at FIFO cost. Production requires an approved design version.
- `record_job_cost(user, job, "printer_charge", amount)` (permission `cost.view`) posts **Dr 1250 WIP / Cr 1000 Cash** and increases job WIP once.
- `deliver_branding_job` requires `in_production`, posts revenue (deposit from **2100**, remainder to **1100**, credit **4000**) and moves total WIP cost to COGS (**5000 / 1250**).
- `cancel_branding_job(user, job, reason, amount_charged)` posts any agreed kept amount as sales and moves job WIP to COGS so the loss is visible. Printer identity and cost payloads require `cost.view`.

## Step 36 — Expense entry and accounting
- `record_expense(user, category, account, amount, method, reference, occurred_at, note)` requires `expense.record` (owner/admin only; staff denied at service and API).
- Whole-KES positive amount, active **expense-type** account, method `cash`, `mpesa` or `bank`.
- Posts **Dr expense account / Cr 1000, 1010 or 1020** in the same transaction as the `Expense` row. Locked periods are rejected by the journal posting service.
- API: `GET/POST /api/ledger/expenses/`.
