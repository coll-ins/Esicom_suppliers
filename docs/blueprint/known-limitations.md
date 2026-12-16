# Known limitations and deferred future scope

## Deferred future scope (not in Release 1)
- **Daraja / M-Pesa STK push**: models (`DarajaTransaction`, `PaymentReviewQueue`) exist for future use only. M-Pesa payments are recorded manually with the transaction code. Do not enable without a separate approved gate.
- **WhatsApp notifications**: only a click-to-chat link using the owner-approved number may be shown. No automated WhatsApp sending.
- **3D design studio** for branding: not built.

## Current limitations
- Refund-due reminders now email the owner once per day for each cancelled paid order with a pending refund, until the refund is recorded. The dashboard still shows the same refund-due list.
- Scheduled jobs use the existing request-triggered daily job system (middleware plus the 10-minute ping workflow). If the backend is asleep at a scheduled minute, the job runs on the next request and catches up the most recent due report. A separate external scheduler is still needed for exact-minute execution when no requests arrive.
- Scheduled report emails send the saved CSV file to owner accounts (plus `LEDGER_OWNER_EMAIL`). Daily reports are generated at 20:00; weekly and monthly reports are emailed when generated. A copy to the office disk is not automated.
- KRA exports produce CSV and basic XLSX for manual filing only; there is no eTIMS integration or automated KRA submission.
- Automatic low-stock repeat notifications follow the existing `Alert` rules; per-recipient repeat cadence from G-24 must be confirmed in settings.
- Public website content is edited through the existing quotes/content tables; no new page builder was added in Steps 41-50.
- The dashboard now has screens for Dashboard, Expenses, Returns, Branding jobs, and the Reports page has Archive and KRA export tabs. Branding production plain-item consumption needs API/service calls or a later UI field; the screen starts production without plain items.
- Operational steps 45-49 (cloud backup, staging, production deployment, UAT and go-live) are documented runbooks and must be executed by the owner on real infrastructure.
