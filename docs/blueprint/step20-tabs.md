# Step 20 — Customer tabs and one-open-tab rule

- Tab sales reuse the single open tab per customer.
- Billing a tab posts a sale journal and leaves the tab open unless closed.
- Closing a tab finalises unbilled items and allows a new tab later.
- Focused tests: `backend/ledger/tests/test_step20_tabs.py` (1 passed).