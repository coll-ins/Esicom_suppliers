# Known limitations and deferred future scope

## Deferred future scope (not in Release 1)
- **Daraja / M-Pesa STK push**: models (`DarajaTransaction`, `PaymentReviewQueue`) exist for future use only. M-Pesa payments are recorded manually with the transaction code. Do not enable without a separate approved gate.
- **WhatsApp notifications**: only a click-to-chat link using the owner-approved number may be shown. No automated WhatsApp sending.
- **3D design studio** for branding: not built.

## Current limitations
- Refund due timer (24 hours from completed inspection) is shown on the dashboard as a pending list; there is no background overdue-email scheduler for refunds yet. The owner sees the list and records the refund.
- Weekly and monthly report emails are manual via `emails.send_report_ready`; automatic scheduling must be configured in the deployment scheduler.
- KRA exports produce CSV and basic XLSX for manual filing only; there is no eTIMS integration or automated KRA submission.
- Automatic low-stock repeat notifications follow the existing `Alert` rules; per-recipient repeat cadence from G-24 must be confirmed in settings.
- Public website content is edited through the existing quotes/content tables; no new page builder was added in Steps 41-50.
- The dashboard now has screens for Dashboard, Expenses, Returns, Branding jobs, and the Reports page has Archive and KRA export tabs. Branding production plain-item consumption needs API/service calls or a later UI field; the screen starts production without plain items.
- Operational steps 45-49 (cloud backup, staging, production deployment, UAT and go-live) are documented runbooks and must be executed by the owner on real infrastructure.
