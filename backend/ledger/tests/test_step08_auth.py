"""Step 08 — authentication, customer accounts and recovery."""

import re
from datetime import timedelta

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client
from django.utils import timezone

from ledger.models import AuditLog, Customer, PasswordResetCode, TwoStepCode

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db
User = get_user_model()


def post(client, url, data=None):
    return client.post(url, data or {}, content_type="application/json")


def code_from_last_mail():
    return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)


def test_owner_creates_admin_delivery_and_staff_can_login_and_logout(owner_client):
    for role, email in (("admin", "admin08@example.com"), ("delivery", "delivery08@example.com")):
        response = post(
            owner_client,
            "/api/ledger/users/",
            {"name": f"{role.title()} Person", "email": email, "password": "Strong-Pass-2026!", "role": role},
        )
        assert response.status_code == 201, response.content
        assert response.json()["role"] == role
        client = Client()
        login = post(client, "/api/ledger/auth/login/", {"email": email, "password": "Strong-Pass-2026!"})
        assert login.status_code == 200 and login.json()["role"] == role
        assert post(client, "/api/ledger/auth/logout/").status_code == 200
        assert client.get("/api/ledger/auth/me/").status_code == 403


def test_invitation_creates_account_with_unusable_password_then_reset(owner_client):
    response = post(
        owner_client,
        "/api/ledger/users/",
        {"name": "Delivery One", "email": "invite08@example.com", "role": "delivery"},
    )
    assert response.status_code == 201 and response.json()["role"] == "delivery"
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["invite08@example.com"]
    client = Client()
    wrong = post(
        client,
        "/api/ledger/auth/login/",
        {"email": "invite08@example.com", "password": "Strong-Pass-2026!"},
    )
    assert wrong.status_code == 400
    code = code_from_last_mail()
    confirm = post(
        client,
        "/api/ledger/auth/reset/confirm/",
        {"email": "invite08@example.com", "code": code, "password": "Invited-Pass-2026!"},
    )
    assert confirm.status_code == 200
    login = post(
        client,
        "/api/ledger/auth/login/",
        {"email": "invite08@example.com", "password": "Invited-Pass-2026!"},
    )
    assert login.status_code == 200


def test_owner_cannot_create_owner_or_staff_cannot_create_users(owner_client, staff_client):
    response = post(
        owner_client,
        "/api/ledger/users/",
        {"name": "Second Owner", "email": "owner2@example.com", "password": "Strong-Pass-2026!", "role": "owner"},
    )
    assert response.status_code == 400
    assert (
        post(
            staff_client,
            "/api/ledger/users/",
            {"name": "Sneaky", "email": "sneaky@example.com", "password": "Strong-Pass-2026!", "role": "admin"},
        ).status_code
        == 403
    )


def test_invalid_credentials_do_not_reveal_whether_an_account_exists(owner):
    existing = post(Client(), "/api/ledger/auth/login/", {"email": owner.email, "password": "wrong"})
    unknown = post(Client(), "/api/ledger/auth/login/", {"email": "nobody08@example.com", "password": "wrong"})
    assert existing.status_code == unknown.status_code == 400
    assert existing.json()["detail"] == unknown.json()["detail"]
    assert "Wrong email or password" in existing.json()["detail"]


def test_reset_code_expires_and_cannot_be_reused(owner):
    client = Client()
    post(client, "/api/ledger/auth/reset/request/", {"email": owner.email})
    code = code_from_last_mail()
    PasswordResetCode.objects.filter(user=owner).update(expires_at=timezone.now() - timedelta(minutes=1))
    expired = post(
        client,
        "/api/ledger/auth/reset/confirm/",
        {"email": owner.email, "code": code, "password": "New-Pass-2026!x"},
    )
    assert expired.status_code == 400 and "expired or was already used" in expired.json()["detail"]
    post(client, "/api/ledger/auth/reset/request/", {"email": owner.email})
    fresh = code_from_last_mail()
    ok = post(
        client,
        "/api/ledger/auth/reset/confirm/",
        {"email": owner.email, "code": fresh, "password": "New-Pass-2026!x"},
    )
    assert ok.status_code == 200
    reuse = post(
        client,
        "/api/ledger/auth/reset/confirm/",
        {"email": owner.email, "code": fresh, "password": "Another-Pass-2026!"},
    )
    assert reuse.status_code == 400


def test_customer_signup_requires_email_verification_and_rejects_duplicates(customer):
    client = Client()
    body = {
        "name": "New Customer",
        "email": "newcust08@example.com",
        "phone": "0712345678",
        "password": "Customer-Pass-2026!",
    }
    response = post(client, "/api/ledger/auth/customer/signup/", body)
    assert response.status_code == 201, response.content
    assert response.json()["email_verified"] is False
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["newcust08@example.com"]
    customer = Customer.objects.get(email="newcust08@example.com")
    assert customer.account_user_id is not None and customer.email_verified_at is None
    assert customer.billing == Customer.Billing.PER_SALE
    assert customer.allow_partial is False and customer.payment_terms_days == 0

    duplicate = post(client, "/api/ledger/auth/customer/signup/", {**body, "name": "Second Try"})
    assert duplicate.status_code == 400 and "already uses this email" in duplicate.json()["detail"]
    assert post(client, "/api/ledger/auth/customer/signup/", {**body, "email": "acme@example.com"}).status_code == 400

    code = code_from_last_mail()
    wrong = "000000" if code != "000000" else "111111"
    assert post(client, "/api/ledger/auth/customer/verify/", {"email": body["email"], "code": wrong}).status_code == 400
    verified = post(client, "/api/ledger/auth/customer/verify/", {"email": body["email"], "code": code})
    assert verified.status_code == 200 and verified.json()["email_verified"] is True
    customer.refresh_from_db()
    assert customer.email_verified_at is not None
    assert post(client, "/api/ledger/auth/customer/verify/", {"email": body["email"], "code": code}).status_code == 400
    event = AuditLog.objects.filter(action="verify_email", entity="customer", entity_id=str(customer.pk)).latest("id")
    assert event.role == "customer" and event.after == {"email_verified": True}


def test_customer_verification_code_expires_and_can_be_resent():
    client = Client()
    body = {
        "name": "Expiry Customer",
        "email": "expiry08@example.com",
        "password": "Customer-Pass-2026!",
    }
    assert post(client, "/api/ledger/auth/customer/signup/", body).status_code == 201
    code = code_from_last_mail()
    customer = Customer.objects.get(email=body["email"])
    Customer.objects.filter(pk=customer.pk).update(verification_expires_at=timezone.now() - timedelta(minutes=1))
    expired = post(client, "/api/ledger/auth/customer/verify/", {"email": body["email"], "code": code})
    assert expired.status_code == 400 and "expired" in expired.json()["detail"]
    assert post(client, "/api/ledger/auth/customer/verify/resend/", {"email": body["email"]}).status_code == 200
    fresh = code_from_last_mail()
    assert post(client, "/api/ledger/auth/customer/verify/", {"email": body["email"], "code": fresh}).status_code == 200


def test_customer_login_and_logout_and_no_dashboard_or_role_escalation():
    client = Client()
    body = {
        "name": "Portal Customer",
        "email": "portal08@example.com",
        "password": "Customer-Pass-2026!",
    }
    with_role = post(client, "/api/ledger/auth/customer/signup/", {**body, "role": "owner"})
    assert with_role.status_code == 400 and "cannot choose" in with_role.json()["detail"]
    assert not User.objects.filter(email=body["email"]).exists()
    assert post(client, "/api/ledger/auth/customer/signup/", body).status_code == 201
    user = User.objects.get(email=body["email"])
    assert not hasattr(user, "ledger_profile")
    assert not user.groups.exists()

    login = post(client, "/api/ledger/auth/customer/login/", {"email": body["email"], "password": body["password"]})
    assert login.status_code == 200 and login.json()["email_verified"] is False
    assert client.get("/api/ledger/home/").status_code == 403
    assert post(client, "/api/ledger/auth/mfa/enable/").status_code == 403
    wrong = post(Client(), "/api/ledger/auth/customer/login/", {"email": body["email"], "password": "wrong"})
    assert wrong.status_code == 400 and "Wrong email or password" in wrong.json()["detail"]
    assert post(client, "/api/ledger/auth/customer/logout/").status_code == 200


def test_staff_customer_email_edit_is_audited_and_duplicates_are_rejected(owner_client, staff_client):
    first = post(owner_client, "/api/ledger/customers/", {"name": "First Co", "email": "first08@example.com"})
    second = post(owner_client, "/api/ledger/customers/", {"name": "Second Co", "email": "second08@example.com"})
    assert first.status_code == second.status_code == 201
    first_id, second_id = first.json()["id"], second.json()["id"]
    edited = staff_client.patch(
        f"/api/ledger/customers/{first_id}/", {"email": "changed08@example.com"}, content_type="application/json"
    )
    assert edited.status_code == 200 and edited.json()["email"] == "changed08@example.com"
    event = AuditLog.objects.filter(action="update", entity="customer", entity_id=str(first_id)).latest("id")
    assert event.before["email"] == "first08@example.com" and event.after["email"] == "changed08@example.com"
    assert event.role == "staff"

    duplicate_new = post(
        owner_client, "/api/ledger/customers/", {"name": "Copy Co", "email": "changed08@example.com"}
    )
    assert duplicate_new.status_code == 400
    duplicate_edit = staff_client.patch(
        f"/api/ledger/customers/{second_id}/", {"email": "changed08@example.com"}, content_type="application/json"
    )
    assert duplicate_edit.status_code == 400
    resolved = owner_client.patch(
        f"/api/ledger/customers/{first_id}/", {"email": "resolved08@example.com"}, content_type="application/json"
    )
    assert resolved.status_code == 200
    again = post(owner_client, "/api/ledger/customers/", {"name": "Now Free Co", "email": "changed08@example.com"})
    assert again.status_code == 201


def enable_mfa(client):
    assert post(client, "/api/ledger/auth/mfa/enable/").status_code == 200
    code = code_from_last_mail()
    confirm = post(client, "/api/ledger/auth/mfa/enable/confirm/", {"code": code})
    assert confirm.status_code == 200 and confirm.json()["mfa_enabled"] is True


def test_admin_mfa_login_verify_code_expiry_and_disable(owner_client):
    post(
        owner_client,
        "/api/ledger/users/",
        {"name": "Admin Two", "email": "adminmfa08@example.com", "password": "Admin-Pass-2026!", "role": "admin"},
    )
    admin = Client()
    login = post(
        admin, "/api/ledger/auth/login/", {"email": "adminmfa08@example.com", "password": "Admin-Pass-2026!"}
    )
    assert login.status_code == 200
    enable_mfa(admin)
    assert post(admin, "/api/ledger/auth/logout/").status_code == 200

    fresh = Client()
    step1 = post(fresh, "/api/ledger/auth/login/", {"email": "adminmfa08@example.com", "password": "Admin-Pass-2026!"})
    assert step1.status_code == 200 and step1.json()["mfa_required"] is True
    assert fresh.get("/api/ledger/auth/me/").status_code == 403
    code = code_from_last_mail()
    wrong = post(fresh, "/api/ledger/auth/mfa/verify/", {"code": "000000" if code != "000000" else "111111"})
    assert wrong.status_code == 400
    ok = post(fresh, "/api/ledger/auth/mfa/verify/", {"code": code})
    assert ok.status_code == 200 and ok.json()["mfa_enabled"] is True
    assert fresh.get("/api/ledger/auth/me/").status_code == 200
    # A code cannot be reused on another login.
    assert post(fresh, "/api/ledger/auth/logout/").status_code == 200
    step1b = post(fresh, "/api/ledger/auth/login/", {"email": "adminmfa08@example.com", "password": "Admin-Pass-2026!"})
    assert step1b.json()["mfa_required"] is True
    assert post(fresh, "/api/ledger/auth/mfa/verify/", {"code": code}).status_code == 400
    # Expired code is rejected.
    new_code = code_from_last_mail()
    TwoStepCode.objects.filter(user__email="adminmfa08@example.com", purpose="login", used=False).update(
        expires_at=timezone.now() - timedelta(minutes=1)
    )
    assert post(fresh, "/api/ledger/auth/mfa/verify/", {"code": new_code}).status_code == 400

    # Disable needs the current password.
    admin2 = Client()
    admin2_login = post(
        admin2, "/api/ledger/auth/login/", {"email": "adminmfa08@example.com", "password": "Admin-Pass-2026!"}
    )
    assert admin2_login.json()["mfa_required"]
    admin2_code = code_from_last_mail()
    assert post(admin2, "/api/ledger/auth/mfa/verify/", {"code": admin2_code}).status_code == 200
    assert post(admin2, "/api/ledger/auth/mfa/disable/", {"password": "wrong"}).status_code == 400
    disabled = post(admin2, "/api/ledger/auth/mfa/disable/", {"password": "Admin-Pass-2026!"})
    assert disabled.status_code == 200 and disabled.json()["mfa_enabled"] is False


def test_staff_and_customer_cannot_enable_mfa(staff_client):
    assert post(staff_client, "/api/ledger/auth/mfa/enable/").status_code == 403
    customer = Client()
    body = {"name": "No MFA Customer", "email": "nomfa08@example.com", "password": "Customer-Pass-2026!"}
    assert post(customer, "/api/ledger/auth/customer/signup/", body).status_code == 201
    login = post(
        customer,
        "/api/ledger/auth/customer/login/",
        {"email": body["email"], "password": body["password"]},
    )
    assert login.status_code == 200
    assert post(customer, "/api/ledger/auth/mfa/enable/").status_code == 403


def test_owner_resets_admin_mfa_and_owner_recovers_own_by_email_code(owner_client, owner):
    admin_response = post(
        owner_client,
        "/api/ledger/users/",
        {
            "name": "Admin Reset",
            "email": "adminreset08@example.com",
            "password": "Admin-Pass-2026!",
            "role": "admin",
        },
    )
    admin_id = admin_response.json()["id"]
    admin = Client()
    post(admin, "/api/ledger/auth/login/", {"email": "adminreset08@example.com", "password": "Admin-Pass-2026!"})
    enable_mfa(admin)
    reset = post(owner_client, f"/api/ledger/users/{admin_id}/reset-mfa/")
    assert reset.status_code == 200 and reset.json()["mfa_enabled"] is False
    fresh_admin = Client()
    login = post(
        fresh_admin,
        "/api/ledger/auth/login/",
        {"email": "adminreset08@example.com", "password": "Admin-Pass-2026!"},
    )
    assert login.status_code == 200 and "mfa_required" not in login.json()
    # The owner cannot use the admin reset for their own account.
    assert post(owner_client, f"/api/ledger/users/{owner.pk}/reset-mfa/").status_code == 400

    owner_client.post("/api/ledger/auth/logout/")
    owner_login = post(owner_client, "/api/ledger/auth/login/", {"email": owner.email, "password": PASSWORD})
    assert owner_login.status_code == 200
    enable_mfa(owner_client)
    post(owner_client, "/api/ledger/auth/logout/")
    locked_out = Client()
    step1 = post(locked_out, "/api/ledger/auth/login/", {"email": owner.email, "password": PASSWORD})
    assert step1.status_code == 200 and step1.json()["mfa_required"] is True
    recover = post(locked_out, "/api/ledger/auth/mfa/recover/", {"email": owner.email, "password": PASSWORD})
    assert recover.status_code == 200
    code = code_from_last_mail()
    recovered = post(locked_out, "/api/ledger/auth/mfa/recover/confirm/", {"email": owner.email, "code": code})
    assert recovered.status_code == 200 and recovered.json()["mfa_enabled"] is False
    fresh_owner = Client()
    final = post(fresh_owner, "/api/ledger/auth/login/", {"email": owner.email, "password": PASSWORD})
    assert final.status_code == 200 and "mfa_required" not in final.json()
    assert AuditLog.objects.filter(action="mfa_recover", entity="user", entity_id=str(owner.pk)).exists()


def test_security_configuration_review():
    assert settings.SESSION_COOKIE_HTTPONLY is True
    assert settings.SESSION_COOKIE_SAMESITE == "Lax"
    assert settings.SESSION_COOKIE_AGE >= 24 * 3600
    assert settings.X_FRAME_OPTIONS == "DENY"
    assert "django.middleware.csrf.CsrfViewMiddleware" in settings.MIDDLEWARE
    assert any("PBKDF2" in hasher for hasher in settings.PASSWORD_HASHERS)
    assert len(settings.AUTH_PASSWORD_VALIDATORS) >= 4
