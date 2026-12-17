# Step 46 and 49 — Deployment, staging rehearsal and production go-live runbook

> Operational runbook. Staging and production execution require the real hosting account, domain and secrets (G-18 to G-20). Run the commands from the approved release commit.

## Build and deploy
1. Confirm the release commit on `main` is green in CI/full test suite.
2. Build the versioned container image: `docker build -t esicom-backend:<commit> backend/`.
3. Apply migrations using the documented procedure: `python manage.py migrate` (after a pre-deploy backup).
4. Collect static files if serving via Django/WhiteNoise.
5. Start with Gunicorn (`backend/Dockerfile` CMD) behind HTTPS.

## Large file upload check
- Release 1 accepts files up to 200 MB in Django. Before release, verify the complete browser → Vercel rewrite → Render service → persistent disk path with a private synthetic 200 MB file, including a slow connection and a failed email-provider case.
- Vercel documents a 120-second maximum for external proxied requests. A client connection or provider can take longer; the product does not promise actual 200 MB delivery within two seconds. Email attaches files only up to 15 MB; larger uploads are kept private and staff are directed to the authenticated dashboard.
- If the upload path times out or the configured Render disk cannot hold expected submissions, do not claim 200 MB support in production until infrastructure is changed and reverified.

## Environment variables (names only)
`DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `ESICOM_ENV=production`, `DATABASE_URL`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DJANGO_MEDIA_ROOT`, email provider settings (`DJANGO_EMAIL_BACKEND`, `EMAIL_HOST*`, `DEFAULT_FROM_EMAIL`, `ESICOM_ENQUIRY_EMAIL`, or Gmail OAuth / Brevo keys), `REDIS_URL` if caching is configured. Keep values in the secret manager.

## Scheduled jobs
- The application runs daily reminders, scheduled reports and refund-due reminders after API requests through `DailyJobsMiddleware`. Keep the 10-minute ping workflow active, or call `python manage.py run_daily_jobs` from an external scheduler.
- Report times use Africa/Nairobi: daily at 20:00, weekly on Sunday at 20:00 for the completed Sunday-Saturday week, and monthly on the 1st at 08:00 for the previous month. Confirm job logs show success and the owner receives weekly/monthly emails.
- The monthly report locks that accounting month. Check the report archive and `ReportRun.emailed_at` after the first scheduled run.

## Smoke test list
- Health endpoint/load, login as owner, role checks, POS sale, payment and receipt, stock FIFO consumption, return inspection, branding job flow, report generation, KRA export, backup check.
- No fake sales or payments in production; use read/check views only.

## Rollback
- Keep the previous image tag. Roll back the application image without deleting committed financial data.
- If a migration must be reversed after transactions begin, reconcile and correct with forward migrations or reversal journals; never delete journal entries.

## Monitoring
- Application errors, failed jobs, email queue, backup completion, pending approvals, refunds near/over 24 hours, overdue invoices, low stock, backorders, unbalanced journals.

## Rollback record
Record deployment commit, deployment log, smoke-test results, rollback test outcome and owner go-live confirmation in the release record.
