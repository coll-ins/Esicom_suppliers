# Steps 37-39 — Reports, KRA exports and owner dashboard

Implementation: `backend/ledger/reports.py`, endpoints in `backend/ledger/api.py`/`urls.py`.
Focused tests: `backend/ledger/tests/test_step37_to_39.py`.

## Step 37 — Daily, weekly and monthly reports
- `generate_daily_report(user, day, corrected_of=None)` writes `reports/YYYY-MM/week-NN/daily-YYYY-MM-DD.csv` and records an immutable `ReportRun`.
- `generate_weekly_report(user, week_start, corrected_of=None)` aligns any date to **Sunday-Saturday**; the archive path and `ReportRun` period use the Sunday start date.
- `generate_monthly_report(user, month, corrected_of=None)` writes `reports/YYYY-MM/monthly-YYYY-MM.csv`, includes sales, VAT, credit notes, money received, expenses, COGS, receivables and inventory value, and locks the accounting month through `accounting.record_report_run`.
- A second original for the same kind/period is rejected; corrections link `corrected_of` and leave the original row in place.
- API: `GET /api/ledger/reports/`, `POST /api/ledger/reports/generate/` with `{kind, period, corrected_of}`, `GET /api/ledger/reports/<id>/download/` (permission `report.view`) returns the saved CSV as an attachment. The download handler rejects missing files and paths outside `MEDIA_ROOT/reports`.
- Dashboard: the Reports Archive table shows the file name with a Download link for each saved daily, weekly or monthly report, plus an **Emailed** column that shows the `emailed_at` date or "Not emailed".
- Email: `emails.send_report_ready(run, to=None)` attaches the saved report file and sends it to owner accounts (plus the configured `LEDGER_OWNER_EMAIL` fallback).
- Scheduling (`jobs.run_scheduled_jobs`, also called by `run_daily_jobs` and middleware) uses Africa/Nairobi: daily report at 20:00, weekly report for the completed Sunday-Saturday week on Sunday at 20:00, and monthly report for the previous month on the 1st at 08:00 (which locks that month). Weekly and monthly reports are emailed to the owner; `ReportRun.emailed_at` is set only after a successful send. Failed report jobs alert the owner email (throttled to avoid repeat spam).
- Refund-due reminders (`jobs.send_refund_due_reminders`) email the owner once per day for each cancelled paid order with a pending refund. The message shows the 24-hour deadline and marks it as passed when overdue. Reminders stop after `record_refund` marks the refund paid.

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
