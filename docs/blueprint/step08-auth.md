# Step 08 — Authentication, customer accounts and recovery

Date: 2026-12-15. Branch: `freebuff/use-esicom-repo-with-my-credentials`.

## What was built

### Internal users and roles

- `Profile.role` now supports `owner`, `admin`, `staff` and `delivery` (migration `0007_step08_auth`, choices only).
- Owner creates internal accounts at `POST /api/ledger/users/` with `role` = `admin`, `staff` or `delivery`. Creating an `owner` or an unknown role is rejected. Staff cannot call this endpoint.
- If no password is supplied, the account is created with an unusable password and a one-time 15-minute invitation code is emailed. The invitee sets a password through `POST /api/ledger/auth/reset/confirm/`.
- Login and logout stay at `POST /api/ledger/auth/login/` and `POST /api/ledger/auth/logout/`. All internal roles use the same password login. Wrong password messages are identical for known and unknown emails.
- Existing 5 wrong passwords / 15-minute lock stays in place for internal login and customer login, including unknown emails.

### Customer signup, verification and login (G-21)

- `POST /api/ledger/auth/customer/signup/` creates a Django login user linked to a new `Customer` (`Customer.account_user`) and emails a 6-digit verification code.
- Signup rejects duplicate emails (customer or user), rejects any `role` field, and creates a pay-first customer (`billing=per_sale`, `allow_partial=False`, `payment_terms_days=0`). It never creates an internal `Profile`.
- `POST /api/ledger/auth/customer/verify/` checks the code (15-minute expiry, single use, 5-attempt limit) and sets `Customer.email_verified_at`. Ordering in Step 24/25 will require this field.
- `POST /api/ledger/auth/customer/verify/resend/` sends a new code for an unverified account with rate limiting.
- `POST /api/ledger/auth/customer/login/` and `logout/` let customers use the portal with email and password. A customer session cannot access dashboard endpoints or two-step settings.
- Forgot-password now finds both internal users and customer accounts (`auth.find_account`), so both can reset with the same 15-minute single-use code flow.
- Customer email edits by owner/staff are audited with before/after values. Editing an email clears verification, updates the linked login email when present, and sends a new verification code. Duplicate emails are rejected on create and edit; the owner resolves duplicates by changing or removing the first email and reusing the address.

### Optional two-step login for owner/admin (G-14)

- Email-code two-step is optional and only owner/admin can use it. Staff and customers get HTTP 403.
- `POST /api/ledger/auth/mfa/enable/` sends a code; `POST /api/ledger/auth/mfa/enable/confirm/` turns two-step on and audits it.
- `POST /api/ledger/auth/login/` with two-step on returns `{"mfa_required": true}` and emails a 10-minute single-use code. No session starts until `POST /api/ledger/auth/mfa/verify/` accepts the code.
- `POST /api/ledger/auth/mfa/disable/` turns two-step off after checking the current password and audits it.
- `POST /api/ledger/users/<id>/reset-mfa/` is owner-only and resets an **admin** two-step setting. It refuses the owner account and non-admin accounts.
- Owner recovery: `POST /api/ledger/auth/mfa/recover/` sends a code to the owner email after checking the owner password; `POST /api/ledger/auth/mfa/recover/confirm/` verifies the code and turns the owner's two-step off, ends old sessions and audits the recovery.
- All codes are stored as keyed hashes, expire, work once and limit wrong attempts.

### Security configuration review

- Passwords use Django's password hashers (PBKDF2) and the four configured password validators.
- Sessions: `HttpOnly` default true, `SameSite=Lax`, 5-year age (users stay logged in until logout), secure cookie and HTTPS redirect/HSTS enabled when `DEBUG` is false.
- CSRF middleware is active; logged-in requests and public POST endpoints enforce CSRF.
- Rate limits: 5 wrong passwords then 15-minute lock (known and unknown emails), password reset 3 codes per user per hour and 10 requests per email per hour, signup 40 per IP per hour, verification resend 10 per email per hour, owner recovery 10 per email per hour, two-step 5 codes per user/purpose per hour and 5 wrong attempts per code.
- No secrets or account data are added to logs or responses; signup/verify/recovery/owner-reset responses are generic.

### Migration

- Name: `ledger.0007_step08_auth`
- Depends on: `ledger.0006_step07_controls`
- Changes: add `profile.mfa_enabled`; extend `profile.role` choices; add `customer.account_user`, `email_verified_at`, `verification_code_hash`, `verification_expires_at`, `verification_attempts`; create `two_step_code`. Reversible, no data deleted.

## Test evidence

Command: `cd backend && .venv/Scripts/python.exe -m pytest -q ledger/tests/test_step08_auth.py`
Result: **13 passed** (exit 0, 59.78s).

Tests cover:
- Owner creates admin/delivery accounts; each role logs in and logs out.
- Invitation without password sends a code; unusable password fails; reset code activates the account.
- Owner cannot create another owner; staff cannot create users.
- Invalid credentials give the same message for existing and unknown emails.
- Reset code expiry and single-use rejection.
- Customer signup: verification required, duplicate email rejected, pay-first fields set, wrong code rejected, correct code verifies, reuse rejected, verify audited as customer.
- Verification expiry and resend flow.
- Customer signup role field rejected; customer session blocked from dashboard and MFA; customer login/logout.
- Staff email edit audited with before/after; duplicate customer email rejected on create/edit; owner resolves by changing the first email.
- Admin two-step enable, login challenge, verify, code reuse/expiry rejection, password-confirmed disable.
- Staff and customer cannot enable two-step.
- Owner resets admin two-step; owner cannot use admin reset; owner recovers own account by email code and logs in with password only.
- Security configuration review assertions.

Other checks:
- `python -m pytest -q` — **211 passed, 8 failed** in 295.09s; the 8 failures are the same baseline WeasyPrint/Pango (`libgobject-2.0-0`) failures from Step 01. No new failures.
- `manage.py makemigrations --check --dry-run --settings=config.settings_test` → `No changes detected`.
- `manage.py check --settings=config.settings_test` → `System check identified no issues (0 silenced).`
- Ruff on changed ledger files → `All checks passed!`.
