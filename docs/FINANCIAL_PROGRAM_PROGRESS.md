# Financial and Operations Programme Progress

## Repository and delivery state

- Repository: `coll-ins/Esicom_suppliers`
- Phase 0A: merged in PR #15; `main` contains the merge commit `15bdbb6c1e118322d4f5db2346b60693d567187d`.
- Phase 0B: implemented on `feature/phase-0b-postgres-backup-restore`; PR #16 is open, ready for review, and not merged. Its latest PostgreSQL and SQLite GitHub Actions runs passed. Do not merge without approval.
- Current phase branch: `feature/phase-1-financial-integrity`, based on the Phase 0B head `e1ee8c16316e1445cbe67358e8244219d6e892ed`. Phase 1 must be proposed against the Phase 0B branch while PR #16 remains unmerged.
- Production database and records have not been accessed.
- Worktree was clean before Phase 1 began. Local build outputs and dashboard dependencies are ignored by Git.

## Baseline evidence on the Phase 0B head

- SQLite backend: 183 passed.
- PostgreSQL backend, local PostgreSQL 18.6: 183 passed; dedicated PostgreSQL transaction/concurrency tests: 4 passed.
- SQLite and PostgreSQL Django checks and migration consistency checks: passed.
- Native synthetic PostgreSQL backup/restore: passed locally and in PostgreSQL 16 CI.
- Dashboard: `npm test` (25 passed), `npm run lint`, and `npm run build` passed.
- Public site: `python build.py` from `frontend/` passed and emitted 21 pages. Dashboard Vite build reports four unresolved font-asset references; it still builds successfully and this is a pre-existing baseline warning.
- GitHub Actions for PR #16: SQLite and PostgreSQL workflows passed on commit `e1ee8c16316e1445cbe67358e8244219d6e892ed`.

## Confirmed programme constraints

- Planned commencement: 1 January 2027.
- Functional/reporting currency: KES; transaction currencies: KES and USD.
- Inventory costing: perpetual moving weighted average; FIFO is prohibited.
- Transaction time zone: `Africa/Nairobi`; store authoritative timestamps in UTC.
- Do not deploy, merge, or access production data without approval.

## Accounting policy decisions (system proposes, owner approves)

The system acts as the accountant. It does not depend on an external accountant. For each policy below, the system prepares a clear recommendation with the effect on the books, then asks the owner to approve or reject it. The owner's decision is recorded, and no policy is applied before the owner approves it.

Decisions the system must put to the owner for approval:

1. Revenue recognition for goods issued on unbilled tabs.
2. Input-VAT recoverability.
3. Product tax classifications and any zero-rated or exempt treatment. VAT being disabled must not imply exemption.
4. Any other material policy affecting reported profit, tax, or financial position must be recorded before activation.

No opening balances or historical figures are verified. No policy above is treated as approved merely because the application currently has a related field or behaviour.

## Phase 1 — Existing Financial Integrity Corrections

Status: in progress.

### Audit checklist

- [x] Map calculations and identify sources of truth.
- [x] Confirm issued documents and PDFs use stored snapshots.
- [x] Add an explicit business VAT enable/disable control, default OFF, owner-only and audited.
- [x] Preserve “not charged” separately from zero-rated and exempt treatment; preserve ambiguous legacy classifications as unknown rather than guessing.
- [x] Record exact sale, stock-movement, and payment timestamps separately from record-creation timestamps.
- [x] Link credit-note lines to original invoice/sale lines and the original recognised cost.
- [x] Correct credit-note, refund, void, and stock-return effects and prevent duplicate reversals.
- [x] Label existing reports according to their actual scope and include credits/returns where they claim net results.
- [x] Verify owner/staff permissions and audit events for all financial changes.
- [x] Add focused tests, run backend/frontend regression suites, checks, migrations, lint, and builds.
- [ ] Review the complete diff, commit, push, and create a stacked PR targeting the Phase 0B branch.

## Later phases

Phases 2–8 remain pending and must start only after the preceding phase's acceptance criteria are verified:

2. Double-entry accounting foundation.
3. Supplier and purchasing management.
4. Moving weighted-average inventory costing, timestamps, and multi-currency.
5. Opening balances and reconciliation.
6. Financial reporting and operational controls.
7. Dashboard, POS, and user experience.
8. Integration, security, and release readiness.
