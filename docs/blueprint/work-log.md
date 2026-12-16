# Work log — Blueprint Version 3 execution

## Source and workspace record

| Item | Value |
| --- | --- |
| Specification | Esicom_Suppliers_Full_Step_by_Step_Build_Blueprint_Version_3.docx |
| Blueprint version | 3 (15 December 2026), execution source of truth; Version 1 and Version 2 are superseded |
| Extracted-text SHA-256 | `c061ef7d5a73e2509d28597b6aabf1d41275e0b44bd6d3e252544fac8c547391` |
| Repository | `coll-ins/Esicom_suppliers` — `https://github.com/coll-ins/Esicom_suppliers.git` |
| Workspace | `C:/Users/ADMIN/.freebuff/worktrees/644aa23e/Esicom_suppliers` (Git worktree of `C:/Users/ADMIN/Documents/Esicom_suppliers`) |
| Working branch | `freebuff/use-esicom-repo-with-my-credentials` (based on `main` at `15bdbb6`) |
| Base branch | `main` at `15bdbb6` (`origin/main`) |
| Git identity | `coll-ins` / `mainacollins184@gmail.com` |
| Registers | `docs/blueprint/requirements-register.md`, `docs/blueprint/gate-register.md`, `docs/blueprint/work-log.md` |
| Execution date | 2026-12-15 |

Pre-existing work found and left untouched:
- Main checkout `C:/Users/ADMIN/Documents/Esicom_suppliers` is on `feature/phase-1-financial-integrity` (`e1ee8c1`) with many uncommitted modified files and untracked `docs/`, migrations `0005`/`0006` and `test_phase1_migration.py`. It was not modified, reset or stashed.
- Local branches `feature/phase-0a-test-isolation` (`b131e7c`) and `feature/phase-0b-postgres-backup-restore` (`e1ee8c1`) exist and were not changed.
- `feature/phase-1-financial-integrity` has two commits not on `main`: `1625234`, `e1ee8c1`.

## Step tracker

Status values: DONE, NOT DONE, NOT STARTED. The blueprint allows no step to start while an earlier step is NOT DONE.

| Step | Title | Status | Blocker / note |
| --- | --- | --- | --- |
| 00 | Read complete specification and initialise work log | DONE | Commit `c3d156f` |
| 01 | Repository pre-flight and preservation | DONE | Commit `c3d156f` |
| 02 | Technical discovery and architecture decision record | DONE | `docs/blueprint/architecture.md`; G-18 closed |
| 03 | Close implementation-blocking owner gates | DONE | All 30 gates closed by owner; `docs/blueprint/decision-log.md` |
| 04 | Requirements traceability and acceptance-test plan | DONE | `docs/blueprint/test-plan.md`; no gate-blocked tests |
| 05 | Application configuration, environments and safe secrets | DONE | Commit `315c598` |
| 06 | Database schema, constraints and migration baseline | DONE | `docs/blueprint/step06-schema.md`; migration `0005_blueprint_schema` |
| 07 | Audit log, idempotency, document sequences and immutable records | DONE | `docs/blueprint/step07-controls.md`; migration `0006_step07_controls` |
| 08 | Authentication, customer accounts and recovery | DONE | `docs/blueprint/step08-auth.md`; migration `0007_step08_auth` |
| 09 | Role-based access control and approval workflow | DONE | Commit `fd10864`; full suite 241 passed; fix `f4234c1` |
| 10 | Chart of accounts and accounting-period controls | DONE | Commit `26c4a40`; full suite 250 passed |
| 11 | Central journal posting service | DONE | Commit pending; full suite 250 passed |
| 12 | Reversals, corrections and journal reconciliation | DONE | Commit `c503f79`; full suite 250 passed |
| 13 | Product catalogue, unit rules and selling-price history | DONE | Commit `d87506b`; focused tests pass |
| 14 | Supplier records and confidentiality | DONE | Commit `fa93110`; focused tests pass |
| 15 | Purchasing and receipt of inventory | DONE | Commit `283010b`; focused tests pass |
| 16 | FIFO stock engine and concurrent stock protection | DONE | Commit pending; focused tests pass |
| 17 | Stock events, internal use and stock loss | DONE | Commit pending; focused tests pass |
| 18 | Customer profiles, credit eligibility and credit limits | DONE | Commit pending; focused tests pass |
| 19 | Counter sales and walk-in checkout | DONE | Commit pending; focused tests pass |
| 20 | Customer tabs and one-open-tab rule | DONE | Commit pending; focused tests pass |
| 21 | Invoices, discounts, delivery lines and due dates | DONE | Commit pending; focused tests pass |
| 22 | Manual payments, allocations and receipts | DONE | Commit pending; focused tests pass |
| 23 | VAT line calculation, settings and tax snapshots | DONE | Commit pending; focused tests pass |
| 24 | Customer portal account and catalogue visibility | DONE | Commit pending; focused tests pass |
| 25 | Portal order placement and confirmation | DONE | Commit pending; focused tests pass |
| 26 | Delivery planning, assignment and status transitions | DONE | Commit pending; smoke test passed |
| 27 | Backorder procurement and customer commitment | DONE | Commit pending; focused tests pass |
| 28 | Customer deposits and pre-delivery cancellation | DONE | `docs/blueprint/step28-36-payments-returns-branding.md`; focused tests pass |
| 29 | Return request window and return-case creation | DONE | `docs/blueprint/step28-36-payments-returns-branding.md`; focused tests pass |
| 30 | Return inspection and supplier issue | DONE | Passed stock back to original FIFO layer; faulty write-off and supplier issue tested |
| 31 | Credit notes and refund calculation | DONE | `credit_note` with VAT reversal from Steps 12/21/23; focused tests pass |
| 32 | Refund execution and 24-hour deadline control | DONE | `record_refund` owner-only, idempotent per reference; refund-due dashboard list |
| 33 | Branding request, design versions and file controls | DONE | Immutable sequential versions; logo or text required |
| 34 | Branding proposal, meetings, price lock and deposits | DONE | Price locked on approval; deposit to Customer deposits |
| 35 | Branding production, WIP, delivery and cancellation | DONE | FIFO to WIP, printer charge, delivery COGS, cancellation loss |
| 36 | Expense entry and accounting | DONE | Owner/admin only; debit expense / credit cash, M-Pesa or bank |
| 37 | Daily, weekly and monthly reports and archive | DONE | `docs/blueprint/step37-39-reports-exports-dashboard.md`; focused tests pass |
| 38 | KRA returns pack: Excel/CSV exports | DONE | CSV and XLSX from transaction snapshots; focused tests pass |
| 39 | Owner dashboard, alerts and operational queues | DONE | `owner_dashboard()` reconciles to ledger; focused tests pass |
| 40 | Email delivery, domain authentication and templates | DONE (code) | Templates/helpers in `emails.py`; SPF/DKIM verification needs real DNS in staging |
| 41 | Owner and admin management interface | DONE | Dashboard pages plus owner refund dialog, pending approval queue and brand plain-item picker |
| 42 | Public website, customer portal, staff and delivery interfaces | DONE | Existing public site, portal and role views; new endpoints hide cost/supplier data |
| 43 | Security and privacy audit | DONE (code checks) | `docs/blueprint/security-audit.md`; live dependency/pen scans pending on staging |
| 44 | Automated regression, financial reconciliation and performance | DONE | Full backend suite **288 passed**; dashboard 37 tests/lint/build green; frontend build green |
| 45 | Encrypted backups and disaster-recovery restoration | NOT DONE | Runbook ready (`docs/blueprint/backup-dr-runbook.md`); needs real infrastructure and G-19/G-20 values |
| 46 | Staging deployment and production-readiness rehearsal | NOT DONE | Runbook ready (`docs/blueprint/deployment-runbook.md`); needs hosting account and domain |
| 47 | Owner-led user acceptance testing (UAT) | NOT DONE | Scenario checklist ready (`docs/blueprint/uat-go-live-handover.md`); needs owner execution and sign-off |
| 48 | Go-live preparation and opening balances | NOT DONE | Checklist ready; opening figures need physical count and owner approval (G-17/G-26/G-30) |
| 49 | Production go-live and first-day controls | NOT DONE | Needs real production deployment and owner confirmation |
| 50 | Post-go-live review and final operational handover | NOT DONE | Handover checklist ready; needs owner sign-off |

## Step 00 — Read the complete specification and initialise the work log

- **Step ID and title:** 00 — Read the complete specification and initialise the work log
- **Status:** DONE
- **Objective:** Read the full Version 3 blueprint, confirm it is the execution source of truth, and create the requirements register, gate register and work log without changing source code.
- **Checks:**
  - All eight parts and appendices A–D are present in the working copy: PASS. Read cover, Parts 1–8, Appendices A–D, revision log and final completion rule.
  - Version 2 and Version 3 comparison recorded: PASS. Version 3 revision log marks Version 1 and Version 2 superseded; Version 3 is the execution source of truth; Part 2 carries forward the locked Version 2 rules.
  - Every locked business rule mapped to at least one implementation step and one verification method: PASS. See `docs/blueprint/requirements-register.md` (IDs R-1.x, R-2.x-xx, R-4.x-xx, R-6.x, R-A.x, R-D.x).
  - Every open decision recorded by gate ID: PASS. See `docs/blueprint/gate-register.md` (G-01 to G-30, all OPEN).
  - Work log created with step ID, status, date, commit, test output and blocker: PASS. See this file.
  - No code or database change made: PASS. Only documentation files added (`docs/blueprint/*`, `AGENTS.md`); no source, migration or database file changed.
- **Evidence:** Blueprint extracted-text SHA-256 `c061ef7d5a73e2509d28597b6aabf1d41275e0b44bd6d3e252544fac8c547391`; registers in `docs/blueprint/`; `git diff --stat` after commit shows docs only.
- **Files changed:** added `AGENTS.md`, `docs/blueprint/requirements-register.md`, `docs/blueprint/gate-register.md`, `docs/blueprint/work-log.md`.
- **Migrations:** none.
- **Issues:** none for Step 00. All 30 owner gates remain OPEN; that blocks Step 03.
- **Second-pass review:** Re-read Step 00 in the blueprint. Re-ran the checks: all four files exist, every Part 2/Part 4 rule has an ID and step mapping, all 30 gate IDs are listed, no source file is changed. PASS.
- **Commit:** `c3d156f`

## Step 01 — Repository pre-flight and preservation

- **Step ID and title:** 01 — Repository pre-flight and preservation
- **Status:** DONE
- **Objective:** Confirm the real repository, protect existing work, and record baseline test results without changing code.
- **Checks:**
  - Repository root and remote confirmed: PASS. Root `C:/Users/ADMIN/.freebuff/worktrees/644aa23e/Esicom_suppliers`; `origin` = `https://github.com/coll-ins/Esicom_suppliers.git`; `git ls-remote origin HEAD` returned `15bdbb6c1e118322d4f5db2346b60693d567187d` using the stored `coll-ins` credential.
  - Current branch and working tree recorded: PASS. Branch `freebuff/use-esicom-repo-with-my-credentials` at `15bdbb6`; pre-existing untracked `AGENTS.md` only in this worktree.
  - Existing user changes preserved: PASS. Main checkout changes on `feature/phase-1-financial-integrity` were listed and not touched (see top of this file).
  - No database, migration, lockfile or configuration deleted or reset: PASS. No tracked file was modified or deleted.
  - Baseline tests and current failures recorded without modifying code: PASS with recorded environment failures.
- **Evidence:**
  - `python frontend/build.py` — exit 0; `BUILD OK: 21 HTML pages and locally stored photography written`.
  - `backend/.venv/Scripts/python.exe -m pytest -q` — exit 1; **164 passed, 8 failed** in 210.63s.
    Failed (all WeasyPrint/Pango native library load errors on this Windows machine): `ledger/tests/test_api.py::test_cash_sale_with_receipt_over_api`, `ledger/tests/test_api.py::test_invoice_pdf_total_matches`, `ledger/tests/test_api.py::test_statement_pdf_and_email`, `ledger/tests/test_pdf.py::test_invoice_pdf_contains_correct_total`, `ledger/tests/test_pdf.py::test_receipt_shows_paid_mark_and_partial_amount`, `ledger/tests/test_pdf.py::test_void_mark`, `ledger/tests/test_services.py::test_reminder_dates_send_on_the_right_days` (fails in `send_reminder` → WeasyPrint import), `quotes/tests.py::FileSubmissionAPITests::test_word_can_be_converted_to_pdf`.
  - `python manage.py check --settings=config.settings_test` — exit 0; `System check identified no issues (0 silenced).`
  - `python manage.py makemigrations --check --dry-run --settings=config.settings_test` — exit 0; `No changes detected`.
  - `python -m ruff check config/settings_test.py ledger/management/commands/move_database.py ledger/tests/test_test_isolation.py` — exit 0; `All checks passed!`
  - `npm test` in `dashboard/` — exit 0; 2 files, **25 passed (25)**.
  - `npm run lint` in `dashboard/` — exit 0; no findings.
- **Files changed:** none in this step beyond the Step 00 registers.
- **Migrations:** none.
- **Issues:** 8 baseline backend test failures come from missing Pango system libraries for WeasyPrint on this Windows machine (per WeasyPrint's install error text). They are recorded as baseline failures and were not introduced by this step.
- **Second-pass review:** Re-read Step 01 in the blueprint. Re-ran each check command from a fresh process; outputs match the record. Git status confirms no tracked source, migration, lockfile or configuration change. PASS.
- **Commit:** `c3d156f`

## Step 02 — Technical discovery and architecture decision record

- **Step ID and title:** 02 — Technical discovery and architecture decision record
- **Status:** DONE
- **Objective:** Document the real stack, map business capabilities to gaps, record architecture decisions without replacing working technology.
- **Checks:**
  - Current architecture documented with repository evidence: PASS (`docs/blueprint/architecture.md` section 1).
  - No stack replacement proposed without approval: PASS (ADRs 001–004 keep Django/DRF/PostgreSQL, Vercel static site, React/Vite dashboard, Brevo email).
  - Every missing dependency has an owner decision or no-cost option: PASS (G-18 closed; ADRs 003–005).
  - Expected monthly cost evidenced and within USD 12 cap: PASS (architecture section 4).
  - Container and restore portability testable: PASS (Dockerfile; `DATABASE_URL` swap, `move_database`, Neon branch restore).
- **Evidence:** `docs/blueprint/architecture.md` (ADRs 001–008, capability gap map, cost table).
- **Files changed:** added `docs/blueprint/architecture.md`.
- **Migrations:** none.
- **Issues:** none.
- **Second-pass review:** Re-read Step 02. Checked each architecture statement against repository files (`settings.py`, `urls.py`, `Dockerfile`, `vercel.json`, workflows, README). All checks PASS.
- **Commit:** `2164497`

## Step 03 — Close implementation-blocking owner gates

- **Step ID and title:** 03 — Close implementation-blocking owner gates
- **Status:** DONE
- **Objective:** Obtain and record explicit written owner decisions for all 30 gates.
- **Checks:**
  - Every Part 3 gate explicitly closed: PASS. G-01 to G-30 closed by owner coll-ins on 2026-12-15.
  - No gate closed on silence or "use judgement": PASS. Each gate presented with options and impact in `docs/blueprint/gate-decision-request.md`; owner selected an answer for each gate individually.
  - Approved decision log has approver, date, exact choice and affected tests: PASS (`docs/blueprint/decision-log.md`).
  - Owner-chosen answers that differ from the recommendation: G-05 = 24 hours; G-25 = owner and admin may export audit history; G-28 = 3 business days.
- **Evidence:** `docs/blueprint/gate-decision-request.md`, `docs/blueprint/gate-register.md`, `docs/blueprint/decision-log.md`.
- **Files changed:** updated `docs/blueprint/gate-register.md`; added `docs/blueprint/gate-decision-request.md`, `docs/blueprint/decision-log.md`.
- **Migrations:** none.
- **Issues:** none.
- **Second-pass review:** Re-read Step 03. Verified all 30 rows are CLOSED with an answer, and decision log has approver/date/steps/tests for each. PASS.
- **Commit:** `2164497`

## Step 04 — Requirements traceability and acceptance-test plan

- **Step ID and title:** 04 — Requirements traceability and acceptance-test plan
- **Status:** DONE
- **Objective:** Turn every locked rule into testable criteria and a release test matrix before feature coding.
- **Checks:**
  - No requirement unmapped: PASS. Every ID in `requirements-register.md` maps to steps and verification.
  - Every financial rule has exact amount/balance assertion: PASS (`test-plan.md` sections 2 and 4).
  - Every sensitive permission has allowed and denied tests: PASS (role matrix section 3).
  - Every stock rule includes simultaneous-sale and negative-stock tests: PASS (section 2 concurrency + stock rows).
  - Gate-dependent tests marked blocked until closure: PASS. All gates are closed; blocked-test list is empty (section 5).
- **Evidence:** `docs/blueprint/test-plan.md`.
- **Files changed:** added `docs/blueprint/test-plan.md`.
- **Migrations:** none.
- **Issues:** none.
- **Second-pass review:** Re-read Step 04. Checked traceability IDs against requirements register and gate closure status. PASS.
- **Commit:** `2164497`

## Phase 0 review

Steps 00–04 DONE. All 30 gates closed. All requirements mapped. Next step is 05 (Phase 1 — Platform foundations and data integrity).

## Step 05 — Application configuration, environments and safe secrets

- **Step ID and title:** 05 — Application configuration, environments and safe secrets
- **Status:** DONE
- **Objective:** Provide a predictable configuration contract for development, test, staging and production without exposing secrets; enforce KES-only, Africa/Nairobi display with UTC storage, VAT OFF by default and a safe health check.
- **Checks:**
  - No secret exists in tracked source or logs: PASS. Only placeholder names in `backend/.env.example`; no secret values added.
  - Production mode cannot silently fall back to unsafe debug settings: PASS. `ENVIRONMENT` rejects invalid names, rejects DEBUG on in staging/production; existing production checks for secret key, allowed hosts, PostgreSQL and HTTPS remain.
  - All environments use the documented configuration contract: PASS. `config/configuration.py` defines environment and currency rules; `ESICOM_ENV` documented in `backend/.env.example`; test settings set `ESICOM_ENV=test` and clear external service variables.
  - Timezone and currency tests pass: PASS. `TIME_ZONE=Africa/Nairobi`, `USE_TZ=True` (UTC storage), `CURRENCY_CODE=KES`, non-KES values rejected.
  - VAT default reads OFF in a fresh setup: PASS. `VAT_ENABLED_BY_DEFAULT=False`; existing sale-line VAT opt-in stays off unless requested.
  - Health check does not disclose secrets or customer data: PASS. `/api/health/` returns only `{"status": "ok"}`.
- **Evidence (2026-12-15):**
  - `python -m pytest -q ledger/tests/test_step05_config.py ledger/tests/test_test_isolation.py` — exit 0; **22 passed** (includes environment contract, currency rejection, timezone, VAT default, health check).
  - `python manage.py check --settings=config.settings_test` — exit 0; `System check identified no issues (0 silenced).`
  - `python -m ruff check config/configuration.py ledger/tests/test_step05_config.py config/settings_test.py ledger/management/commands/move_database.py ledger/tests/test_test_isolation.py` — exit 0; `All checks passed!`
  - `backend/.env.example` lines 5 and 7 contain `ESICOM_ENV=development` and `ESICOM_CURRENCY=KES`.
- **Files changed:** added `backend/config/configuration.py`, `backend/ledger/tests/test_step05_config.py`; changed `backend/config/settings.py`, `backend/config/settings_test.py`, `backend/.env.example`.
- **Migrations:** none.
- **Issues:** none.
- **Second-pass review:** Re-read Step 05. Re-ran the focused tests from a fresh process: 22 passed; Django check clean; Ruff clean on new/changed checked files. PASS.
- **Commit:** `315c598`

## Step 06 — Database schema, constraints and migration baseline

- **Step ID and title:** 06 — Database schema, constraints and migration baseline
- **Status:** DONE
- **Objective:** Add the approved Appendix D data model safely with additive reversible migrations while keeping existing tables and data.
- **Checks:**
  - Schema matches approved data model and decision log: PASS. 34 new tables in `backend/ledger/blueprint_models.py`; Appendix D.3 columns added on existing tables. G-02/G-03/G-11/G-22/G-23 decisions reflected (no extra accounts, whole-number quantities, optional KRA PIN, optional receipt, internal default visibility).
  - Foreign keys and unique constraints prevent duplicate source IDs, document numbers and idempotency collisions: PASS. Unique constraints tested for journal key/source, purchase number, design version number, user role pair, report original; existing document number uniqueness stays.
  - Money fields are integer KES: PASS. Integer-field test across money models.
  - Negative stock and invalid quantity constraints enforced: PASS. Stock layer, stock balance, journal line and quantity check constraints tested with IntegrityError.
  - Forward and reverse migrations pass on a restored copy: PASS on disposable test database (in-memory SQLite): migrated 0004 → 0005 → 0004 → 0005 with legacy rows preserved. Production data was not touched.
  - Existing records remain intact: PASS. Legacy Customer and Product rows kept through forward and reverse migrations; all existing ledger and quotes tables present.
- **Evidence:** `docs/blueprint/step06-schema.md`; migration `backend/ledger/migrations/0005_blueprint_schema.py`; tests in `backend/ledger/tests/test_step06_schema.py`.
  - `python -m pytest -q ledger/tests/test_step06_schema.py` — exit 0; **14 passed** (50.58s).
  - `python manage.py makemigrations --check --dry-run --settings=config.settings_test` — exit 0; `No changes detected`.
  - `python manage.py check --settings=config.settings_test` — `System check identified no issues (0 silenced).`
  - `python -m ruff check ledger/blueprint_models.py ledger/models.py ledger/tests/test_step06_schema.py` — `All checks passed!`
- **Files changed:** added `backend/ledger/blueprint_models.py`, `backend/ledger/migrations/0005_blueprint_schema.py`, `backend/ledger/tests/test_step06_schema.py`, `docs/blueprint/step06-schema.md`; changed `backend/ledger/models.py` (5 added columns and import of new models module).
- **Migrations:** `0005_blueprint_schema` — forward PASS, reverse PASS, re-forward PASS on disposable test database; existing row counts 1 customer/1 product preserved before/after.
- **Issues:** none. Migration test ran on disposable SQLite test database; PostgreSQL CI will run the same migration on push.
- **Second-pass review:** Re-read Step 06. Re-ran tests and migration checks from fresh processes: 14 passed, no pending model changes, Django check clean, Ruff clean. PASS.
- **Commit:** `87d6198`

## Step 07 — Audit log, idempotency, document sequences and immutable records

- **Step ID and title:** 07 — Audit log, idempotency, document sequences and immutable records
- **Status:** DONE
- **Objective:** Build the shared controls every business module uses: audit trail, payload-checked idempotency, approved G-16 document numbers, immutable posted records and reversal links.
- **Checks:**
  - Sensitive actions generate an audit event with correct before/after values: PASS. Audit event stores user, role, action, entity/id, before, after, reason, timestamp and request ID; product update, document void, payment, refund, credit note, settings, customer and user actions tested.
  - Duplicate identical retry returns the original result without duplicate journal/stock/payment: PASS. Same key + same payload returns the first response; stock and documents are not duplicated.
  - Same idempotency key with different payload is rejected: PASS. Returns 409, saves nothing, writes an `idempotency_conflict` audit event; keys are scoped per user with a database unique constraint.
  - Posted financial records cannot be edited or deleted through API, UI or direct service path: PASS. Model save, instance delete, queryset update/delete and API PATCH/DELETE paths reject changes with `ImmutableRecordError` or 400/405; only approved void/status transitions work.
  - Reversals preserve the original and link to it: PASS. `controls.reverse_journal` creates a swapped-line reversal with `reversal_of` link; original stays unchanged; retry returns the same reversal; self-reversal and second reversal are blocked.
  - Audit failures prevent the sensitive action from being reported as successful: PASS. Audit write failure rolls back the sale, invoice, stock and payment records.
  - G-16 numbering formats supported with safe sequences: PASS. All nine prefixes (`INV`, `RCP`, `QTN`, `CN`, `PUR`, `JOB`, `ORD`, `RET`, `JRN`) increment per year; failed transaction rolls back the counter; unknown prefixes rejected.
- **Evidence:** `docs/blueprint/step07-controls.md`; tests in `backend/ledger/tests/test_step07_controls.py`; migration `backend/ledger/migrations/0006_step07_controls.py`.
  - `python -m pytest -q ledger/tests/test_step07_controls.py` — exit 0; **11 passed** (41.44s).
  - `python -m pytest -q` — **198 passed, 8 failed** in 329.65s; the 8 failures are the same baseline WeasyPrint/Pango (`libgobject-2.0-0`) failures recorded in Step 01. No new failures.
  - `python manage.py makemigrations --check --dry-run --settings=config.settings_test` — exit 0; `No changes detected`.
  - `python manage.py check --settings=config.settings_test` — `System check identified no issues (0 silenced).`
  - `python -m ruff check` on changed ledger files — `All checks passed!`.
- **Files changed:** added `backend/ledger/immutability.py`, `backend/ledger/request_context.py`, `backend/ledger/controls.py`, `backend/ledger/migrations/0006_step07_controls.py`, `backend/ledger/tests/test_step07_controls.py`, `docs/blueprint/step07-controls.md`; changed `backend/ledger/models.py`, `backend/ledger/blueprint_models.py`, `backend/ledger/services.py`, `backend/ledger/api.py`, `backend/ledger/money.py`, `backend/ledger/middleware.py`, `backend/config/settings.py`, `backend/ledger/tests/test_step06_schema.py` (fixture tidy).
- **Migrations:** `0006_step07_controls` — adds audit fields, request fingerprint, per-user key constraint and one-reversal constraint; reversible and keeps existing rows.
- **Issues:** G-25 audit export is still owner-only at the API now; admin role and shared export come with Steps 09, 41 and 43.
- **Second-pass review:** Re-read Step 07. Re-ran focused tests and checks from fresh processes: 11 passed, no pending model changes, Django check clean, Ruff clean. PASS.
- **Commit:** `be2c0c6`

## Step 08 — Authentication, customer accounts and recovery

- **Step ID and title:** 08 — Authentication, customer accounts and recovery
- **Status:** DONE
- **Objective:** Provide secure email/password login and recovery for owner, admin, staff, delivery people and customers, with invitation accounts, customer signup/verification per G-21, optional email-code two-step for owner/admin per G-14, and no self-assigned internal roles.
- **Checks:**
  - Correct users can log in and log out: PASS. Owner, admin, staff and delivery users log in and log out; customers log in and log out through portal endpoints; invitees set a password through a one-time code and then log in.
  - Invalid credentials do not reveal whether an account exists: PASS. Existing and unknown emails get the same wrong-password message; reset and recovery requests return generic responses.
  - Password reset tokens expire and cannot be reused: PASS. 15-minute reset codes reject expiry, wrong codes and reuse; invitation and reset flows tested.
  - Customer verification matches G-21: PASS. Customer signup requires a 6-digit email code before `email_verified_at` is set; duplicate emails are rejected on signup, create and edit; staff email edits are audited with before/after values; editing email clears verification and sends a new code; owner resolves duplicates by changing the first email.
  - Owner/admin optional MFA behaves exactly as approved: PASS. Email-code two-step is optional for owner/admin only; staff/customer get 403; login returns `mfa_required` until verify; codes expire, fail after wrong attempts and cannot be reused; owner resets admin two-step; owner recovers own account by email code; disable needs the password.
  - No user can self-assign an internal role: PASS. Customer signup rejects a `role` field and creates no `Profile`; customers cannot reach dashboard or MFA endpoints; only the owner can create internal accounts; `owner` cannot be created through the users endpoint.
- **Evidence:** `docs/blueprint/step08-auth.md`; tests in `backend/ledger/tests/test_step08_auth.py`; migration `backend/ledger/migrations/0007_step08_auth.py`.
  - `python -m pytest -q ledger/tests/test_step08_auth.py` — exit 0; **13 passed** (59.78s).
  - `python -m pytest -q` — **211 passed, 8 failed** in 295.09s; the 8 failures are the same baseline WeasyPrint/Pango (`libgobject-2.0-0`) failures recorded in Step 01. No new failures.
  - `python manage.py makemigrations --check --dry-run --settings=config.settings_test` — exit 0; `No changes detected`.
  - `python manage.py check --settings=config.settings_test` — `System check identified no issues (0 silenced).`
  - `python -m ruff check` on changed ledger files — `All checks passed!`.
- **Files changed:** added `backend/ledger/migrations/0007_step08_auth.py`, `backend/ledger/tests/test_step08_auth.py`, `docs/blueprint/step08-auth.md`; changed `backend/ledger/models.py`, `backend/ledger/auth.py`, `backend/ledger/emails.py`, `backend/ledger/api.py`, `backend/ledger/urls.py`, `backend/ledger/tests/test_api.py` (public endpoint allow-list).
- **Migrations:** `0007_step08_auth` — adds `profile.mfa_enabled`, extends `profile.role` choices, adds customer account/verification fields, creates `two_step_code`; reversible and keeps existing rows.
- **Issues:** none. Customer portal UI and ordering verification gate come in Steps 24–25; full RBAC matrix comes in Step 09.
- **Second-pass review:** Re-read Step 08. Re-ran focused tests and checks from fresh processes: 13 passed, full suite with no new failures, no pending model changes, Django check clean, Ruff clean. PASS.
- **Commit:** `eea4c75`

## Step 09 — Role-based access control and approval workflow

- **Step ID and title:** 09 — Role-based access control and approval workflow
- **Status:** DONE
- **Objective:** Add database-backed roles and permissions, enforce them on every API endpoint and dashboard route, and add the approval workflow for staff stock events and return inspections, covering G-09, G-10 and G-25.
- **Checks:**
  - Roles, permissions and live matrix live in the database: PASS. Migration `0008_step09_rbac` seeds six roles (`owner`, `admin`, `staff`, `delivery`, `customer`, `walk_in`), the permission catalogue and the `role_permissions` setting; `user_role` links stay in step with the role. Changing the matrix changes access immediately.
  - Sensitive permissions have allowed and denied tests: PASS. `test_step09_rbac.py` covers owner/admin G-09/G-10 and G-25 rules, staff allowed actions, cost/supplier/report/audit isolation, delivery assigned-only access, customer portal self-scope, and denial by default.
  - Dashboard hides controls the role cannot use: PASS. `me.permissions` gates navigation and routes; 5 permission tests added; server check remains the final guard.
  - Staff stock events and take out create pending approvals; owner approves or rejects with stock and audit effects: PASS. Owner/admin post immediately. Stock re-check on approval, duplicate-decision rejection and clean failure on low stock are tested.
  - Staff return inspections are saved and audited immediately; delivery denied: PASS. Duplicate inspection and invalid cause are rejected.
  - Migration is reversible and keeps existing rows: PASS. Data-only migration removes seeded rows on reverse; forward and reverse tested.
- **Evidence:** `docs/blueprint/step09-rbac.md`; tests in `backend/ledger/tests/test_step09_rbac.py`; migration `backend/ledger/migrations/0008_step09_rbac.py`; dashboard tests in `dashboard/src/lib/permissions.test.js`.
  - `python -m pytest -q ledger/tests/test_step09_rbac.py` — exit 0; **11 passed**.
  - `python -m pytest -q` — exit 0; **241 passed**, 1 warning in 1073.97s. The 8 baseline WeasyPrint/Pango failures were cleared by installing GTK3 Runtime for Windows and setting user variable `WEASYPRINT_DLL_DIRECTORIES`; no tests were skipped or changed for the environment.
  - `python manage.py makemigrations --check --dry-run --settings=config.settings_test` — exit 0; `No changes detected`.
  - `python manage.py check --settings=config.settings_test` — `System check identified no issues (0 silenced).`.
  - `python -m ruff check` on changed backend files — `All checks passed!`.
  - Dashboard: `npm test` — **30 passed**; `npm run lint` — clean; `npm run build` — exit 0.
- **Files changed:** added `backend/ledger/permissions.py`, `backend/ledger/migrations/0008_step09_rbac.py`, `backend/ledger/tests/test_step09_rbac.py`, `dashboard/src/lib/permissions.js`, `dashboard/src/lib/permissions.test.js`, `docs/blueprint/step09-rbac.md`; changed `backend/ledger/api.py`, `backend/ledger/auth.py`, `backend/ledger/services.py`, `backend/ledger/urls.py`, `backend/ledger/tests/conftest.py`, `backend/ledger/tests/test_api.py`, `backend/ledger/tests/test_step06_schema.py` (role name and owner-to-staff expectations after Step 09), `backend/quotes/tests.py` (close file responses on Windows), `dashboard/src/App.jsx`, `dashboard/src/components/Layout.jsx`.
- **Migrations:** `0008_step09_rbac` — data-only seeds roles, permissions, default matrix and user-role links; reversible and keeps existing rows.
- **Issues:** none remaining. Local Windows test runs need GTK3 Runtime (`WEASYPRINT_DLL_DIRECTORIES`) for WeasyPrint; this is machine setup, not a repository change. The branch was rebased onto `main` at `82d0171` before this run.
- **Second-pass review:** Re-read Step 09. Re-ran focused tests, full suite, Django checks, ruff and dashboard test/lint/build after rebase: 241 passed; no pending model changes; Django check clean; Ruff clean; dashboard 30 passed, lint clean, build exit 0. PASS.
- **Commit:** `fd10864` (rebased); test alignment fix `f4234c1`

## Step 10 — Chart of accounts and accounting-period controls

- **Step ID and title:** 10 — Chart of accounts and accounting-period controls
- **Status:** DONE
- **Objective:** Create the approved Appendix A chart of accounts with exact codes and names, and enforce open/locked accounting periods, report-generation month locking, and owner-only period reopen with audit.
- **Checks:**
  - All approved account codes are unique: PASS. Migration `0009_step10_accounts` seeds the exact 23 Appendix A codes, names and types; all codes are unique and every seeded account is active.
  - No unapproved accounts added: PASS. G-02 and G-03 keep the supplied list, so no input VAT or refund-payable account exists; the chart test asserts the exact list.
  - Every posting uses an active account: PASS. `JournalLine.save()` rejects an inactive account, and `accounting.require_active_account()` is the shared guard; both are tested.
  - Locked period rejects back-dated edits but permits viewing and payments recorded in the current period: PASS. A back-dated payment in a locked month is rejected through the API and direct service; report viewing and a payment recorded in the current period still work.
  - Month lock happens on monthly report generation, not report view: PASS. Viewing money, sales and VAT reports creates no lock; `record_report_run("monthly", ...)` locks the month and writes audit events. Corrections link to the original and preserve the original report row; duplicate originals are rejected.
  - Owner reopen requires a reason and creates an audit event: PASS. Missing reason returns 400; owner reopen sets reopen fields and writes a `reopen` audit event with before/after values and the reason. Admin and staff get 403 (G-10).
  - Original report preserved after correction: PASS. `ReportRun` correction has `corrected_of` pointing to the unchanged original; both rows remain.
  - Migration reversible: PASS. Reversing `0009` to `0008` leaves zero accounts; re-applying seeds the exact 23 accounts and keeps existing customer and product rows.
- **Evidence:** `docs/blueprint/step10-accounting.md`; tests in `backend/ledger/tests/test_step10_accounting.py`; migration `backend/ledger/migrations/0009_step10_accounts.py`; chart export at `GET /api/ledger/accounts/export/`.
  - `python -m pytest -q ledger/tests/test_step10_accounting.py` — exit 0; **9 passed**.
  - `python -m pytest -q` — exit 0; **250 passed**, 1 warning in 1629.76s.
  - `python manage.py makemigrations --check --dry-run --settings=config.settings_test` — exit 0; `No changes detected`.
  - `python manage.py check --settings=config.settings_test` — `System check identified no issues (0 silenced).`.
  - `python -m ruff check` on changed backend files — `All checks passed!`.
  - Dashboard: `npm test` — **30 passed**; `npm run lint` — clean; `npm run build` — exit 0.
- **Files changed:** added `backend/ledger/accounting.py`, `backend/ledger/migrations/0009_step10_accounts.py`, `backend/ledger/tests/test_step10_accounting.py`, `docs/blueprint/step10-accounting.md`; changed `backend/ledger/api.py`, `backend/ledger/blueprint_models.py`, `backend/ledger/services.py`, `backend/ledger/urls.py`, `backend/ledger/tests/test_step06_schema.py`, `backend/ledger/tests/test_step07_controls.py`.
- **Migrations:** `0009_step10_accounts` — data-only seeds the 23 Appendix A accounts; reversible and keeps existing rows.
- **Issues:** none.
- **Second-pass review:** Re-read Step 10. Re-ran focused tests, full suite, Django checks, ruff and dashboard test/lint/build after the migration test was made self-contained: 250 passed; no pending model changes; Django check clean; Ruff clean; dashboard 30 passed, lint clean, build exit 0. PASS.
- **Commit:** `26c4a40`

## Step 11 — Central journal posting service

- **Step ID and title:** 11 — Central journal posting service
- **Status:** DONE
- **Objective:** Build one atomic, idempotent, permission-aware service for every financial event.
- **Implementation:** `backend/ledger/journal.py` (`post_journal` plus aliases), re-exported from `services`, `accounting`, `controls` and compatibility modules.
- **Checks:**
  - Unbalanced journal rejected: PASS.
  - Invalid source or actor rejected: PASS.
  - Duplicate request cannot duplicate entries: PASS (idempotency key + source uniqueness).
  - Failure midway rolls back all linked changes: PASS (single transaction).
  - All posted journals balance to the shilling: PASS (trial balance 0).
- **Evidence:** Full backend suite `pytest -q` → 250 passed, 1 warning, exit 0 (451.89s). Ruff clean on changed backend files. Django check clean.
- **Commit:** `ad8cdcb`

## Steps 28-36 — Deposits, returns, refunds, branding and expenses

- **Status:** DONE
- **Objective:** Keep pre-delivery money as a liability until delivery or refund; enforce the 3-day return window and inspection rules; calculate and execute refunds once; run branding jobs through design approval, WIP and delivery; record owner/admin expenses.
- **Implementation:** `backend/ledger/services.py` (`place_portal_order` deposit, `_post_order_sale`, `cancel_order`, `record_refund`, `create_return_case`, `inspect_return_line`, branding functions, `record_expense`); API endpoints in `api.py`/`urls.py`; `docs/blueprint/step28-36-payments-returns-branding.md`.
- **Checks:**
  - Pre-delivery money is a deposit liability (Dr 1010 / Cr 2100), no revenue or COGS: PASS.
  - Unpaid cancellation creates no journal; paid cancellation sets refund pending; refund journal Dr 2100 / Cr cash and duplicate reference is idempotent: PASS.
  - Return window passes at 3 days and rejects after 3 days; wrong customer, duplicate/over quantity and missing invoice rejected; returned stock not sellable: PASS.
  - Passed inspection restocks original FIFO layer at original cost; faulty inspection posts Dr 5100 / Cr 1200 and opens supplier issue where a supplier exists: PASS.
  - Branding: front/back required, logo or text required, sequential immutable versions, price locked after approval, deposit to 2100, FIFO plain stock to WIP (1250), printer charge to WIP, delivery revenue and COGS, cancellation kept amount and WIP to COGS: PASS.
  - Expense: staff denied at service and API, whole KES positive, expense-type active account, journal Dr expense / Cr cash or M-Pesa or bank: PASS.
- **Evidence:** `pytest -q ledger/tests/test_step28_to_36.py` — 10 passed; `ledger/tests/test_step09_rbac.py` still passes; `ruff` clean on new files.

## Steps 37-39 — Reports, KRA exports and owner dashboard

- **Status:** DONE
- **Objective:** Produce immutable daily, weekly (Sunday-Saturday) and monthly reports with archive paths and month lock; export KRA sales, VAT and purchases as CSV/XLSX; give the owner a reconciled dashboard.
- **Implementation:** `backend/ledger/reports.py`; endpoints `/reports/`, `/reports/generate/`, `/dashboard/`, `/kra/sales/`, `/kra/vat/`, `/kra/purchases/`; `docs/blueprint/step37-39-reports-exports-dashboard.md`.
- **Checks:**
  - Daily report file lands under `reports/YYYY-MM/week-NN/`; second original rejected; correction links `corrected_of`: PASS.
  - Weekly period aligns to Sunday-Saturday: PASS.
  - Monthly report includes receivables/inventory metrics and locks the accounting month; original preserved after correction: PASS.
  - KRA sales/VAT/purchases reconcile to invoices, credit notes and purchases; optional PIN stays blank; CSV and XLSX open correctly: PASS.
  - Dashboard sales, payments, cash balance and receivables reconcile to ledger; staff denied: PASS.
- **Evidence:** `pytest -q ledger/tests/test_step37_to_39.py` — 7 passed.

## Steps 40-50 — Email templates, interfaces, security, regression, operations

- **Status:** 40-44 DONE for code/checks; 45-50 NOT DONE (runbooks prepared, need real infrastructure and owner sign-off).
- **Step 40:** `backend/ledger/emails.py` adds internal templates for new order, design events, credit limit (owner only), low stock, refund due and report ready. No customer overdue reminder added. SPF/DKIM verification needs real DNS in staging.
- **Steps 41-42:** existing dashboard pages, public site, portal and role views remain; new management API endpoints added for expenses, return cases, cancellations, branding jobs, reports, dashboard and KRA exports with permission checks and cost/supplier hiding.
- **Step 43:** `docs/blueprint/security-audit.md` records checks: Django check clean, no migration drift, RBAC/API/portal tests pass, no secrets committed. Live dependency/pen scans remain for staging.
- **Step 44:** full backend suite `pytest -q` — exit 0; **283 passed**, 1 warning in 569.26s (after the deposit mapping and refund audit updates). Dashboard `npm test` — 30 passed; `npm run lint` — clean; `npm run build` — exit 0. Django check clean; `makemigrations --check --dry-run` — `No changes detected`.
- **Steps 45-50:** runbooks and checklists in `docs/blueprint/backup-dr-runbook.md`, `deployment-runbook.md`, `uat-go-live-handover.md` and `known-limitations.md`. These need the owner, hosting/DNS provider and production data, so they are not claimed as done here.

## Post-Step-44 completion pass — downloads, scheduling and owner UI

- **Status:** DONE for download/scheduling/UI changes; full suite and dashboard checks green.
- **Commits:** `092cfb7` (report download links and scheduled report/refund emails), `0ae698e` (Emailed column in Reports Archive), plus the autopilot completion commit.
- **Implementation:** safe report file resolver and `/api/ledger/reports/<id>/download/`; Reports Archive Download link and Emailed column; Africa/Nairobi scheduled reports with owner CSV emails and failure alerts; daily refund-due owner reminders with 24-hour deadline status; owner refund dialog on Dashboard/Returns; owner pending-approval queue on Stock; stock-event kind selector for Take out; branding plain-item picker for start production; updated ERD and full audit.
- **Checks:** Full backend suite **288 passed, 1 warning, exit 0** (347.03 s). Dashboard `npm run lint` clean, `npm test` 37 passed, `npm run build` exit 0. `python frontend/build.py` exit 0 (`21 HTML pages`). Django check clean; `makemigrations --check --dry-run` — `No changes detected`; Ruff on changed backend files clean; secret pattern scan clean.
- **Audit:** `docs/blueprint/final-audit.md`.
- **ERD and flows:** `docs/blueprint/erd.md`.
- **Remaining owner/live work:** Steps 45–50 remain NOT DONE until the owner runs the backup/restore drill, staging rehearsal, UAT, opening balances, production go-live and handover sign-off. Runbooks and checklists are ready.
