# Step 46 and 49 — Deployment, staging rehearsal and production go-live runbook

> Operational runbook. Staging and production execution require the real hosting account, domain and secrets (G-18 to G-20). Run the commands from the approved release commit.

## Build and deploy
1. Confirm the release commit on `main` is green in CI/full test suite.
2. Build the versioned container image: `docker build -t esicom-backend:<commit> backend/`.
3. Apply migrations using the documented procedure: `python manage.py migrate` (after a pre-deploy backup).
4. Collect static files if serving via Django/WhiteNoise.
5. Start with Gunicorn (`backend/Dockerfile` CMD) behind HTTPS.

## Environment variables (names only)
`DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `ESICOM_ENV=production`, `DATABASE_URL`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DJANGO_MEDIA_ROOT`, email provider settings (`DJANGO_EMAIL_BACKEND`, `EMAIL_HOST*`, `DEFAULT_FROM_EMAIL`, `ESICOM_ENQUIRY_EMAIL`, or Gmail OAuth / Brevo keys), `REDIS_URL` if caching is configured. Keep values in the secret manager.

## Scheduled jobs
- Daily jobs (`ledger.jobs.run_daily_jobs`) handle reminders and maintenance; confirm the scheduler timezone is Africa/Nairobi and job logs show success.
- Weekly/monthly report generation can be scheduled with `ledger.reports.generate_weekly_report` / `generate_monthly_report`.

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
