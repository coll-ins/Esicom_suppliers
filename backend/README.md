# Esicom Django API

## Local setup (Windows Command Prompt)

```cmd
cd backend
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 8000
```

Keep this terminal open. The API is at `http://127.0.0.1:8000/api/quote/`; health check: `http://127.0.0.1:8000/api/health/`. The default development email backend does not deliver real email. Quote enquiries are still saved locally, while choosing email for a file submission returns a clear "email is not configured" error. Configure SMTP before testing real email delivery.

## QR file submissions

The static website provides `/file-qr/` for printing the QR and `/send-file/` for the upload form. The QR PNG is served by `GET /api/file-upload-qr/`; `POST /api/file-submissions/` accepts one PDF, JPG, PNG, or WebP file up to 50 MB. PDFs can be converted to DOCX; images can be converted between JPEG, PNG, and WebP. PDF-to-Word conversion is best-effort and may change complex layouts; scanned PDFs need OCR for editable text. Visitors choose email or WhatsApp. Email sends the actual file as an attachment to Esicom, limited to 15 MB because email providers commonly cap attachment size. WhatsApp opens the phone's file-share screen; the visitor selects Esicom's chat and confirms Send. A website cannot send WhatsApp files silently.

File submissions appear under **File submissions** in Django Admin. The email notification includes the actual file attachment, a private backup download link and a staff admin link. WhatsApp submissions are saved for staff but do not also send an email. Files live under `MEDIA_ROOT/private/`, are not served as public media, and remain available until staff deletes the submission; deleting the record in the admin also removes original and converted files. The upload endpoint allows up to 200 attempts per client IP per hour. Configure SMTP for email delivery. Only `catalog/` and `pages/` media paths are served; `/media/private/` and all other media paths return 404. Staff downloads require an authenticated admin session. The upload workflow's random-token download URL is a bearer link, so keep it private and delete submissions when no longer needed. Configure `ESICOM_PUBLIC_SITE_URL` to the real public HTTPS website origin before printing the QR; it defaults to `http://localhost:4173` for local development.

Admin: `http://127.0.0.1:8000/admin/` — sign in with the superuser you created. Choose **Open visual website editor** in the admin header to open the website preview and click wording or a photo to select it. The side panel changes selected text, font, size, colour, visibility or photo; header and footer changes are shared across pages. Use **Add a section** to add new text and optional photo content to the open page. **Website pages** edits page headings, copy and optional hero photos. **Website photos** replaces built-in photographs used across the existing design; delete a replacement to restore the original. **Products & merchandise** manages product cards and photos. **Extra page sections** manages added sections. Only published content is public. Uploads must be JPG, PNG or WebP and no larger than 8 MB. The editor changes content within existing layouts; new page templates and structural redesigns require a developer. **Quote requests** contains submitted enquiries. Do not share admin credentials.

For a separate frontend/backend deployment, set `ESICOM_EDITOR_PREVIEW_URL` to the deployed frontend URL. Configure the frontend API base URL and Django `CORS_ALLOWED_ORIGINS` as described in the root README so the preview can load saved content.

The public site reads published copy, products, and editor images from `GET /api/site-content/`. On Render, attach a persistent disk and set `DJANGO_MEDIA_ROOT` to its media directory; Django serves only public `catalog/` and `pages/` images. Customer submissions remain under `/media/private/` and are never served directly. The included Nginx example adds a second private-path block for self-hosted deployments. See the root README for Render/Vercel setup.

## Email notifications

For Gmail, enable 2-Step Verification on `esicomsuppliers@gmail.com` and create a Google App Password for the website. In the backend host's environment-variable settings, set `DJANGO_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=true`, `EMAIL_HOST_USER=esicomsuppliers@gmail.com`, `EMAIL_HOST_PASSWORD` to the generated App Password, and `DEFAULT_FROM_EMAIL=esicomsuppliers@gmail.com`. Restart the backend and send a small test file to confirm delivery. Use the App Password, not the account's normal password, and never share or commit it. These settings are read from process environment variables; a local `.env` file is not loaded automatically.

On Windows, stop any existing backend server with Ctrl+C, then start a Gmail-configured local server from PowerShell using `powershell -ExecutionPolicy Bypass -File "C:\Users\ADMIN\Downloads\Esicom-Suppliers-Website\backend\start_with_gmail.ps1"`. The script prompts securely for the App Password, verifies SMTP login, and starts Django only after a successful check. Keep that PowerShell window open; the upload page must use this server on port 8000.

## Production checklist

- Set `DJANGO_DEBUG=false`, a long unique `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, and exact `CORS_ALLOWED_ORIGINS`.
- Use PostgreSQL for production, HTTPS, a managed Redis/shared cache for rate limiting, backups and monitoring.
- Set `ESICOM_PUBLIC_SITE_URL` to the public HTTPS frontend origin and verify `/media/private/` returns 404. Delete submissions staff no longer needs from Django Admin.
- Configure real SMTP delivery and test receipt at `esicomsuppliers@gmail.com`.
- Add production security settings (secure cookies, HTTPS redirect, HSTS) at the hosting/proxy layer once HTTPS is confirmed.
- The public form endpoint is intentionally CSRF-exempt because it accepts cross-origin JSON from a public site; it validates inputs, includes a honeypot, and applies basic IP throttling. Put stronger edge rate limiting/WAF in front for production.

## Database tests and backup verification

The regular backend suite uses the fail-closed in-memory SQLite settings:

```powershell
python -m pytest -q
python manage.py check --settings=config.settings_test
python manage.py makemigrations --check --dry-run --settings=config.settings_test
```

PostgreSQL CI uses PostgreSQL 16. The repository does not identify the PostgreSQL major version used by production, so 16 is a pinned CI test baseline, not a claim about the deployed server. Local PostgreSQL must provide `createdb`, `dropdb`, `pg_dump`, and `pg_restore`; use a local server/user with permission to create and drop databases. The application dependency `psycopg[binary]` is already in `requirements.txt`.

Configure PostgreSQL tests with dedicated local-only targets. These names are used as database names for test-only connections; create them once with `createdb` and a test-only user, then Django creates separate databases prefixed with `test_` for each suite run. Both target database names must be distinct and begin with `esicom_test_`. The user must be able to create databases. Do not set `DATABASE_URL` or `NEON_DATABASE_URL`:

```powershell
$env:ESICOM_TEST_PG_HOST = "127.0.0.1"
$env:ESICOM_TEST_PG_PORT = "5432"
$env:ESICOM_TEST_PG_USER = "esicom_test"
$env:ESICOM_TEST_PG_PASSWORD = "<local test-user password>"
$env:ESICOM_TEST_PG_ALLOWED_HOSTS = "127.0.0.1"
$env:ESICOM_TEST_PG_ALLOWED_SERVER_ADDRESSES = "127.0.0.1"
$env:ESICOM_TEST_PG_DEFAULT_DB = "esicom_test_default"
$env:ESICOM_TEST_PG_NEON_DB = "esicom_test_neon"
$env:PGPASSWORD = $env:ESICOM_TEST_PG_PASSWORD
createdb --no-password --host=127.0.0.1 --port=5432 --username=esicom_test esicom_test_default
createdb --no-password --host=127.0.0.1 --port=5432 --username=esicom_test esicom_test_neon
Remove-Item Env:PGPASSWORD
```

The settings reject inherited database URLs, remote hosts, invalid or shared target names, and missing configuration. Connections must go through a loopback client host, and the server's reported address must exactly match an explicitly allowed private or loopback IP address. For local PostgreSQL, use `127.0.0.1`; CI resolves and allows only its disposable service-container address. The `default` and `neon` aliases use separate PostgreSQL databases. Redis, Cloudinary, email, media, and daily jobs remain isolated as in the SQLite test configuration.

Run the complete PostgreSQL checks from `backend/`:

```powershell
python -m pytest -q
python -m pytest -q ledger/tests/postgres_tests.py
python manage.py check --settings=config.settings_test_postgres
python manage.py makemigrations --check --dry-run --settings=config.settings_test_postgres
python manage.py verify_postgres_backup --settings=config.settings_test_postgres
```

`ledger/tests/postgres_tests.py` exercises real PostgreSQL row locking and concurrent duplicate-sale requests. The management command creates uniquely named synthetic source and restore databases on an explicitly permitted server, uses `pg_dump` and `pg_restore`, checks records and relationships, constraints, indexes, and sequence advancement, then drops only the databases it created. It does not back up application data. A normal command failure reports the failing utility/check and attempts cleanup; if the process is forcibly terminated, inspect any uniquely prefixed temporary database before removing it. Never use these settings or this verifier with a production database.

### Production backup and isolated recovery

Use the database provider's supported backup facilities and/or a separately controlled logical dump process for production. A logical dump can be created with PostgreSQL's `pg_dump` in custom format; protect credentials using a private `PGPASSFILE` or the provider's recommended secret mechanism, write only to a new restricted backup path, and verify it with `pg_restore --list` before moving it to protected off-site storage. Do not put dump files in the repository. Restore only into a separately created, isolated database after checking the exact target host and database; never use `pg_restore --clean` or `--create` against an unknown target. The CI verifier is deliberately synthetic and does not create, access, or restore production backups.

For Neon recovery, first check the actual project's configured history window and plan in the Neon Console; this repository cannot verify either. Neon documents instant restore from history (using a timestamp or LSN), branches from a past point, and Time Travel queries. Create a separate recovery branch from the desired historical point and connect only to that branch to validate data and the application. Do not target the production branch with an instant restore: Neon describes instant restore as a full overwrite of the selected branch's database timeline, and it applies across databases on that branch. Keep the recovered branch isolated until checks are complete.

Record the project and source/target branch identifiers, timestamp or LSN, history-window setting, relevant row counts/relationships, migration and Django check output, application smoke-test results, and the operator/time. Decide whether and how to promote recovered data only through a separately approved production change. A successful CI dump/restore round trip proves only the logical procedure against synthetic PostgreSQL data; no production Neon recovery drill has been performed.

PostgreSQL dumps and point-in-time recovery do not protect Cloudinary media, uploaded documents or other files outside PostgreSQL, application secrets, or other external assets. Back those up separately and test their recovery independently.

Neon references: [Instant restore](https://neon.com/docs/postgres/backup-restore/branch-restore), [history window](https://neon.com/docs/postgres/backup-restore/history-window), and [branching](https://neon.com/docs/introduction/branching).
