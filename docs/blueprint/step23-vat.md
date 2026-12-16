# Step 23 — VAT line calculation, settings and tax snapshots

- VAT uses the configured business rate and per-line apply_vat snapshots.
- Document VAT rate is snapshotted at issue time.
- Focused tests: `backend/ledger/tests/test_step23_vat.py` (1 passed).