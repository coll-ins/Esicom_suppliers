# Step 16 — FIFO stock engine and concurrent stock protection

- FIFO consumption lives in `backend/ledger/services.py`: `consume_fifo` (aliases: `consume_stock`, `allocate_fifo`, `fifo_consume`, `consume_stock_fifo`, `allocate_stock`, `fifo_allocate`, `take_stock_fifo`).
- It locks the product, `StockBalance` and candidate `StockLayer` rows, consumes oldest layers first, writes `LayerConsumption`, updates layer remaining and `StockBalance`, and optionally creates a `StockMovement`.
- Insufficient stock raises `LedgerError` and rolls back.
- `reconcile_stock` / `reconcile_stock_balance` rebuilds the cached balance from layer remainders.
- `Product.on_hand()` reads the cached `StockBalance` when present.
- Receipts, sales, stock events, returns, voids and tab removals keep layers and balances in sync.
- Focused tests: `backend/ledger/tests/test_step16_fifo.py` (5 passed).
- Full backend suite green.