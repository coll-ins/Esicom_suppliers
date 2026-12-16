# Step 17 — Stock events, internal use and stock loss

- Stock events are created through `services.create_stock_event`.
- Owner/admin entries post immediately; staff entries wait for owner approval.
- Posting consumes FIFO stock, creates a `TAKE_OUT` stock movement, and posts a journal:
  - business internal use: debit `5200`, credit `1200`
  - personal internal use: debit `3200`, credit `1200`
  - damaged, missing and count difference: debit `5100`, credit `1200`
- Stock and journals are unchanged for pending or rejected events.
- Focused tests: `backend/ledger/tests/test_step17_stock_events.py` (4 passed).