# Step 09 — Role-based access control and approval workflow

Date: 2026-12-15. Branch: `freebuff/go-on-from-where-we-left-off` (rebased onto `main` at `82d0171`).

## What was built

### Database-backed roles and permissions

- `backend/ledger/permissions.py` defines six roles (`owner`, `admin`, `staff`, `delivery`, `customer`, `walk_in`) and 30 permission codenames.
- Migration `0008_step09_rbac` seeds the `role` and `permission` tables, the owner-only `SystemSetting` key `role_permissions` (default matrix) and `user_role` rows for existing internal and customer accounts. It is reversible and changes no columns.
- `assign_role()` keeps `user_role` rows in step with the role when the owner adds a user and when a customer signs up.
- Every check reads the live database matrix. Changing `role_permissions` in the database changes access immediately (tested).
- `GET /api/ledger/permissions/` (owner only) returns the roles, permission catalogue and current matrix.
- `/api/ledger/auth/me/`, login and customer login return the caller's `permissions` list so the dashboard hides controls the role cannot use. Hiding a control never replaces the server check.

### Permission matrix (G-09, G-10, G-25, Part 6.1 and 4.6)

| Capability | Permission | Owner | Admin | Staff | Delivery | Customer |
| --- | --- | --- | --- | --- | --- | --- |
| Manage users and roles | `users.manage` | Yes | No | No | No | No |
| Owner-reserved settings | `settings.manage` | Yes | No | No | No | No |
| Add products and change selling price | `price.change` | Yes | No | No | No | No |
| Give discounts | `discount.give` | Yes | No | No | No | No |
| View cost / supplier / printer data | `cost.view`, `supplier.view` | Yes | Yes | No | No | No |
| Record sales, quotations, tabs, documents, leads, uploads | `sale.record` | Yes | Yes | Yes | No | No |
| Void documents/payments, credit notes | `document.void` | Yes | Yes | Only if owner allows staff void | No | No |
| Record payments and receipts | `payment.record` | Yes | Yes | Yes | No | No |
| Record expenses (G-23) | `expense.record` | Yes | Yes | No | No | No |
| Return inspections | `return.inspect` | Yes | Yes | Yes | No | No |
| Stock view / receive | `stock.view`, `stock.receive` | Yes | Yes | Yes | No | No |
| Stock events (internal use, damaged, missing, count difference) | `stock.event.create` | Yes | Yes | Yes (pending) | No | No |
| Post stock events immediately | `stock.event.post` | Yes | Yes | No | No | No |
| Approve/reject staff stock events | `stock.event.approve` | Yes | No | No | No | No |
| Dashboard, money, aging, sales, VAT reports | `report.view` | Yes | Yes | No | No | No |
| Profit report | `report.profit` | Yes | Yes | No | No | No |
| Audit history view/export (G-25) | `audit.view` | Yes | Yes | No | No | No |
| Change credit limit and terms (G-10) | `credit_limit.change` | Yes | No | No | No | No |
| Approve refunds (G-10) | `refund.approve` | Yes | No | No | No | No |
| Reopen periods, change account mappings, override delivery charge (G-10) | `period.reopen`, `account_mapping.change`, `delivery_charge.override` | Yes | No | No | No | No |
| All deliveries | `delivery.view_all` | Yes | Yes | No | No | No |
| Assigned deliveries and mark Delivered | `delivery.view_assigned`, `delivery.mark_delivered` | Yes | Yes | Assigned only | Assigned only | No |
| Back-date any date / up to 7 days | `backdate.any` / `backdate.7days` | Yes | Yes | 7 days | No | No |
| Customer portal, own profile and records | `portal.self` | No | No | No | No | Yes |

Admin is denied every G-10 reserved action above. Admin may view cost data and view/export audit history as recorded in G-25 and the test plan. Selling price stays owner-only.

### Server-side enforcement

- `ledger_view(..., perm="...")` applies a DRF permission class that checks the database matrix for every `/api/ledger/` endpoint. Owner-only endpoints (`users/`, `settings/`, `permissions/`, `refund/`) also stay owner-only.
- Staff can no longer create products, change selling price, edit product details other than VAT exempt when the owner allows it, see costs, read company reports, read audit history, void without the owner's setting, refund credit, or reach approvals.
- Admin can post stock events immediately, void/credit-note documents, view reports/profit/cost/audit, but cannot manage users/settings, change prices, credit limits, refunds, discounts, approve stock events or change reserved mappings.
- Delivery role is denied every internal endpoint. `GET /api/ledger/deliveries/` returns only orders assigned to that delivery person (or staff); owner/admin see all. The payload has customer name, phone, address, area, requested date, status, note and item descriptions/quantities only — no prices, charges, discounts or costs. `POST /api/ledger/deliveries/<id>/delivered/` returns 404 for another person's order, marks the caller's own delivery Delivered with `delivery_confirmed_by=company` and writes an audit event.
- Customer sessions use `PortalSessionAuthentication` and `IsCustomerAccount`. `GET /api/ledger/portal/me/` returns the caller's own profile only (no balance, credit limit or other customer data) and has no parameter to reach another customer. Customers get 403 on every internal endpoint.
- `permissions.customer_owns(user, obj)` is the shared object-scope check for own profile, orders, invoices, receipts, returns and branding jobs (used by later portal steps).
- Dashboard navigation and routes now read `me.permissions`: staff lose Home/Reports/Audit/Settings, admin keeps Reports/Audit but loses Settings, and a second check is made in the server.

### Staff approval workflow (R-2.1-06, R-2.4-05)

- `POST /api/ledger/stock-events/` accepts `product_id`, `kind` (`business_internal_use`, `personal_internal_use`, `damaged`, `missing`, `count_difference`), `qty` and `note`.
- Owner/admin entries post immediately: a `StockEvent` (posted) and a `StockMovement` (take-out) are created, stock falls, the action is audited (`action=post`, role owner/admin).
- Staff entries create a pending `StockEvent` and a pending `ApprovalRequest` and write two audit events (`request` on the stock event, `approval_request` on the request). Stock and stock movements are unchanged.
- `GET /api/ledger/stock-events/` lists all events for owner/admin and only the caller's own events for staff. Stock is checked against quantity when the request is made.
- `GET /api/ledger/approvals/` and `POST /api/ledger/approvals/<id>/decide/` (`decision=approve|reject`, optional `reason`) are owner-only via `stock.event.approve`; admin gets 403.
- Approval locks the request and event, re-checks stock, creates the take-out movement, changes event to posted and request to approved, records the deciding owner and reason, and writes an `approve` audit event. Rejection changes both to rejected with no stock change and writes a `reject` audit event. A second decision is rejected. If stock fell below the requested quantity before approval, approval fails cleanly and the request stays pending.
- The existing Take out form (`POST /api/ledger/products/<id>/take-out/`) now goes through the same workflow: owner/admin post immediately; staff get a pending approval and no stock change.

### Staff return inspections (R-2.1-07)

- `POST /api/ledger/return-lines/<id>/inspect/` with `outcome` (`passed` or `faulty`), approved `cause` (G-04 list) and optional `note`.
- Allowed for owner/admin/staff (`return.inspect`); delivery and customer get 403.
- The `ReturnInspection` is saved immediately, the inspector is recorded, and an `inspect` audit event is written with the role and before/after values. A second inspection of the same line is rejected. Stock and journal effects remain for Step 30.

### Migration

- Name: `ledger.0008_step09_rbac`
- Depends on: `ledger.0007_step08_auth`
- Operations: data only — seeds roles, permissions, default `role_permissions` setting and `user_role` links; reverse removes seeded rows. No table or column change.

## Test evidence

Command: `cd backend && python -m pytest -q ledger/tests/test_step09_rbac.py`
Result: **11 passed** (exit 0, 233.62s).

Tests cover:

- Roles, permission catalogue, default matrix and `user_role` rows exist in the database; owner-only matrix endpoint.
- Owner creating a user stores the `user_role` row and returns permissions.
- Admin allowed actions (reports, dashboard, profit, audit view, cost view, product detail edit, void) and G-09/G-10 denials (users, settings, price, product creation, credit limit, refund, approvals, reserved permission codenames).
- Staff allowed actions (sale, customers, documents, buy list) and denials/no-leak checks (no cost on list/detail/movements, no price edit, no product creation, no reports/home/alerts/audit/users/settings/approvals, no discounts/expenses by permission, void only when owner allows).
- Changing the database `role_permissions` setting changes access immediately.
- Staff stock event stays pending with no stock movement, owner approves and stock falls, repeat decision rejected, owner/admin immediate posting audited.
- Rejected event leaves stock unchanged; approval when stock fell below quantity fails cleanly and leaves request pending.
- Staff Take out endpoint creates a pending request; owner posts immediately.
- Staff return inspection posts immediately and is audited; invalid cause and duplicate inspection rejected; delivery denied.
- Delivery person sees only their assigned delivery, payload has no prices/costs/discounts, cannot view or mark another person's delivery (404), marks own delivered with audit; staff sees assigned only; owner sees all.
- Customer portal profile scope (own only, no balance/credit fields), no internal endpoint access, and `customer_owns` object scope for profile, invoice, order, return case and branding job.

Other checks:

- `manage.py check --settings=config.settings_test` → `System check identified no issues (0 silenced).`
- `manage.py makemigrations --check --dry-run --settings=config.settings_test` → `No changes detected`.
- Ruff on changed backend files → `All checks passed!`.
- Dashboard: `npm test` → **30 passed** (including 5 new permission UI tests); `npm run lint` → clean; `npm run build` → exit 0.
- Full backend suite: `python -m pytest -q` → exit 0; **241 passed**, 1 warning in 1073.97s. The 8 baseline WeasyPrint/Pango failures were cleared by installing GTK3 Runtime for Windows and setting `WEASYPRINT_DLL_DIRECTORIES`; no tests were skipped.
