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

## Completion-pass verification — 2026-12-17
| Check | Result |
| --- | --- |
| Full backend suite | **326 passed, 1 warning, exit 0** (1620.23 s). The warning is WeasyPrint's HarfBuzz-Subset deprecation notice. |
| Dashboard | **37 tests passed**; ESLint passed; Vite 7.3.8 production build passed; `npm audit` reports **0 vulnerabilities**. React Router and the Vite/Vitest toolchain were updated to patched, compatible versions. |
| Public website + embedded dashboard | `python frontend/build.py` passed and produced 21 HTML pages with local photography. Vite leaves four `/dashboard/fonts/...` public URLs for runtime resolution; verify those URLs on the deployed site. |
| Django and migration checks | `manage.py check` reports no issues; `makemigrations --check --dry-run` reports no changes. |
| Focused Python lint | Ruff passed on `quotes/views.py`, `quotes/tests.py`, `ledger/emails.py`, and `ledger/tests/test_step22_payments.py`. Broader changed-file Ruff still reports findings in pre-existing lines of `ledger/api.py` and `ledger/services.py`; those were not rewritten as part of this change. |
| Python dependency audit | Not run: `pip-audit` is not installed in this environment. Run the scanner against the exact production image before release. |
| Upload path | App validation accepts up to 200 MB and the staging runbook specifies the synthetic 200 MB browser-to-disk test. Actual Vercel/Render routing and recipient delivery were not exercised here. |

The upload code reports whether the email service accepted its notification. It does not promise recipient delivery within two seconds. Files above 15 MB are not email attachments; the email points staff to private, authenticated dashboard access. A staging test must validate the deployment's 120-second Vercel external-proxy limit, connection behavior and persistent-disk capacity.
