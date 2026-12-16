# Known limitations and deferred future scope

## Deferred future scope (not in Release 1)
- **Daraja / M-Pesa STK push**: models (`DarajaTransaction`, `PaymentReviewQueue`) exist for future use only. M-Pesa payments are recorded manually with the transaction code. Do not enable without a separate approved gate.
- **WhatsApp notifications**: only a click-to-chat link using the owner-approved number may be shown. No automated WhatsApp sending.
- **3D design studio** for branding: not built.

## Current limitations
- Refund-due reminders email the owner once per day for each cancelled paid order with a pending refund, until the refund is recorded. The dashboard and Returns page show the same queue and let the owner record the refund.
- Scheduled jobs use the existing request-triggered daily job system (middleware plus the 10-minute ping workflow). If the backend is asleep at a scheduled minute, the job runs on the next request and catches up the most recent due report. A separate external scheduler is still needed for exact-minute execution when no requests arrive.
- Scheduled report emails send the saved CSV file to owner accounts (plus `LEDGER_OWNER_EMAIL`). Daily reports are generated at 20:00; weekly and monthly reports are emailed when generated. A copy to the office disk is not automated.
- KRA exports produce CSV and basic XLSX for manual filing only; there is no eTIMS integration or automated KRA submission.
- Automatic low-stock repeat notifications follow the existing `Alert` rules; per-recipient repeat cadence from G-24 must be confirmed in settings.
- Public website content is edited through the existing quotes/content tables; no new page builder was added in Steps 41-50.
- The dashboard has screens for Dashboard, Expenses, Returns, Branding jobs, and the Reports page has Archive and KRA export tabs. Owner actions for refunds and pending stock-event approvals are available; the Branding production form now lets the user select plain stock items.
- Operational steps 45-50 (cloud backup drill, staging deployment, owner UAT, opening balances, production go-live, handover) are documented runbooks and checklists. They need the owner, real hosting/DNS and production data, so they must be executed by the owner on real infrastructure.
- Live dependency/penetration scans and SPF/DKIM verification need the staging URL and DNS control.
