# Esicom Suppliers — handover pack (Step 50)

These guides are for the owner, staff, delivery person and customers. They
describe the live Release 1 system. Owner-led sign-off is in
`docs/blueprint/uat-go-live-handover.md`.

## Guides

- `user-guide.md` — owner/admin guide: sign in, settings, stock, reports, opening balances, users, audit.
- `staff-quick-guide.md` — counter, cash, M-Pesa, tabs, returns, uploads and delivery checking.
- `customer-delivery-instructions.md` — portal sign-up, uploading files and checking deliveries.
- `operating-procedures.md` — POS/tabs/payments/returns, purchasing/FIFO/stock count, branding, accounting/report/period lock, opening balances.
- `opening-balances-worksheet.md` — printable sheet for the physical count and balances at the go-live cut-off.

## Existing runbooks and registers

- Backup and disaster recovery: `docs/blueprint/backup-dr-runbook.md`
- Deployment, rollback and incident steps: `docs/blueprint/deployment-runbook.md`
- UAT, opening balances, go-live and handover sign-off: `docs/blueprint/uat-go-live-handover.md`
- Roles and permissions: `docs/blueprint/step09-rbac.md`
- Gate decisions and closed gates: `docs/blueprint/gate-register.md`
- Known limits and deferred scope: `docs/blueprint/known-limitations.md`

## Live addresses

- Website: https://esicomsuppliers-frontend-rgli.vercel.app
- Customer upload page: https://esicomsuppliers-frontend-rgli.vercel.app/upload
- Staff dashboard: https://esicomsuppliers-frontend-rgli.vercel.app/dashboard
- Backend health check: https://esicom-backend.onrender.com/api/health/
- Django admin: https://esicom-backend.onrender.com/admin/

The Render free web service sleeps when idle. The first request after a quiet
period can take up to one minute. Daily jobs run when a request reaches the
backend, so keep the 10-minute ping active or run the daily job from an
external scheduler after go-live.

## Deferred future scope (not in Release 1)

- M-Pesa Daraja / STK push automation.
- Automated WhatsApp notifications.
- Automated eTIMS submission.
- 3D design studio.

## Owner handover sign-off

Owner name: ____________________  Date: ____________  Signature: ____________________
