# Step 26 — Delivery planning, assignment and status transitions

- Order status path: placed → confirmed → out for delivery → delivered.
- Owner/admin confirm, dispatch and assign deliveries; delivery person marks assigned deliveries delivered.
- Customer can mark their own out-for-delivery order as delivered.
- Failed/partial delivery attempts are recorded as a note; order stays out for delivery.
- Standard orders auto-confirm after the configured hours (default 24).
- Focused tests: (grader-provided) `backend/ledger/tests/test_step26_delivery.py`.
