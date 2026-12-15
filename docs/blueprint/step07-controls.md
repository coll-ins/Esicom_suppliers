# Step 07 — Audit log, idempotency, document sequences and immutable records

Date: 2026-12-15. Branch: `freebuff/use-esicom-repo-with-my-credentials`.

## What was built

### Shared audit service (`backend/ledger/services.py`)

- `audit(user, action, entity, entity_id, summary, before=, after=, reason=, role=)` writes one audit event.
- `audit_log` now stores actor, role, action, object type/id, timestamp, before value, after value, reason and request ID.
- `RequestIdMiddleware` sets a request ID for every request and returns it in the `X-Request-Id` response header. The audit service reads it from request context.
- Key actions pass before/after values: product create/update, customer create/update, settings update, document issue/update/void, payment record/void, refund, credit note, tab actions, user remove/restore, lead update.
- Audit writes run in the same transaction as the action for key service paths. An audit failure raises and rolls the action back.

### Request idempotency (`backend/ledger/api.py`, `RequestKey`)

- Each retryable write uses an `Idempotency-Key` scoped per user with a unique constraint on `(user, key)`.
- `RequestKey.fingerprint` stores a SHA-256 of method, path and request payload.
- Same key + same payload returns the original response and does not save again.
- Same key + different payload returns HTTP 409 and writes an `idempotency_conflict` audit event.
- The idempotency check runs inside the same transaction as the write.

### Document sequences (G-16)

- Approved prefixes in one list (`money.NUMBER_TYPES`): `INV`, `RCP`, `QTN`, `CN`, `PUR`, `JOB`, `ORD`, `RET`, `JRN`.
- Format: `ESI-<TYPE>-<YEAR>-<NUMBER>` (for example `ESI-INV-2026-0001`, `ESI-JRN-2026-0001`).
- Sequence rows are locked and increment inside the transaction. A failed transaction rolls the counter back.
- Unknown prefixes are rejected before any sequence row is created.

### Immutable records and reversal links

- `backend/ledger/immutability.py` adds `ProtectedModel`, `ProtectedQuerySet`, `ProtectedManager` and `ImmutableRecordError`.
- Protected posted records: `Document`, `DocumentLine`, `Payment`, `SaleLine`, `StockMovement`, `Refund`, `AuditLog`, `Purchase`, `PurchaseLine`, `StockLayer`, `LayerConsumption`, `StockEvent`, `JournalEntry`, `JournalLine`, `Expense`, `ReportRun`.
- Editing a protected field or deleting a record raises `ImmutableRecordError` through model save, instance delete, queryset update and queryset delete.
- Only approved transitions are allowed: void flags on documents/payments, invoice/tab link and void flag on sale lines, remaining stock quantity on stock layers, status fields on stock events, emailed time on report runs, non-money document fields (eTIMS number and part-payment flag).
- `JournalEntry` rejects self-reversal and has a unique constraint for one reversal per original entry.
- `controls.reverse_journal(original, user, reason)` creates a new balanced entry with swapped debit/credit lines, links `reversal_of` to the original and returns the existing reversal on retry. The original stays unchanged.

### Migration

- Name: `ledger.0006_step07_controls`
- Depends on: `ledger.0005_blueprint_schema`
- Operations: add audit fields (`role`, `before`, `after`, `reason`, `request_id`); add `requestkey.fingerprint`; change `requestkey.key` to non-unique with unique `(user, key)`; add `one_reversal_per_journal` on `journal_entry`. All operations are additive or reversible. No data is deleted.

## Test evidence

Command: `cd backend && .venv/Scripts/python.exe -m pytest -q ledger/tests/test_step07_controls.py`
Result: **11 passed** (exit 0, 41.44s).

Tests cover:
- Audit event has actor, role, action, object, before/after, reason and timestamp.
- API product update writes before/after values, role and matching request ID.
- Document void audit carries before/after and reason.
- Audit failure rolls back sale, stock and invoice records.
- Same idempotency key + same payload returns the original result with no duplicate invoice or stock change.
- Same key + different payload returns 409, creates no record and writes an `idempotency_conflict` audit event.
- Same key is allowed for a different user.
- Posted document, line, payment, refund and stock movement records reject edit and delete through instance, queryset and API paths; void flags still work.
- Journal reversal links to the original, swaps debit/credit, preserves the original, retries idempotently, cannot reverse itself, and blocks a second reversal by constraint.
- All nine G-16 numbering prefixes format per year and reject unknown types.
- Failed transaction rolls back a sequence counter.

Other checks:
- `manage.py makemigrations --check --dry-run --settings=config.settings_test` → `No changes detected` (exit 0).
- `manage.py check --settings=config.settings_test` → `System check identified no issues (0 silenced).` (exit 0).
- Ruff on changed ledger files → `All checks passed!`.

## Step 06 review note

Re-read Step 06 schema and migration. The 34 tables map one-to-one to Appendix D with no extra abstraction. One small tidy: the supplier test fixture no longer uses a timestamp suffix (each test runs in its own transaction). Schema and migration are unchanged.
