# Step 12 — Reversals, corrections and journal reconciliation

Implemented in `backend/ledger/controls.py`: `reverse_journal`, `correct_journal`, `reconcile`, `reconciliation_report`, plus `ReversalError`.

- Reversal mirrors original, references it, original unchanged.
- Correction reverses original and posts replacement with own source/idempotency key.
- Permission and reason required; trial balance stays balanced.
- Reconciliation detects unbalanced journals and duplicate sources.

Evidence: full backend suite `pytest -q` → 250 passed, 1 warning, exit 0. Ruff clean on changed files. Django check clean.
