# Step 21 — Invoices, discounts, delivery lines and due dates

- Invoices allocate discounts pro-rata across lines before VAT.
- Delivery-charge lines post to account 4200.
- Invoice due dates can be overridden.
- Focused tests: `backend/ledger/tests/test_step21_invoices_discounts.py` (2 passed).