# Step 18 — Customer profiles, credit eligibility and credit limits

- Customer records now track `pay_first`, `credit_eligible`, `credit_blocked`, approval and block history.
- Self-registered customers start pay-first and are not credit eligible.
- Owner-only services approve, block and unblock customer credit with audit entries.
- `can_extend_credit()` combines active status, eligibility, pay-first and blocked state.
- Credit limit alert behavior remains in place for crossed limits.
- Focused tests: `backend/ledger/tests/test_step18_customers_credit.py` (3 passed).