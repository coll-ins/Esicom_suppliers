# Step 10 — Chart of accounts and accounting-period controls

Date: 2026-12-15. Branch: `freebuff/go-on-from-where-we-left-off`.

## What was built

### Chart of accounts

- `backend/ledger/accounting.py` defines the Appendix A chart with the exact 23 codes, names and types.
- Migration `0009_step10_accounts` seeds those accounts. It is data-only and reversible. No account is added beyond Appendix A: G-02 and G-03 keep the supplied list, so there is no input VAT account and no separate refund-payable account.
- `GET /api/ledger/accounts/` lists the accounts. `GET /api/ledger/accounts/export/` returns the CSV chart export (`code,name,type,active`). Both need `report.view` (owner and admin); staff get 403.
- `JournalLine.save()` checks that a new posting uses an active account. `accounting.require_active_account()` is the shared check for later posting code.

### Accounting periods

- `AccountingPeriod` already existed from Step 06 (`month`, `status`, `locked_at`, `reopened_by`, `reopen_reason`, `reopened_at`).
- `accounting.lock_month(month, ...)` creates or updates the month row and sets it Locked. It writes an audit event (`action=lock`, `entity=accounting_period`).
- `accounting.reopen_period(period, user, reason)` needs the owner-only `period.reopen` permission, a mandatory reason of at least 3 characters, and writes an audit event with before/after values and the reason. Admin and staff are denied. `GET /api/ledger/periods/` lists periods for owner/admin.
- `POST /api/ledger/periods/<month>/lock/` lets the owner lock a month. `POST /api/ledger/periods/<pk>/reopen/` lets the owner reopen a locked month with a reason.
- `accounting.record_report_run(kind, period, file_path, user, corrected_of=None)` saves a new immutable `ReportRun`. Generating a monthly report locks that month. Viewing reports does not lock anything. A second original for the same kind and period is rejected; a correction is created beside the original with `corrected_of` and the original row is never changed. Step 37 will call this helper with the real report files.

### Period guard on back-dated payments

- `accounting.ensure_open()` rejects a write whose month is locked.
- `accounting.ensure_backdated_period_open()` rejects a back-dated write when its month is locked, but leaves payments recorded in the current period available. `services.record_payment()` calls it for every payment, so the API and direct service calls both reject a back-dated payment in a locked month while payments in the current open period still work.

## Test evidence

Command: `cd backend && python -m pytest -q ledger/tests/test_step10_accounting.py`
Result: **9 passed** (exit 0, 63.30s).

Tests cover:

- Exact Appendix A codes, names and types; 23 unique codes; no G-02/G-03 additions; all seeded accounts active.
- Chart listing and CSV export; admin read allowed; staff denied.
- Inactive account rejected for new journal lines and by the shared helper; active account accepted.
- Viewing money, sales and VAT reports does not lock or create a period.
- Monthly report generation locks the month, writes lock and report audit events, rejects a duplicate original, allows a correction that links to the unchanged original, and rejects a correction for a different kind/period.
- Locked month rejects a back-dated payment through the API and direct service, while viewing reports and recording a payment in the current period still work.
- Owner reopen needs a reason, writes the reopen audit record with before/after values, sets the reopen fields, rejects reopening an open period, and denies admin and staff; owner lock endpoint works and admin is denied.
- Migration `0009_step10_accounts` reverses to no accounts and seeds the same 23 accounts again.

Other checks:

- `manage.py check --settings=config.settings_test` → `System check identified no issues (0 silenced).`
- `manage.py makemigrations --check --dry-run --settings=config.settings_test` → `No changes detected`.
- Ruff on changed backend files → `All checks passed!`.
- Full backend suite: `python -m pytest -q` → exit 0; **250 passed**, 1 warning in 1629.76s (0:27:09).
- Dashboard: `npm test` → **30 passed**; `npm run lint` → clean; `npm run build` → exit 0.
