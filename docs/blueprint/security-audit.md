# Step 43 — Security and privacy audit record

## Automated checks run in this repository
| Check | Command | Result |
| --- | --- | --- |
| Django system check | `python manage.py check --settings=config.settings_test` | `System check identified no issues (0 silenced).` |
| Migration drift | `python manage.py makemigrations --check --dry-run --settings=config.settings_test` | `No changes detected.` |
| Role isolation and RBAC | `pytest -q ledger/tests/test_step09_rbac.py` | Pass (owner/admin/staff/delivery/customer boundaries). |
| API permission and validation tests | `pytest -q ledger/tests/test_api.py` | Pass. |
| Portal isolation | `pytest -q ledger/tests/test_step24_portal.py ledger/tests/test_step25_portal_orders.py` | Pass. |
| Secrets in repository | `git grep` patterns for tokens/passwords in tracked files | No credentials committed; secrets come from environment variables. |
| Lint on new backend files | `ruff check ledger/reports.py ledger/tests/test_step*.py ledger/urls.py` | All checks passed. |

## Controls verified in code
- **Authentication and sessions**: `ledger/auth.py` session authentication with CSRF check on login/reset, rate-limited login attempts, password reset codes, optional two-step code for owner/admin.
- **RBAC**: every API view is wrapped with `ledger_view(...)` permission decorators backed by the database matrix (`permissions.py`). Deny by default.
- **Confidentiality**: cost/supplier fields are gated by `cost.view` / `supplier.view`; staff lack both. Branding job costs are omitted from payloads unless `cost.view`. Delivery payloads contain no prices or costs. Portal endpoints return own data only.
- **Object ownership**: customer portal views use `auth.customer_for_user` and check ownership; delivery views use `delivery_scope`.
- **Immutability and audit**: `ProtectedModel` blocks edits/deletes of journal entries, journal lines, audit logs and other posted records. `journal.post_journal` enforces balance, active accounts and idempotency.
- **File access**: uploads are stored under private paths and served through permission-checked upload views; no public media URL exposes private branding or expense receipts.
- **Error handling**: `handles_errors` returns plain messages without stack traces; settings set `DEBUG` off outside test/development.
- **Financial writes**: expenses, deposits, refunds and job costs post through the central journal service in the same transaction as the source record.

## Completion-pass checks (report downloads, scheduling and owner UI)
| Check | Result |
| --- | --- |
| Full backend regression | **288 passed, 1 warning, exit 0** (347.03 s) |
| Report download path safety | Missing files and paths outside `MEDIA_ROOT/reports` return 404; tests cover permission denial |
| Owner-only actions | Refund dialog uses `refund.approve`; approval queue uses `stock.event.approve`; staff still denied by API tests |
| Secret pattern scan | No credential assignments in tracked source |
| Changed backend lint | Ruff clean on changed files |
| Dashboard | ESLint clean, 37 tests passed, production build exit 0 |
| Public website | `python frontend/build.py` exit 0, 21 pages |

## Items that need the live environment (owner / operations)
- Dependency vulnerability scan against the locked production image (`pip-audit` / image scanner) and secret scan of build logs.
- HTTPS, secure cookies, CORS/CSRF production headers, rate-limit tuning behind the real reverse proxy.
- Penetration-style manual checks (ZAP/Burp) against the staging URL; no critical or high finding may remain open before release.
- Log review for PII/secret leakage from the running service.
