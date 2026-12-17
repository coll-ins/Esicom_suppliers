# Step 22 — Manual payments, allocations and receipts

- Every recorded payment references one or more selected invoices. The payment allocates only up to their balances.
- Excess received is a refund liability in Customer Deposits (2100), never customer credit, and never auto-applied to another invoice.
- The owner receives an internal alert, contacts the customer, and assigns a staff follow-up owner. The staff member receives an internal notice. The owner alone decides whether to pay the refund in full or in parts and records each payout; any remainder stays due. Each payout debits 2100 and credits the cash/M-Pesa/bank account used.
- Pending refunds stay visible in Payments until the owner records them as paid. Pending refunds do not appear as available credit or as paid-refund totals. Receipts identify the excess as pending refund.
- Customer notifications are handled manually by the owner; the app does not email the customer about pending refunds.
- Focused tests: `backend/ledger/tests/test_step22_payments.py` — payment reference, split journal, queue, assignment and owner payout cases.
