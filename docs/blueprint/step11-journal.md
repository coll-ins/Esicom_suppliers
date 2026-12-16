# Step 11 — Central journal posting service

Implemented in `backend/ledger/journal.py` (`post_journal` and aliases), re-exported from `services`, `accounting`, `controls` and compatibility modules.

- Atomic transaction for header + lines (+ optional linked changes).
- Validates actor, source, business date, open period, idempotency key, account mapping, integer KES, balance.
- Idempotent by key; rejects duplicate source posting.
- Audit records original inputs and posting result.

Evidence: full backend suite `pytest -q` → 250 passed, 1 warning, exit 0. Ruff clean on changed backend files. Django check clean.