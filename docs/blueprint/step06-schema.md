# Step 06 — Schema and migration evidence

Date: 2026-12-15. Branch: `freebuff/use-esicom-repo-with-my-credentials`.

## Migration

- Name: `ledger.0005_blueprint_schema` (`backend/ledger/migrations/0005_blueprint_schema.py`)
- Depends on: `ledger.0004_product_pack_size`
- Type: additive only (CreateModel, AddField, AddConstraint, AddIndex). No table drop, no data delete, no column removal.
- Reverse: automatic reverse of every operation (drops only the added tables/constraints/columns). Existing tables and rows are not touched.

## Existing tables preserved

All existing ledger tables stay in place: customer, tab, saleline, product, stockmovement, document, documentline, payment, paymentallocation, refund, sequence, remindersent, profile, loginattempt, passwordresetcode, auditlog, requestkey, alert, jobrun. `quotes` app tables (including quote_request as `quotes_quoterequest`) are untouched.

## Added columns on existing tables (Appendix D.3)

| Table | Column | Type / default |
| --- | --- | --- |
| sale_line | sold_at | DateTime, null allowed (legacy rows) |
| sale_line | apply_vat | Boolean, default False (VAT OFF, G-07) |
| stock_movement | occurred_at | DateTime, null allowed (legacy rows) |
| stock_movement | recorded_at | DateTime, default now |
| payment | paid_at | DateTime, null allowed |
| document_line | apply_vat | Boolean, default False |
| order_line (new table) | apply_vat | Boolean, default False |

## New tables (Appendix D.2)

Settings/roles/approvals: system_setting, role, permission, user_role, approval_request, product_price_history.
Suppliers/purchasing/stock: supplier, purchase, purchase_line, stock_layer, stock_balance, layer_consumption, stock_event.
Returns: return_case, return_line, return_inspection, supplier_issue.
Accounting: account, journal_entry, journal_line, accounting_period, expense.
Orders: sales_order, order_line, backorder_need, order_cancellation.
Branding: branding_job, design_version, job_meeting, job_file, job_cost.
Reports/future: report_run, daraja_transaction, payment_review_queue (Daraja disabled in Release 1).

## Constraints added (Appendix D.4)

- Money and quantity fields are integer types only; no float/decimal money or quantity fields.
- `stock_layer`: quantity_received > 0; quantity_remaining >= 0; quantity_remaining <= quantity_received.
- `stock_balance`: quantity_on_hand >= 0.
- `journal_line`: exactly one side (debit or credit) is positive.
- `journal_entry`: idempotency_key unique; source_type + source_id unique (one journal per source).
- `supplier`: name unique.
- `purchase`, `sales_order`, `branding_job`, `return_case`, `journal_entry`: unique document numbers.
- `design_version`: (job, version_number) unique; version_number > 0.
- `user_role`: (user, role) unique.
- `report_run`: one original per (kind, period); corrections link `corrected_of`.
- `purchase_line`, `stock_event`, `return_line`, `order_line`, `backorder_need`, `expense`, `job_cost`, `daraja_transaction`: positive quantity/amount checks.
- Existing one-open-tab constraint remains in place.

## Test evidence

Command: `cd backend && .venv/Scripts/python.exe -m pytest -q ledger/tests/test_step06_schema.py`
Result: **14 passed** (exit 0), 50.58s.

Tests run:
- Blueprint tables exist (34 tables) and existing tables are preserved (19 ledger tables + `quotes_quoterequest`).
- Required added columns exist on existing tables.
- Money fields are integer types only; quantity fields are whole numbers.
- Stock layer rejects negative remaining and over-consumed quantities (IntegrityError).
- Stock balance rejects negative quantity.
- Journal line rejects both-side and zero amounts.
- Journal entry rejects duplicate idempotency key and duplicate source.
- Design version number unique per job.
- Report run unique original per period; correction allowed with `corrected_of`.
- User role pair unique.
- Purchase number unique.
- Migration forward/reverse data preservation: migrated from `0004` to `0005`, created legacy Customer and Product at `0004` (row counts: 1 customer, 1 product), migrated forward, verified rows intact and new tables present; migrated back to `0004`, verified rows intact and new tables removed; migrated forward again to latest. Disposable test database (in-memory SQLite), not production.

Other checks:
- `manage.py makemigrations --check --dry-run --settings=config.settings_test` → `No changes detected` (exit 0).
- `manage.py check --settings=config.settings_test` → `System check identified no issues (0 silenced).`
- Ruff on changed Python files → clean (migrations excluded by `ruff.toml`).
