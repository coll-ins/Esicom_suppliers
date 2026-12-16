# Steps 37-39 — Reports, KRA exports and owner dashboard

Implementation: `backend/ledger/reports.py`, endpoints in `backend/ledger/api.py`/`urls.py`.
Focused tests: `backend/ledger/tests/test_step37_to_39.py`.

## Step 37 — Daily, weekly and monthly reports
- `generate_daily_report(user, day, corrected_of=None)` writes `reports/YYYY-MM/week-NN/daily-YYYY-MM-DD.csv` and records an immutable `ReportRun`.
- `generate_weekly_report(user, week_start, corrected_of=None)` aligns any date to **Sunday-Saturday**; the archive path and `ReportRun` period use the Sunday start date.
- `generate_monthly_report(user, month, corrected_of=None)` writes `reports/YYYY-MM/monthly-YYYY-MM.csv`, includes sales, VAT, credit notes, money received, expenses, COGS, receivables and inventory value, and locks the accounting month through `accounting.record_report_run`.
- A second original for the same kind/period is rejected; corrections link `corrected_of` and leave the original row in place.
- API: `GET /api/ledger/reports/`, `POST /api/ledger/reports/generate/` with `{kind, period, corrected_of}`.
- Email: `emails.send_report_ready(run, to)` sends the monthly notice to the configured owner address.

## Step 38 — KRA returns pack (Excel/CSV)
- `sales_export_rows` / `vat_summary_rows` / `purchase_export_rows` build exports from transaction snapshots (invoice/credit note/purchase rows), not current product settings.
- CSV and minimal XLSX (no extra dependency) are produced by `kra_sales_export`, `kra_vat_export`, `kra_purchases_export`.
- Customer KRA PIN and supplier KRA PIN are left blank when not provided. Credit notes are subtracted in the period they were issued.
- No eTIMS or automated KRA submission is implemented.
- API (permission `report.view`): `GET /api/ledger/kra/sales/`, `/kra/vat/`, `/kra/purchases/` with `?from=&to=&format=csv|xlsx`.

## Step 39 — Owner dashboard, alerts and queues
- `reports.owner_dashboard()` returns: today's sales, today's payments by method, customer balances, overdue amount and count, cash/M-Pesa/bank account balances from the ledger, customer deposits, low-stock list, pending approvals, pending returns, refund-due list and total, return write-offs, open supplier issues, backorders to buy, open branding jobs and pending stock events.
- API: `GET /api/ledger/dashboard/` (permission `report.view`; staff denied).
- Email helpers in `backend/ledger/emails.py`: `send_order_received`, `send_design_event`, `send_credit_limit_alert` (owner only), `send_low_stock_alert`, `send_refund_due`, `send_report_ready`. Internal notices go to the team/owner only; no customer overdue reminder is added.
