"""Dashboard API under /api/ledger/. Every endpoint needs a logged-in owner or staff user,
except login, CSRF and password reset."""

import base64
import hashlib
import json
import logging
import uuid
from datetime import date, timedelta
from functools import wraps
from io import BytesIO

import qrcode
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, logout
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.serializers.json import DjangoJSONEncoder
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.authentication import CSRFCheck
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response

from quotes.models import FileSubmission, QuoteRequest

from . import accounting, auth, emails, opening_balances, pdf, permissions, reports, services
from .auth import (
    IsCustomerAccount,
    IsLedgerUser,
    IsOwner,
    IsOwnerOrAdmin,
    PortalSessionAuthentication,
    is_admin_or_owner,
    is_owner,
)
from .blueprint_models import (
    Account,
    AccountingPeriod,
    ApprovalRequest,
    ReturnLine,
    SalesOrder,
    Service,
    StockEvent,
    Supplier,
)
from .models import (
    Alert,
    AuditLog,
    BusinessSettings,
    Customer,
    DocType,
    Document,
    Payment,
    Product,
    Profile,
    RequestKey,
    Role,
    SaleLine,
    StockMovement,
)
from .services import Item, LedgerError
from .validators import (
    clean_text,
    display_ke_phone,
    normalize_ke_phone,
    whole_kes,
    whole_qty,
)

User = get_user_model()
logger = logging.getLogger(__name__)


# ---------- helpers ----------


def handles_errors(fn):
    @wraps(fn)
    def wrapper(request, *args, **kwargs):
        try:
            return fn(request, *args, **kwargs)
        except (LedgerError, ValueError) as e:
            return Response({"detail": str(e)}, status=400)

    return wrapper


class HasLedgerPermission(BasePermission):
    """Checks one database-backed role permission (Step 09)."""

    message = "Your role cannot do this."
    codename = ""

    def has_permission(self, request, view):
        return permissions.has_permission(request.user, self.codename)


def require_permission(codename: str):
    return type("RequirePermission", (HasLedgerPermission,), {"codename": codename})


def ledger_view(methods, owner_only=False, admin_only=False, perm=None):
    """api_view + login required (+ owner/admin/role permission) + plain-English errors."""

    def deco(fn):
        fn = handles_errors(fn)
        if owner_only:
            perms = [IsOwner]
        elif admin_only:
            perms = [IsOwnerOrAdmin]
        elif perm:
            perms = [require_permission(perm)]
        else:
            perms = [IsLedgerUser]
        fn = permission_classes(perms)(fn)
        fn = authentication_classes([auth.LedgerSessionAuthentication])(fn)
        return api_view(methods)(fn)

    return deco


def enforce_csrf(request) -> str | None:
    """DRF marks API views csrf_exempt and only checks CSRF for logged-in users,
    so login and password reset run the same check here (stops login CSRF)."""
    check = CSRFCheck(lambda r: None)
    check.process_request(request)
    reason = check.process_view(request, None, (), {})
    return reason or None  # DRF's CSRFCheck returns the reason as text


def public_view(methods):
    def deco(fn):
        inner = handles_errors(fn)

        @wraps(fn)
        def guarded(request, *args, **kwargs):
            if enforce_csrf(request._request):
                return Response({"detail": "Your session expired. Refresh the page and try again."}, status=403)
            return inner(request, *args, **kwargs)

        guarded = permission_classes([AllowAny])(guarded)
        guarded = authentication_classes([])(guarded)
        return api_view(methods)(guarded)

    return deco


def body(request) -> dict:
    data = request.data
    if not isinstance(data, dict):
        raise ValueError("Send the form fields as JSON.")
    return data


def request_fingerprint(request) -> str:
    data = request.data
    if hasattr(data, "dict"):
        data = data.dict()
    payload = json.dumps(
        {"method": request.method, "path": request.path, "data": data},
        sort_keys=True,
        default=str,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def once(request, make):
    """Run make() once per Idempotency-Key (per user). A retry with the same payload gets the
    first answer back. Reusing the key with a different payload is rejected and audited."""
    key = str(request.headers.get("Idempotency-Key") or "").strip()[:64]
    if not key:
        with transaction.atomic():
            return Response(make(), status=201)
    fingerprint = request_fingerprint(request)
    try:
        with transaction.atomic():
            rk = RequestKey.objects.create(
                key=key, user=request.user, fingerprint=fingerprint
            )  # a concurrent retry waits here
            data = make()
            rk.response = json.loads(json.dumps(data, cls=DjangoJSONEncoder))
            rk.save(update_fields=["response"])
    except IntegrityError:
        with transaction.atomic():
            prev = RequestKey.objects.filter(key=key, user=request.user).first()
            if prev is None:
                raise
            if prev.fingerprint and prev.fingerprint != fingerprint:
                services.audit(
                    request.user,
                    "idempotency_conflict",
                    "request_key",
                    prev.pk,
                    "Rejected reuse of a save key with a different payload",
                    after={"path": request.path[:120], "fingerprint": fingerprint},
                )
                return Response(
                    {"detail": "This save key was used for a different request. Refresh the page and try again."},
                    status=409,
                )
        return Response(
            prev.response or {"detail": "Already saved. Refresh to see it."}, status=201 if prev.response else 409
        )
    return Response(data, status=201)


def parse_date(raw, field: str, *, required=False):
    if raw in (None, ""):
        if required:
            raise ValueError(f"{field} is required. Use the format YYYY-MM-DD, for example 2026-11-30.")
        return None
    try:
        return date.fromisoformat(str(raw))
    except ValueError:
        raise ValueError(f"{field} must be a date like 2026-11-30.") from None


def period(request, default_days=30):
    end = parse_date(request.query_params.get("to"), "To date") or services.today()
    start = parse_date(request.query_params.get("from"), "From date") or end - timedelta(days=default_days - 1)
    if start > end:
        raise ValueError("The From date must be on or before the To date.")
    return start, end


def flag(raw) -> bool:
    return raw in (True, "true", "1", 1, "on", "yes")


def pdf_response(content: bytes, filename: str, inline=True) -> HttpResponse:
    resp = HttpResponse(content, content_type="application/pdf")
    resp["Content-Disposition"] = f'{"inline" if inline else "attachment"}; filename="{filename}"'
    resp["Cache-Control"] = "private, no-store"
    return resp


# ---------- serializers (plain dicts; cost and profit only for the owner) ----------


def user_json(u):
    profile = getattr(u, "ledger_profile", None)
    role = profile.role if profile else permissions.role_of(u) or ""
    return {
        "id": u.pk,
        "name": u.get_full_name() or u.email,
        "email": u.email,
        "role": role,
        "mfa_enabled": bool(profile and profile.mfa_enabled),
        "active": u.is_active,
        "permissions": permissions.permissions_for(u),
    }


def customer_json(c, with_balance=True, balance=None):
    data = {
        "id": c.pk,
        "name": c.name,
        "phone": display_ke_phone(c.phone),
        "email": c.email,
        "address": c.address,
        "kra_pin": c.kra_pin,
        "billing": c.billing,
        "allow_partial": c.allow_partial,
        "credit_limit": c.credit_limit,
        "payment_terms_days": c.payment_terms_days,
        "pay_first": c.pay_first,
        "credit_eligible": c.credit_eligible,
        "credit_blocked": c.credit_blocked,
        "is_walk_in": c.is_walk_in,
        "active": c.active,
        "email_verified": bool(c.email_verified_at),
        "has_account": bool(c.account_user_id),
    }
    if balance is not None:
        data["balance"] = balance
    elif with_balance:
        data["balance"] = services.customer_balance(c)
    return data


def product_json(p, on_hand: int, owner: bool):
    status = "out" if on_hand <= 0 else ("reorder" if on_hand <= p.reorder_level else "ok")
    data = {
        "id": p.pk,
        "name": p.name,
        "unit": p.unit,
        "price": p.price,
        "vat_exempt": p.vat_exempt,
        "reorder_level": p.reorder_level,
        "pack_size": p.pack_size,
        "pack_label": p.pack_label,
        "photo": p.photo or "",
        "active": p.active,
        "on_hand": on_hand,
        "status": status,
    }
    if owner:
        data["cost_price"] = p.cost_price
    return data


def doc_status(d) -> str:
    if d.void:
        return "void"
    if d.doc_type != DocType.INVOICE:
        return "issued"
    bal = d.bal if hasattr(d, "bal") else d.balance()
    if bal <= 0:
        return "paid"
    if d.due_on and d.due_on < services.today():
        return "overdue"
    return "unpaid"


def document_json(d, detail=False):
    data = {
        "id": d.pk,
        "type": d.doc_type,
        "type_label": d.get_doc_type_display(),
        "number": d.number,
        "customer": {"id": d.customer_id, "name": d.customer.name},
        "issued_on": d.issued_on,
        "due_on": d.due_on,
        "subtotal": d.subtotal,
        "vat": d.vat,
        "total": d.total,
        "status": doc_status(d),
        "void": d.void,
        "etims_number": d.etims_number,
    }
    if d.doc_type == DocType.INVOICE:
        data["balance"] = d.bal if hasattr(d, "bal") else d.balance()
    if detail:
        data.update(
            {
                "lines": [
                    {
                        "description": ln.description,
                        "qty": ln.qty,
                        "unit_price": ln.unit_price,
                        "vat_exempt": ln.vat_exempt,
                        "amount": ln.amount,
                        "vat": ln.vat,
                        "product_id": ln.product_id,
                        "restock": ln.restock,
                    }
                    for ln in d.lines.all()
                ],
                "vat_percent": d.vat_percent,
                "void_reason": d.void_reason,
                "notes": d.notes,
                "related": {"id": d.related_id, "number": d.related.number} if d.related_id else None,
                "children": [
                    {"id": c.pk, "number": c.number, "type": c.doc_type, "void": c.void} for c in d.children.all()
                ],
                "payments": [
                    {
                        "id": a.payment_id,
                        "amount": a.amount,
                        "method": a.payment.get_method_display(),
                        "reference": a.payment.reference,
                        "received_on": a.payment.received_on,
                    }
                    for a in d.allocations.select_related("payment")
                ],
                "allow_partial": d.allow_partial,
                "partial_allowed": d.partial_allowed(),
                "customer_phone": display_ke_phone(d.customer.phone),
                "customer_email": d.customer.email,
                "whatsapp": {"phone": emails.whatsapp_phone(d.customer), "text": emails.whatsapp_text(d)},
            }
        )
    return data


def payment_json(p):
    return {
        "id": p.pk,
        "customer": {"id": p.customer_id, "name": p.customer.name},
        "amount": p.amount,
        "method": p.method,
        "method_label": p.get_method_display(),
        "reference": p.reference,
        "received_on": p.received_on,
        "paid_at": p.paid_at,
        "refunded": p.refunded,
        "unallocated": p.unallocated(),
        "void": p.void,
        "allocations": [
            {"invoice_id": a.invoice_id, "number": a.invoice.number, "amount": a.amount}
            for a in p.allocations.select_related("invoice")
        ],
        "receipt": next(({"id": r.pk, "number": r.number} for r in p.receipts.all() if not r.void), None),
    }


# ---------- input parsing ----------


def parse_customer_fields(data, *, partial=False, owner=False) -> dict:
    out = {}
    if not partial or "name" in data:
        out["name"] = clean_text(data.get("name"), "Customer name", min_len=2, max_len=160)
    if "phone" in data:
        out["phone"] = normalize_ke_phone(data["phone"]) if str(data["phone"] or "").strip() else ""
    if "email" in data:
        email = str(data.get("email") or "").strip()
        if email:
            try:
                validate_email(email)
            except ValidationError:
                raise ValueError("Email must look like name@example.com.") from None
        out["email"] = email
    for key, label, n in (("address", "Address", 200), ("kra_pin", "KRA PIN", 20)):
        if key in data:
            out[key] = clean_text(data.get(key), label, max_len=n)
    if "billing" in data:
        if data["billing"] not in Customer.Billing.values:
            raise ValueError("Billing must be 'One invoice per sale' or 'Running tab'.")
        out["billing"] = data["billing"]
    owner_fields = {
        "allow_partial",
        "credit_limit",
        "payment_terms_days",
        "pay_first",
        "credit_eligible",
        "credit_blocked",
        "blocked_reason",
    }
    if owner_fields & set(data) and not owner:
        raise ValueError("Only the owner can change part payments, credit limit or payment terms.")
    if "allow_partial" in data:
        out["allow_partial"] = flag(data["allow_partial"])
    if "credit_limit" in data:
        raw = data["credit_limit"]
        out["credit_limit"] = None if raw in (None, "") else whole_kes(raw, "Credit limit")
    if "payment_terms_days" in data:
        raw = data["payment_terms_days"]
        out["payment_terms_days"] = (
            None if raw in (None, "") else whole_qty(raw, "Payment terms (days)", minimum=0, maximum=365)
        )
    if "pay_first" in data:
        out["pay_first"] = flag(data["pay_first"])
    if "credit_eligible" in data:
        out["credit_eligible"] = flag(data["credit_eligible"])
    if "credit_blocked" in data:
        out["credit_blocked"] = flag(data["credit_blocked"])
    if "blocked_reason" in data:
        out["blocked_reason"] = clean_text(data.get("blocked_reason"), "Block reason", max_len=300)
    if "active" in data:
        out["active"] = flag(data["active"])
    return out


def _ensure_unique_customer_email(email, *, exclude_customer=None):
    email = str(email or "").strip()
    if not email:
        return
    dup_customers = Customer.objects.filter(email__iexact=email, is_walk_in=False)
    dup_users = User.objects.filter(email__iexact=email)
    if exclude_customer is not None:
        dup_customers = dup_customers.exclude(pk=exclude_customer.pk)
        if exclude_customer.account_user_id:
            dup_users = dup_users.exclude(pk=exclude_customer.account_user_id)
    if dup_customers.exists() or dup_users.exists():
        raise ValueError("Another customer or user already uses this email. The owner can resolve duplicates.")


def _rate_ok(key: str, limit: int, seconds: int) -> bool:
    count = cache.get(key, 0)
    if count >= limit:
        return False
    cache.set(key, count + 1, seconds)
    return True


def can_set_exempt(user) -> bool:
    return is_owner(user) or BusinessSettings.load().staff_can_set_vat_exempt


def parse_items(raw_items, *, allow_restock=False, can_exempt=True, with_vat=True) -> list[Item]:
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("Add at least one item.")
    if len(raw_items) > 200:
        raise ValueError("A document can have at most 200 lines.")
    items = []
    for n, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"Line {n} is not valid.")
        qty = whole_qty(raw.get("qty"), f"Line {n} quantity")
        if raw.get("product_id"):
            product = Product.objects.filter(pk=raw["product_id"], active=True).first()
            if not product:
                raise ValueError(f"Line {n}: that product no longer exists.")
            price = (
                product.price
                if raw.get("unit_price") in (None, "")
                else whole_kes(raw["unit_price"], f"Line {n} unit price")
            )
            desc = clean_text(raw.get("description") or product.name, f"Line {n} description", min_len=2, max_len=200)
            items.append(
                Item(desc, qty, price, product.vat_exempt, product, restock=allow_restock and flag(raw.get("restock")))
            )
        else:
            desc = clean_text(raw.get("description"), f"Line {n} description", min_len=2, max_len=200)
            price = whole_kes(raw.get("unit_price"), f"Line {n} unit price")
            exempt = flag(raw.get("vat_exempt"))
            if exempt and not can_exempt:
                raise ValueError(
                    f"Line {n}: only the owner can mark a line VAT exempt. The owner can allow staff in Settings."
                )
            items.append(Item(desc, qty, price, exempt))
    if not with_vat:  # VAT is charged only when the customer asks for an eTIMS invoice
        for it in items:
            it.vat_exempt = True
    return items


def parse_payment(data, *, required=True) -> dict | None:
    if not data:
        if required:
            raise ValueError("Enter the payment.")
        return None
    method = data.get("method")
    if method not in {"mpesa", "cash", "bank"}:
        raise ValueError("Choose how they paid: M-Pesa, Cash or Bank.")
    reference = clean_text(data.get("reference"), "Reference", max_len=60)
    if method == "mpesa" and not reference:
        raise ValueError("Enter the M-Pesa code, for example TKB7XY12AB.")
    overpay = data.get("overpay") or "refund"
    return {
        "amount": whole_kes(data.get("amount"), "Amount paid", minimum=1),
        "method": method,
        "reference": reference.upper() if method == "mpesa" else reference,
        "overpay": overpay,
    }


def customer_from(data, request) -> Customer:
    if flag(data.get("walk_in")):
        return services.walk_in_customer()
    if data.get("customer_id"):
        return get_object_or_404(Customer, pk=data["customer_id"], active=True)
    if isinstance(data.get("new_customer"), dict):
        fields = parse_customer_fields(data["new_customer"], owner=is_owner(request.user))
        _ensure_unique_customer_email(fields.get("email"))
        c = Customer.objects.create(**fields)
        services.audit(request.user, "create", "customer", c.pk, f"Added customer {c.name}", after=fields)
        return c
    raise ValueError("Pick a customer, add a new one, or choose Walk-in.")


# ---------- auth ----------


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf(request):
    return Response({"ok": True})


@public_view(["POST"])
def login_view(request):
    data = body(request)
    email = auth.normalize_email(data.get("email"))
    password = str(data.get("password") or "")
    if not email or not password:
        return Response({"detail": "Enter your email and password."}, status=400)
    locked = auth.check_lock(email)
    if locked:
        return Response({"detail": locked}, status=429)
    user = auth.find_user(email)
    ok = user and authenticate(request, username=user.get_username(), password=password)
    if not ok:
        return Response({"detail": auth.record_failure(email)}, status=400)
    auth.clear_failures(email)
    if user.ledger_profile.mfa_enabled and auth.is_admin_or_owner(user):
        code = auth.issue_two_step_code(user, "login")
        if not code:
            return Response({"detail": "Too many codes requested. Wait a few minutes and try again."}, status=429)
        request._request.session[auth.MFA_PENDING_KEY] = user.pk
        emails.send_two_step_code(user, code, "login")
        return Response({"mfa_required": True, "detail": "We sent a 6-digit code to your email."})
    auth.start_session(request._request, user)
    services.audit(user, "login", "user", user.pk, f"{user.email} logged in")
    return Response(user_json(user))


@ledger_view(["POST"])
def logout_view(request):
    logout(request._request)
    return Response({"ok": True})


@ledger_view(["POST"])
def logout_all(request):
    auth.end_all_sessions(request.user)
    services.audit(request.user, "logout_all", "user", request.user.pk, "Logged out on every device")
    logout(request._request)
    return Response({"ok": True})


@ledger_view(["GET"])
def me(request):
    s = BusinessSettings.load()
    return Response(
        {
            **user_json(request.user),
            "can_void": is_owner(request.user) or s.staff_can_void,
            "can_set_vat_exempt": is_owner(request.user) or s.staff_can_set_vat_exempt,
            "vat_percent": s.vat_percent,
        }
    )


@public_view(["POST"])
def reset_request(request):
    email = auth.normalize_email(body(request).get("email"))
    key = f"ledger-reset:{email}"
    if cache.get(key, 0) < 10:
        cache.set(key, cache.get(key, 0) + 1, 3600)
        user = auth.find_account(email) if email else None
        if user:
            code = auth.issue_reset_code(user)
            if code:
                emails.send_reset_code(user, code)
    return Response({"detail": "If that email has an account, we sent a 6-digit code to it. Check your inbox."})


@public_view(["POST"])
def reset_confirm(request):
    data = body(request)
    email = auth.normalize_email(data.get("email"))
    user = auth.find_account(email)
    if not user:
        return Response({"detail": "This code has expired or was already used. Ask for a new code."}, status=400)
    password = str(data.get("password") or "")
    with transaction.atomic():
        error = auth.check_reset_code(user, data.get("code", ""), use=False)
        if error:
            return Response({"detail": error}, status=400)
        try:  # check the new password before using up the code
            validate_password(password, user)
        except ValidationError as e:
            return Response({"detail": " ".join(e.messages)}, status=400)
        auth.check_reset_code(user, data.get("code", ""))
    user.set_password(password)
    user.save(update_fields=["password"])
    auth.end_all_sessions(user)
    auth.clear_failures(email)
    services.audit(user, "password_reset", "user", user.pk, f"{user.email} reset their password")
    return Response({"detail": "Password changed. Log in with your new password."})


@ledger_view(["POST"])
def change_password(request):
    data = body(request)
    if not request.user.check_password(str(data.get("current") or "")):
        return Response({"detail": "Your current password is wrong."}, status=400)
    new = str(data.get("new") or "")
    try:
        validate_password(new, request.user)
    except ValidationError as e:
        return Response({"detail": " ".join(e.messages)}, status=400)
    request.user.set_password(new)
    request.user.save(update_fields=["password"])
    auth.end_all_sessions(request.user)
    auth.start_session(request._request, request.user)
    services.audit(request.user, "password_change", "user", request.user.pk, "Changed password")
    return Response({"ok": True})


# ---------- two-step login (G-14) ----------


@public_view(["POST"])
def mfa_verify(request):
    code = str(body(request).get("code") or "").strip()
    pending = request._request.session.get(auth.MFA_PENDING_KEY)
    generic = {"detail": "That code is wrong or expired. Log in again."}
    if not pending or not code:
        return Response(generic, status=400)
    user = User.objects.filter(pk=pending, is_active=True, ledger_profile__isnull=False).first()
    if not user or not user.ledger_profile.mfa_enabled:
        request._request.session.pop(auth.MFA_PENDING_KEY, None)
        return Response(generic, status=400)
    with transaction.atomic():
        error = auth.check_two_step_code(user, "login", code)
        if error:
            return Response({"detail": error}, status=400)
    request._request.session.pop(auth.MFA_PENDING_KEY, None)
    auth.start_session(request._request, user)
    services.audit(user, "login", "user", user.pk, f"{user.email} logged in with a two-step code", after={"mfa": True})
    return Response(user_json(user))


@ledger_view(["POST"], admin_only=True)
def mfa_enable_request(request):
    if request.user.ledger_profile.mfa_enabled:
        raise ValueError("Two-step login is already on.")
    code = auth.issue_two_step_code(request.user, "enable")
    if not code:
        return Response({"detail": "Too many codes requested. Wait a few minutes and try again."}, status=429)
    emails.send_two_step_code(request.user, code, "enable")
    return Response({"detail": "We sent a 6-digit code to your email. Enter it to turn on two-step login."})


@ledger_view(["POST"], admin_only=True)
def mfa_enable_confirm(request):
    code = str(body(request).get("code") or "").strip()
    if not code:
        raise ValueError("Type the 6-digit code from your email.")
    with transaction.atomic():
        error = auth.check_two_step_code(request.user, "enable", code)
        if error:
            raise ValueError(error)
        profile = request.user.ledger_profile
        profile.mfa_enabled = True
        profile.save(update_fields=["mfa_enabled"])
        services.audit(
            request.user,
            "mfa_enable",
            "user",
            request.user.pk,
            "Turned on two-step login",
            before={"mfa_enabled": False},
            after={"mfa_enabled": True},
        )
    return Response(user_json(request.user))


@ledger_view(["POST"], admin_only=True)
def mfa_disable(request):
    password = str(body(request).get("password") or "")
    if not request.user.check_password(password):
        return Response({"detail": "Your password is wrong."}, status=400)
    with transaction.atomic():
        profile = request.user.ledger_profile
        if profile.mfa_enabled:
            profile.mfa_enabled = False
            profile.save(update_fields=["mfa_enabled"])
            services.audit(
                request.user,
                "mfa_disable",
                "user",
                request.user.pk,
                "Turned off two-step login",
                before={"mfa_enabled": True},
                after={"mfa_enabled": False},
            )
    return Response(user_json(request.user))


@public_view(["POST"])
def mfa_recover_request(request):
    data = body(request)
    email = auth.normalize_email(data.get("email"))
    password = str(data.get("password") or "")
    generic = {"detail": "If that is the owner account with two-step login on, we sent a 6-digit code to its email."}
    if not email or not password or not _rate_ok(f"ledger-mfa-recover:{email}", 10, 3600):
        return Response(generic)
    user = User.objects.filter(
        email__iexact=email, is_active=True, ledger_profile__role=Role.OWNER
    ).first()
    ok = user and user.ledger_profile.mfa_enabled and authenticate(
        request, username=user.get_username(), password=password
    )
    if ok:
        code = auth.issue_two_step_code(user, "recover")
        if code:
            emails.send_two_step_code(user, code, "recover")
    return Response(generic)


@public_view(["POST"])
def mfa_recover_confirm(request):
    data = body(request)
    email = auth.normalize_email(data.get("email"))
    code = str(data.get("code") or "").strip()
    generic = {"detail": "That code is wrong or expired. Ask for a new code."}
    user = User.objects.filter(
        email__iexact=email, is_active=True, ledger_profile__role=Role.OWNER
    ).first()
    if not user or not user.ledger_profile.mfa_enabled or not code:
        return Response(generic, status=400)
    with transaction.atomic():
        error = auth.check_two_step_code(user, "recover", code)
        if error:
            return Response({"detail": error}, status=400)
        profile = user.ledger_profile
        profile.mfa_enabled = False
        profile.save(update_fields=["mfa_enabled"])
        auth.end_all_sessions(user)
        services.audit(
            user,
            "mfa_recover",
            "user",
            user.pk,
            f"{user.email} recovered the owner account by email code",
            before={"mfa_enabled": True},
            after={"mfa_enabled": False},
        )
    return Response({"detail": "Two-step login is off. Log in with your password.", "mfa_enabled": False})


# ---------- customer accounts (G-21) ----------


@public_view(["POST"])
def customer_signup(request):
    data = body(request)
    if "role" in data:
        raise ValueError("You cannot choose an internal role on signup.")
    if not _rate_ok("ledger-signup:" + str(request.META.get("REMOTE_ADDR", "local")), 40, 3600):
        return Response({"detail": "Too many signup attempts. Wait an hour and try again."}, status=429)
    name = clean_text(data.get("name"), "Your name", min_len=2, max_len=160)
    email = auth.normalize_email(data.get("email"))
    try:
        validate_email(email)
    except ValidationError:
        raise ValueError("Email must look like name@example.com.") from None
    phone = normalize_ke_phone(data["phone"]) if str(data.get("phone") or "").strip() else ""
    _ensure_unique_customer_email(email)
    password = str(data.get("password") or "")
    first, _, last = name.partition(" ")
    user = User(username=email, email=email, first_name=first[:150], last_name=last[:150])
    try:
        validate_password(password, user)
    except ValidationError as e:
        raise ValueError("Password: " + " ".join(e.messages)) from None
    with transaction.atomic():
        user.set_password(password)
        user.save()
        permissions.assign_role(user, "customer")
        customer = Customer.objects.create(
            name=name,
            email=email,
            phone=phone,
            account_user=user,
            billing=Customer.Billing.PER_SALE,
            allow_partial=False,
            payment_terms_days=0,
            pay_first=True,
            credit_eligible=False,
        )
        code = auth.issue_customer_verification(customer)
        services.audit(
            user,
            "signup",
            "customer",
            customer.pk,
            f"Customer {email} signed up",
            after={"name": name, "email": email, "email_verified": False},
            role="customer",
        )
    emails.send_customer_verification(customer, code)
    return Response(
        {"detail": "Check your email for a 6-digit code to verify your address.", "email_verified": False},
        status=201,
    )


@public_view(["POST"])
def customer_verify(request):
    data = body(request)
    email = auth.normalize_email(data.get("email"))
    code = str(data.get("code") or "").strip()
    generic = {"detail": "That code is wrong or expired. Ask for a new code."}
    customer = (
        Customer.objects.filter(
            account_user__isnull=False, account_user__email__iexact=email, is_walk_in=False
        )
        .select_related("account_user")
        .first()
    )
    if not customer or not code:
        return Response(generic, status=400)
    with transaction.atomic():
        error = auth.check_customer_verification(customer, code)
        if error:
            return Response({"detail": error}, status=400)
        services.audit(
            customer.account_user,
            "verify_email",
            "customer",
            customer.pk,
            f"Verified customer email {customer.email}",
            before={"email_verified": False},
            after={"email_verified": True},
            role="customer",
        )
    return Response({"detail": "Email verified.", "email_verified": True})


@public_view(["POST"])
def customer_verify_resend(request):
    email = auth.normalize_email(body(request).get("email"))
    generic = {"detail": "If that account needs a new code, we sent one to its email."}
    if not email or not _rate_ok(f"ledger-verify:{email}", 10, 3600):
        return Response(generic)
    customer = (
        Customer.objects.filter(
            account_user__isnull=False,
            account_user__email__iexact=email,
            email_verified_at__isnull=True,
            is_walk_in=False,
        )
        .select_related("account_user")
        .first()
    )
    if customer:
        code = auth.issue_customer_verification(customer)
        emails.send_customer_verification(customer, code)
    return Response(generic)


@public_view(["POST"])
def customer_login(request):
    data = body(request)
    email = auth.normalize_email(data.get("email"))
    password = str(data.get("password") or "")
    if not email or not password:
        return Response({"detail": "Enter your email and password."}, status=400)
    locked = auth.check_lock(email)
    if locked:
        return Response({"detail": locked}, status=429)
    user = auth.find_customer_user(email)
    ok = user and authenticate(request, username=user.get_username(), password=password)
    if not ok:
        return Response({"detail": auth.record_failure(email)}, status=400)
    auth.clear_failures(email)
    auth.start_session(request._request, user)
    customer = auth.customer_for_user(user)
    services.audit(
        user,
        "login",
        "customer",
        customer.pk,
        f"{user.email} logged in",
        after={"email_verified": bool(customer.email_verified_at)},
        role="customer",
    )
    return Response(
        {
            "id": user.pk,
            "customer_id": customer.pk,
            "name": customer.name,
            "email": customer.email,
            "role": "customer",
            "email_verified": bool(customer.email_verified_at),
            "permissions": permissions.permissions_for(user),
        }
    )


@public_view(["POST"])
def customer_logout(request):
    logout(request._request)
    return Response({"ok": True})


# ---------- users (owner) ----------


@ledger_view(["GET", "POST"], owner_only=True)
def users(request):
    if request.method == "GET":
        qs = (
            User.objects.filter(ledger_profile__isnull=False)
            .select_related("ledger_profile")
            .order_by("-is_active", "email")
        )
        return Response([user_json(u) for u in qs])
    data = body(request)
    name = clean_text(data.get("name"), "Name", min_len=2, max_len=150)
    email = auth.normalize_email(data.get("email"))
    try:
        validate_email(email)
    except ValidationError:
        raise ValueError("Email must look like name@example.com.") from None
    if User.objects.filter(email__iexact=email).exists() or Customer.objects.filter(email__iexact=email).exists():
        raise ValueError("Someone already uses this email.")
    role = data.get("role") or Role.STAFF
    if role not in {Role.ADMIN, Role.STAFF, Role.DELIVERY}:
        raise ValueError("Choose admin, staff or delivery person.")
    password = str(data.get("password") or "")
    first, _, last = name.partition(" ")
    user = User(username=email, email=email, first_name=first[:150], last_name=last[:150])
    invite = False
    if password:
        try:
            validate_password(password, user)
        except ValidationError as e:
            raise ValueError("Starting password: " + " ".join(e.messages)) from None
    else:
        invite = True
        user.set_unusable_password()
    code = None
    with transaction.atomic():
        if password:
            user.set_password(password)
        user.save()
        profile = Profile.objects.create(user=user, role=role)
        permissions.assign_role(user, role)
        services.audit(
            request.user,
            "invite" if invite else "create",
            "user",
            user.pk,
            f"Added {profile.get_role_display().lower()} {email}",
            after={"email": email, "role": role},
        )
        if invite:
            code = auth.issue_reset_code(user)
    if code:
        emails.send_invitation(user, code, profile.get_role_display())
    return Response(user_json(user), status=201)


@ledger_view(["POST"], owner_only=True)
def remove_user(request, pk):
    user = get_object_or_404(User, pk=pk, ledger_profile__isnull=False)
    if user.ledger_profile.is_owner:
        raise ValueError("The owner account cannot be removed.")
    user.is_active = False
    with transaction.atomic():
        user.save(update_fields=["is_active"])
        auth.end_all_sessions(user)
        services.audit(
            request.user,
            "remove",
            "user",
            user.pk,
            f"Removed staff member {user.email}",
            before={"is_active": True},
            after={"is_active": False},
        )
    return Response(user_json(user))


@ledger_view(["POST"], owner_only=True)
def restore_user(request, pk):
    user = get_object_or_404(User, pk=pk, ledger_profile__isnull=False)
    user.is_active = True
    with transaction.atomic():
        user.save(update_fields=["is_active"])
        services.audit(
            request.user,
            "restore",
            "user",
            user.pk,
            f"Restored staff member {user.email}",
            before={"is_active": False},
            after={"is_active": True},
        )
    return Response(user_json(user))


@ledger_view(["POST"], owner_only=True)
def reset_user_mfa(request, pk):
    """G-14: the owner resets an admin's two-step login. The owner recovers their own by email code."""
    user = get_object_or_404(User, pk=pk, ledger_profile__isnull=False)
    profile = user.ledger_profile
    if profile.role != Role.ADMIN:
        raise ValueError(
            "Only an admin two-step setting can be reset here. The owner recovers their own by email code."
        )
    with transaction.atomic():
        profile.mfa_enabled = False
        profile.save(update_fields=["mfa_enabled"])
        services.audit(
            request.user,
            "mfa_reset",
            "user",
            user.pk,
            f"Reset two-step login for {user.email}",
            before={"mfa_enabled": True},
            after={"mfa_enabled": False},
        )
    return Response(user_json(user))


# ---------- settings ----------

SETTINGS_TEXT = {
    "kra_pin": ("KRA PIN", 20),
    "mpesa_paybill": ("M-Pesa paybill", 10),
    "mpesa_account": ("Paybill account", 40),
    "mpesa_till": ("M-Pesa till", 10),
    "bank_name": ("Bank name", 80),
    "bank_branch": ("Bank branch", 80),
    "bank_account_name": ("Account name", 120),
    "bank_account_number": ("Account number", 40),
}


def settings_json(s):
    return {
        **{k: getattr(s, k) for k in SETTINGS_TEXT},
        "vat_percent": s.vat_percent,
        "payment_terms_days": s.payment_terms_days,
        "quotation_valid_days": s.quotation_valid_days,
        "staff_can_void": s.staff_can_void,
        "staff_can_set_vat_exempt": s.staff_can_set_vat_exempt,
    }


@ledger_view(["GET", "PUT"], owner_only=True)
def settings_view(request):
    s = BusinessSettings.load()
    if request.method == "PUT":
        data = body(request)
        before = settings_json(s)
        for key, (label, n) in SETTINGS_TEXT.items():
            if key in data:
                setattr(s, key, clean_text(data[key], label, max_len=n))
        if s.mpesa_paybill and not s.mpesa_paybill.isdigit():
            raise ValueError("M-Pesa paybill must be digits only, for example 247247.")
        if s.mpesa_till and not s.mpesa_till.isdigit():
            raise ValueError("M-Pesa till must be digits only, for example 5123456.")
        if "vat_percent" in data:
            s.vat_percent = whole_qty(data["vat_percent"], "VAT %", minimum=0, maximum=50)
        if "payment_terms_days" in data:
            s.payment_terms_days = whole_qty(data["payment_terms_days"], "Payment terms (days)", minimum=0, maximum=365)
        if "quotation_valid_days" in data:
            s.quotation_valid_days = whole_qty(
                data["quotation_valid_days"], "Quotation valid (days)", minimum=1, maximum=365
            )
        for key in ("staff_can_void", "staff_can_set_vat_exempt"):
            if key in data:
                setattr(s, key, flag(data[key]))
        with transaction.atomic():
            s.save()
            services.audit(
                request.user,
                "update",
                "settings",
                1,
                "Changed business settings",
                before=before,
                after=settings_json(s),
            )
    return Response(settings_json(s))


# ---------- customers ----------


@ledger_view(["GET", "POST"], perm="sale.record")
def customers(request):
    if request.method == "POST":
        fields = parse_customer_fields(body(request), owner=is_owner(request.user))
        _ensure_unique_customer_email(fields.get("email"))
        c = Customer.objects.create(**fields)
        services.audit(request.user, "create", "customer", c.pk, f"Added customer {c.name}", after=fields)
        return Response(customer_json(c), status=201)
    qs = Customer.objects.filter(is_walk_in=False)
    q = request.query_params.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q.lstrip("0")) | Q(email__icontains=q))
    rows = list(qs.filter(active=request.query_params.get("active", "1") != "0")[:200])
    balances = services.balances_for([c.pk for c in rows])
    return Response([customer_json(c, balance=balances[c.pk]) for c in rows])


@ledger_view(["GET", "PATCH"], perm="sale.record")
def customer_detail(request, pk):
    c = get_object_or_404(Customer, pk=pk)
    if request.method == "PATCH":
        fields = parse_customer_fields(body(request), partial=True, owner=is_owner(request.user))
        before = {k: getattr(c, k) for k in fields}
        if "email" in fields:
            _ensure_unique_customer_email(fields["email"], exclude_customer=c)
        old_email = c.email
        for k, v in fields.items():
            setattr(c, k, v)
        email_changed = "email" in fields and c.email != old_email
        code = None
        with transaction.atomic():
            if email_changed:
                c.email_verified_at = None
                c.verification_code_hash = ""
                c.verification_expires_at = None
                c.verification_attempts = 0
                if c.account_user_id and c.email:
                    account = User.objects.get(pk=c.account_user_id)
                    account.email = account.username = c.email
                    account.save(update_fields=["email", "username"])
            c.save()
            if email_changed and c.email:
                code = auth.issue_customer_verification(c)
            services.audit(
                request.user,
                "update",
                "customer",
                c.pk,
                f"Changed customer {c.name}: {', '.join(fields)}",
                before=before,
                after={k: getattr(c, k) for k in fields},
            )
        if code:
            emails.send_customer_verification(c, code)
    tab = c.tabs.filter(closed_at__isnull=True).first()
    lines = services.unbilled_lines(c)
    docs = services.invoices_with_balance().filter(customer=c).select_related("customer")[:100]
    others = (
        services.documents_with_balance()
        .filter(customer=c)
        .exclude(doc_type=DocType.INVOICE)
        .select_related("customer")[:100]
    )
    pays = (
        Payment.objects.filter(customer=c)
        .select_related("customer")
        .prefetch_related("allocations__invoice", "receipts")[:100]
    )
    return Response(
        {
            **customer_json(c),
            "tab_open": bool(tab),
            "tab_lines": [
                {
                    "id": sl.pk,
                    "description": sl.description,
                    "qty": sl.qty,
                    "unit_price": sl.unit_price,
                    "vat_exempt": sl.vat_exempt,
                    "created_at": sl.created_at,
                }
                for sl in lines
            ],
            "invoices": [document_json(d) for d in docs],
            "documents": [document_json(d) for d in others],
            "payments": [payment_json(p) for p in pays],
        }
    )


@ledger_view(["POST"], perm="credit_limit.change")
def customer_approve_credit(request, pk):
    c = get_object_or_404(Customer, pk=pk)
    data = body(request)
    services.approve_credit(
        request.user,
        c,
        credit_limit=data.get("credit_limit"),
        payment_terms_days=data.get("payment_terms_days"),
        reason=str(data.get("reason") or ""),
    )
    c.refresh_from_db()
    return Response(customer_json(c))


@ledger_view(["POST"], perm="credit_limit.change")
def customer_block_credit(request, pk):
    c = get_object_or_404(Customer, pk=pk)
    data = body(request)
    services.block_customer(request.user, c, str(data.get("reason") or ""))
    c.refresh_from_db()
    return Response(customer_json(c))


@ledger_view(["POST"], perm="credit_limit.change")
def customer_unblock_credit(request, pk):
    c = get_object_or_404(Customer, pk=pk)
    data = body(request)
    services.unblock_customer(request.user, c, str(data.get("reason") or ""))
    c.refresh_from_db()
    return Response(customer_json(c))


@ledger_view(["POST"], perm="sale.record")
def tab_bill(request, pk):
    c = get_object_or_404(Customer, pk=pk)
    invoice = services.bill_tab(request.user, c, close=False)
    return Response(document_json(invoice, detail=True), status=201)


@ledger_view(["POST"], perm="sale.record")
def tab_close(request, pk):
    c = get_object_or_404(Customer, pk=pk)
    invoice = services.bill_tab(request.user, c, close=True)
    return Response({"invoice": document_json(invoice, detail=True) if invoice else None})


@ledger_view(["POST"], perm="sale.record")
def tab_line_remove(request, pk):
    line = get_object_or_404(SaleLine, pk=pk)
    services._can_void(request.user)
    reason = clean_text(body(request).get("reason"), "Reason", min_len=3, max_len=200)
    services.remove_tab_line(request.user, line, reason)
    return Response({"ok": True})


@ledger_view(["POST"], perm="sale.record")
def statement(request, pk):
    c = get_object_or_404(Customer, pk=pk)
    data = body(request)
    end = parse_date(data.get("to"), "To date") or services.today()
    start = parse_date(data.get("from"), "From date") or end.replace(day=1)
    if start > end:
        raise ValueError("The From date must be on or before the To date.")
    content = pdf.statement_pdf(c, start, end, unbilled=services.unbilled_total(c))
    services.audit(request.user, "statement", "customer", c.pk, f"Statement for {c.name} {start} to {end}")
    if flag(data.get("email")):
        if not c.email:
            raise ValueError(f"{c.name} has no email address. Add one first.")
        if not emails.send_statement(c, content, f"{pdf.day(start)} to {pdf.day(end)}"):
            raise ValueError("The email could not be sent. Check the email settings, then try again.")
        return Response({"detail": f"Statement emailed to {c.email}."})
    return pdf_response(content, f"statement-{c.pk}-{start}-{end}.pdf")


@ledger_view(["POST"], owner_only=True)
def refund(request, pk):
    c = get_object_or_404(Customer, pk=pk)
    data = body(request)
    amount = whole_kes(data.get("amount"), "Refund amount", minimum=1)
    note = clean_text(data.get("note"), "How it was refunded", min_len=3, max_len=200)
    services.refund_credit(request.user, c, amount, note)
    return Response(customer_json(c))


# ---------- products and stock ----------


def _owner_only_product_fields(data, request):
    if "cost_price" in data and not is_owner(request.user):
        raise ValueError("Only the owner can see or set cost prices.")
    if "vat_exempt" in data and not (
        is_owner(request.user)
        or is_admin_or_owner(request.user)
        or BusinessSettings.load().staff_can_set_vat_exempt
    ):
        raise ValueError("Only the owner can set VAT exempt. The owner can allow staff in Settings.")


def parse_product_fields(data, *, partial=False) -> dict:
    out = {}
    if not partial or "name" in data:
        out["name"] = clean_text(data.get("name"), "Product name", min_len=2, max_len=160)
    if not partial or "price" in data:
        out["price"] = whole_kes(data.get("price"), "Selling price (excluding VAT)", minimum=1)
    if "unit" in data:
        out["unit"] = clean_text(data.get("unit"), "Unit", min_len=1, max_len=30) or "piece"
    if "cost_price" in data:
        out["cost_price"] = None if data["cost_price"] in (None, "") else whole_kes(data["cost_price"], "Cost price")
    if "pack_size" in data:
        out["pack_size"] = whole_qty(data["pack_size"], "Pack size", minimum=1)
    if "pack_label" in data:
        out["pack_label"] = clean_text(data["pack_label"], "Pack name", max_len=30) if data["pack_label"] else ""
    if out.get("pack_size", 1) > 1 and not out.get("pack_label"):
        raise ValueError("Name the pack, for example 'box' or 'carton'.")
    if "vat_exempt" in data:
        out["vat_exempt"] = flag(data["vat_exempt"])
    if "reorder_level" in data:
        out["reorder_level"] = whole_qty(data["reorder_level"], "Reorder level", minimum=0)
    if "active" in data:
        out["active"] = flag(data["active"])
    return out


def _name_taken(name, exclude=None) -> bool:
    qs = Product.objects.filter(name__iexact=name)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return qs.exists()


@ledger_view(["GET", "POST"], perm="sale.record")
def products(request):
    can_cost = permissions.has_permission(request.user, "cost.view")
    if request.method == "POST":
        if not permissions.has_permission(request.user, "price.change"):
            raise ValueError("Only the owner can add products and set the selling price.")
        data = body(request)
        _owner_only_product_fields(data, request)
        fields = parse_product_fields(data)
        if _name_taken(fields["name"]):
            raise ValueError("A product with this name already exists.")
        opening = whole_qty(data.get("opening_qty", 0), "Starting stock", minimum=0)
        p = services.add_product(request.user, opening_qty=opening, **fields)
        return Response(product_json(p, opening, can_cost), status=201)
    try:
        seed_products()
    except Exception:  # noqa: BLE001  seeding must never break the product list
        pass
    qs = Product.objects.all()
    q = request.query_params.get("q", "").strip()
    if q:
        qs = qs.filter(name__icontains=q)
    qs = qs.filter(active=request.query_params.get("active", "1") != "0")
    rows = list(qs[:500])
    levels = services.stock_levels([p.pk for p in rows])
    return Response([product_json(p, levels[p.pk], can_cost) for p in rows])


@ledger_view(["GET", "PATCH"], perm="sale.record")
def product_detail(request, pk):
    p = get_object_or_404(Product, pk=pk)
    can_cost = permissions.has_permission(request.user, "cost.view")
    if request.method == "PATCH":
        data = body(request)
        if "price" in data and not permissions.has_permission(request.user, "price.change"):
            raise ValueError("Only the owner can change the selling price.")
        if not is_admin_or_owner(request.user) and set(data) - {"vat_exempt"}:
            raise ValueError("Only the owner or admin can edit product details.")
        _owner_only_product_fields(data, request)
        if "opening_qty" in data or "on_hand" in data:
            raise ValueError("Stock is never edited directly. Use Receive or Take out.")
        fields = parse_product_fields(data, partial=True)
        if "name" in fields and _name_taken(fields["name"], exclude=p.pk):
            raise ValueError("A product with this name already exists.")
        before = {k: getattr(p, k) for k in fields}
        price_changed = "price" in fields and fields["price"] != p.price
        old_price = p.price if price_changed else None
        for k, v in fields.items():
            setattr(p, k, v)
        with transaction.atomic():
            if price_changed:
                from .blueprint_models import ProductPriceHistory
                ProductPriceHistory.objects.create(
                    product=p, old_price=old_price, new_price=fields["price"], changed_by=request.user
                )
            p.save()
            services.audit(
                request.user,
                "update",
                "product",
                p.pk,
                f"Changed product {p.name}: {', '.join(fields)}",
                before=before,
                after={k: getattr(p, k) for k in fields},
            )
    moves = p.movements.select_related("created_by")[:100]
    return Response(
        {
            **product_json(p, p.on_hand(), can_cost),
            "movements": [
                {
                    "id": m.pk,
                    "kind": m.kind,
                    "kind_label": m.get_kind_display(),
                    "qty": m.qty,
                    "note": m.note,
                    "at": m.created_at,
                    "by": m.created_by.get_full_name() or m.created_by.email if m.created_by else "",
                    **({"unit_cost": m.unit_cost} if can_cost else {}),
                }
                for m in moves
            ],
        }
    )


def _clean_photo(data_url) -> bytes:
    """Turn a photo data URL into a small JPEG (max 1000px) so the list stays fast on phones."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not isinstance(data_url, str) or not data_url.startswith("data:image/"):
        raise ValueError("Choose a photo first.")
    try:
        raw = base64.b64decode(data_url.split(",", 1)[1])
    except Exception:  # noqa: BLE001 bad base64 from the client
        raise ValueError("That photo could not be read. Try another one.")
    if len(raw) > 10 * 1024 * 1024:
        raise ValueError("That photo is too big. Use one under 10 MB.")
    try:
        img = Image.open(BytesIO(raw))
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise ValueError("That file is not a photo. Use a JPG, PNG or WebP image.")
    img.thumbnail((1000, 1000))
    out = BytesIO()
    img.save(out, format="JPEG", quality=82, optimize=True)
    return out.getvalue()


@ledger_view(["GET", "POST", "DELETE"], perm="sale.record")
def product_photo(request, pk):
    p = get_object_or_404(Product, pk=pk)
    if request.method == "GET":
        if not p.photo:
            return Response({"detail": "No photo yet."}, status=404)
        try:
            with default_storage.open(p.photo, "rb") as f:
                data = f.read()
        except (FileNotFoundError, OSError):
            return Response({"detail": "This photo is no longer stored. Add it again."}, status=404)
        resp = HttpResponse(data, content_type="image/jpeg")
        resp["Cache-Control"] = "private, max-age=604800"
        return resp
    if not is_admin_or_owner(request.user):
        raise ValueError("Only the owner or admin can change product photos.")
    old = p.photo
    if request.method == "DELETE":
        p.photo = ""
        summary = f"Removed photo for {p.name}"
    else:
        raw = _clean_photo(body(request).get("photo"))
        name = f"products/{p.pk}-{uuid.uuid4().hex[:10]}.jpg"
        p.photo = default_storage.save(name, ContentFile(raw))
        summary = f"Changed photo for {p.name}"
    with transaction.atomic():
        p.save(update_fields=["photo"])
        services.audit(request.user, "update", "product", p.pk, summary)
    if old and old != p.photo:
        try:
            default_storage.delete(old)
        except OSError:
            pass
    return Response(product_json(p, p.on_hand(), permissions.has_permission(request.user, "cost.view")))


@ledger_view(["POST"], perm="stock.receive")
def product_receive(request, pk):
    """Stock arrives either loose (qty in units) or, if the product has a pack size, by the pack
    (e.g. "2 boxes") — the pack count and its cost are converted to units automatically, so nobody
    has to do that arithmetic by hand every time."""
    p = get_object_or_404(Product, pk=pk)
    data = body(request)
    by_pack = flag(data.get("by_pack")) and p.pack_size > 1
    label = p.pack_label or "pack"
    if by_pack:
        plural = label + "es" if label.endswith(("x", "s", "sh", "ch")) else label + "s"
        packs = whole_qty(data.get("qty"), f"Number of {plural}")
        qty = packs * p.pack_size
        note_prefix = f"{packs} {label if packs == 1 else plural} ({p.pack_size} {p.unit} each)"
    else:
        qty = whole_qty(data.get("qty"), "Quantity received")
        note_prefix = ""
    unit_cost = None
    if data.get("unit_cost") not in (None, ""):
        if not is_owner(request.user):
            raise ValueError("Only the owner can enter cost prices.")
        entered = whole_kes(data["unit_cost"], f"Cost per {label}" if by_pack else "Cost per item")
        # Whole-shilling round-half-up, same rule as VAT, so the unit cost is never silently lost.
        unit_cost = (entered * 2 + p.pack_size) // (p.pack_size * 2) if by_pack else entered
    note = clean_text(data.get("note"), "Note", max_len=200)
    note = f"{note_prefix}: {note}" if note_prefix and note else note_prefix or note
    services.receive_stock(request.user, p, qty, unit_cost, note)
    return Response(product_json(p, p.on_hand(), permissions.has_permission(request.user, "cost.view")))


@ledger_view(["POST"], perm="stock.event.create")
def product_take_out(request, pk):
    p = get_object_or_404(Product, pk=pk)
    data = body(request)
    qty = whole_qty(data.get("qty"), "Quantity to take out")
    reason = clean_text(data.get("reason"), "Reason", min_len=3, max_len=200)
    event, approval = services.create_stock_event(
        request.user, p, StockEvent.Kind.BUSINESS_USE, qty, reason
    )
    return Response(
        {
            **product_json(p, p.on_hand(), permissions.has_permission(request.user, "cost.view")),
            "pending_approval": event.status == StockEvent.Status.PENDING,
            "stock_event_id": event.pk,
            "approval_id": approval.pk if approval else None,
        }
    )


@ledger_view(["GET"], perm="stock.view")
def buy_list(request):
    since = services.today() - timedelta(days=90)
    sold = dict(
        StockMovement.objects.filter(kind=StockMovement.Kind.SALE, created_at__date__gte=since)
        .values_list("product_id")
        .annotate(t=Sum("qty"))
        .values_list("product_id", "t")
    )
    voided = dict(
        StockMovement.objects.filter(kind=StockMovement.Kind.VOID, created_at__date__gte=since)
        .values_list("product_id")
        .annotate(t=Sum("qty"))
        .values_list("product_id", "t")
    )
    prods = list(Product.objects.filter(active=True))
    levels = services.stock_levels([p.pk for p in prods])
    rows = []
    from .money import buy_suggestion

    for p in prods:
        sold_qty = max(-(sold.get(p.pk) or 0) - (voided.get(p.pk) or 0), 0)
        item = buy_suggestion(p.reorder_level, levels[p.pk], sold_qty)
        if item:
            rows.append(
                {
                    "id": p.pk,
                    "name": p.name,
                    "unit": p.unit,
                    "on_hand": levels[p.pk],
                    "reorder_level": p.reorder_level,
                    "sold_last_3_months": sold_qty,
                    "target": item.target,
                    "order_qty": item.order_qty,
                    "basis": "Reorder level + average monthly sales (last 3 months)"
                    if item.used_history
                    else "No sales in the last 3 months: target is the reorder level only",
                }
            )
    rows.sort(key=lambda r: (r["on_hand"] > 0, r["name"].lower()))
    return Response(rows)


# ---------- sales, quotations, documents ----------


@ledger_view(["POST"], perm="sale.record")
def sales(request):
    data = body(request)
    items = parse_items(data.get("items"), can_exempt=can_set_exempt(request.user), with_vat=flag(data.get("with_vat")))
    paid_now = parse_payment(data.get("paid_now"), required=False)
    due_on = parse_date(data.get("due_on"), "Due date")
    if due_on and due_on < services.today():
        raise ValueError("The due date cannot be in the past.")
    discount = None
    if data.get("discount") not in (None, ""):
        discount = whole_kes(data.get("discount"), "Discount", minimum=0)

    def make():
        customer = customer_from(data, request)
        result = services.record_sale(request.user, customer, items, payment=paid_now, due_on=due_on, discount=discount)
        receipt = None
        if result.payment and flag(data.get("receipt")):
            receipt = services.make_receipt(request.user, result.payment)
        return {
            "customer": customer_json(customer),
            "invoice": document_json(result.invoice, detail=True) if result.invoice else None,
            "receipt": document_json(receipt, detail=True) if receipt else None,
            "on_tab": bool(result.tab),
            "overpaid": result.overpaid,
            "alert": result.alert.message if result.alert else None,
        }

    return once(request, make)


@ledger_view(["POST"], perm="sale.record")
def quotations(request):
    data = body(request)
    items = parse_items(data.get("items"), can_exempt=can_set_exempt(request.user), with_vat=flag(data.get("with_vat")))
    valid_until = parse_date(data.get("valid_until"), "Valid until")
    lead = None
    if data.get("lead_id"):
        lead = get_object_or_404(QuoteRequest, pk=data["lead_id"])
    with transaction.atomic():
        customer = customer_from(data, request)
        if customer.is_walk_in:
            raise ValueError("A quotation needs the customer's name. Pick or add the customer.")
        qtn = services.create_quotation(request.user, customer, items, valid_until=valid_until, lead=lead)
    return Response(document_json(qtn, detail=True), status=201)


@ledger_view(["GET"], perm="sale.record")
def documents(request):
    qp = request.query_params
    qs = services.documents_with_balance()
    if qp.get("type") in DocType.values:
        qs = qs.filter(doc_type=qp["type"])
    if qp.get("customer"):
        qs = qs.filter(customer_id=qp["customer"])
    if qp.get("q"):
        qs = qs.filter(Q(number__icontains=qp["q"]) | Q(customer__name__icontains=qp["q"]))
    start = parse_date(qp.get("from"), "From date")
    end = parse_date(qp.get("to"), "To date")
    if start:
        qs = qs.filter(issued_on__gte=start)
    if end:
        qs = qs.filter(issued_on__lte=end)
    status = qp.get("status")
    if status == "void":
        qs = qs.filter(void=True)
    elif status:
        qs = qs.filter(void=False)
        if status in {"paid", "unpaid", "overdue"}:
            qs = qs.filter(doc_type=DocType.INVOICE)
        if status == "paid":
            qs = qs.filter(bal__lte=0)
        elif status == "unpaid":
            qs = qs.filter(bal__gt=0)
        elif status == "overdue":
            qs = qs.filter(bal__gt=0, due_on__lt=services.today())
    qs = qs.select_related("customer").order_by("-issued_on", "-id")[:300]
    return Response([document_json(d) for d in qs])


def _doc(pk):
    return get_object_or_404(Document.objects.select_related("customer", "related", "payment"), pk=pk)


@ledger_view(["GET"], perm="sale.record")
def document_detail(request, pk):
    return Response(document_json(_doc(pk), detail=True))


@ledger_view(["GET"], perm="sale.record")
def document_pdf(request, pk):
    d = _doc(pk)
    try:
        content = pdf.document_pdf(d)
    except OSError:  # WeasyPrint's system libraries missing on the server
        logger.exception("PDF rendering failed")
        return Response({"detail": "The PDF maker is not working on the server. Tell the developer."}, status=503)
    return pdf_response(content, f"{d.number}.pdf", inline=request.query_params.get("download") != "1")


@ledger_view(["POST"], perm="document.void")
def document_void(request, pk):
    reason = clean_text(body(request).get("reason"), "Reason", min_len=3, max_len=200)
    services.void_document(request.user, _doc(pk), reason)
    return Response(document_json(_doc(pk), detail=True))


@ledger_view(["POST"], perm="sale.record")
def document_email(request, pk):
    d = _doc(pk)
    to = str(body(request).get("to") or d.customer.email).strip()
    try:
        validate_email(to)
    except ValidationError:
        raise ValueError(f"{d.customer.name} has no valid email. Type one, like name@example.com.") from None
    if not emails.send_document(d, to):
        raise ValueError("The email could not be sent. Check the email settings, then try again.")
    services.audit(request.user, "email", "document", d.pk, f"Emailed {d.number} to {to}")
    return Response({"detail": f"{d.number} emailed to {to}."})


@ledger_view(["POST"], perm="document.void")
def document_credit_note(request, pk):
    d = _doc(pk)
    if d.doc_type != DocType.INVOICE:
        raise ValueError("Credit notes are issued against invoices.")
    data = body(request)
    items = parse_items(data.get("items"), allow_restock=True)
    # Stock lines copy the VAT status they had on the invoice, even if the product changed since.
    invoice_exempt = {ln.product_id: ln.vat_exempt for ln in d.lines.filter(product__isnull=False)}
    exempt_custom = {ln.description for ln in d.lines.filter(product__isnull=True, vat_exempt=True)}
    for it in items:
        if it.product and it.product.pk in invoice_exempt:
            it.vat_exempt = invoice_exempt[it.product.pk]
        elif (
            not it.product
            and it.vat_exempt
            and it.description not in exempt_custom
            and not can_set_exempt(request.user)
        ):
            raise ValueError(f"{it.description}: only the owner can credit a line as VAT exempt.")
    if not d.lines.filter(vat_exempt=False).exists():  # nothing was taxed, so nothing can be credited with VAT
        for it in items:
            it.vat_exempt = True
    reason = clean_text(data.get("reason"), "Reason", min_len=3, max_len=200)
    overpay = data.get("overpay") or "refund"
    cn = services.credit_note(request.user, d, items, reason, overpay=overpay)
    return Response(document_json(cn, detail=True), status=201)


@ledger_view(["POST"], perm="sale.record")
def document_convert(request, pk):
    d = _doc(pk)
    result = services.convert_quotation(request.user, d)
    return Response(document_json(result.invoice, detail=True), status=201)


@ledger_view(["PATCH"], perm="sale.record")
def document_update(request, pk):
    """Only fields that do not change money: eTIMS number, and part-payment permission (owner)."""
    d = _doc(pk)
    data = body(request)
    before = {"etims_number": d.etims_number, "allow_partial": d.allow_partial}
    changed = []
    if "etims_number" in data:
        d.etims_number = clean_text(data["etims_number"], "eTIMS number", max_len=40)
        changed.append("eTIMS number")
    if "allow_partial" in data:
        if not is_owner(request.user):
            raise ValueError("Only the owner can allow part payments.")
        d.allow_partial = None if data["allow_partial"] is None else flag(data["allow_partial"])
        changed.append("part payments")
    if set(data) - {"etims_number", "allow_partial"}:
        raise ValueError("Issued documents cannot be edited. Void it or issue a credit note.")
    with transaction.atomic():
        d.save(update_fields=["etims_number", "allow_partial"])
        services.audit(
            request.user,
            "update",
            "document",
            d.pk,
            f"Changed {d.number}: {', '.join(changed)}",
            before=before,
            after={"etims_number": d.etims_number, "allow_partial": d.allow_partial},
        )
    return Response(document_json(d, detail=True))


# ---------- payments ----------


@ledger_view(["GET", "POST"], perm="payment.record")
def payments(request):
    if request.method == "POST":
        data = body(request)
        customer = get_object_or_404(Customer, pk=data.get("customer_id"))
        p = parse_payment(data)
        received_on = parse_date(data.get("received_on"), "Date received") or services.today()
        if received_on > services.today():
            raise ValueError("The date received cannot be in the future.")
        if received_on < services.today() - timedelta(days=60):
            raise ValueError("The date received can be at most 60 days ago.")
        invoice_ids = data.get("invoice_ids") or None
        if invoice_ids is not None and (
            not isinstance(invoice_ids, list) or not all(isinstance(i, int) for i in invoice_ids)
        ):
            raise ValueError("Pick the invoices from the list.")

        def make():
            payment, extra = services.record_payment(
                request.user,
                customer,
                amount=p["amount"],
                method=p["method"],
                reference=p["reference"],
                received_on=received_on,
                invoice_ids=invoice_ids,
                overpay=p["overpay"],
            )
            receipt = services.make_receipt(request.user, payment) if flag(data.get("receipt")) else None
            payment.refresh_from_db()
            return {**payment_json(payment), "overpaid": extra, "receipt": document_json(receipt) if receipt else None}

        return once(request, make)
    qs = Payment.objects.select_related("customer").prefetch_related("allocations__invoice", "receipts")
    qp = request.query_params
    if qp.get("customer"):
        qs = qs.filter(customer_id=qp["customer"])
    start = parse_date(qp.get("from"), "From date")
    end = parse_date(qp.get("to"), "To date")
    if start:
        qs = qs.filter(received_on__gte=start)
    if end:
        qs = qs.filter(received_on__lte=end)
    return Response([payment_json(p) for p in qs[:300]])


@ledger_view(["POST"], perm="payment.record")
def payment_receipt(request, pk):
    p = get_object_or_404(Payment, pk=pk)
    receipt = services.make_receipt(request.user, p)
    return Response(document_json(receipt, detail=True), status=201)


@ledger_view(["POST"], perm="document.void")
def payment_void(request, pk):
    services._can_void(request.user)
    p = get_object_or_404(Payment, pk=pk)
    reason = clean_text(body(request).get("reason"), "Reason", min_len=3, max_len=200)
    services.void_payment(request.user, p, reason)
    p.refresh_from_db()
    return Response(payment_json(p))


# ---------- reports ----------


@ledger_view(["GET"], perm="report.view")
def home(request):
    t = services.today()
    received = Payment.objects.filter(void=False, received_on=t).exclude(method=Payment.Method.CREDIT_NOTE)
    from .models import Refund

    refunds_today = Refund.objects.filter(on=t, payment__void=False).aggregate(s=Coalesce(Sum("amount"), 0))["s"]
    open_inv = services.invoices_with_balance().filter(void=False, bal__gt=0)
    prods = list(Product.objects.filter(active=True))
    levels = services.stock_levels([p.pk for p in prods])
    recent = services.documents_with_balance().select_related("customer").order_by("-created_at")[:8]
    trend_start = t - timedelta(days=13)
    paid_by_day = {
        str(row["received_on"]): row["s"]
        for row in Payment.objects.filter(void=False, received_on__range=(trend_start, t))
        .exclude(method=Payment.Method.CREDIT_NOTE)
        .values("received_on")
        .annotate(s=Sum("amount"))
    }
    refunded_by_day = {
        str(row["on"]): row["s"]
        for row in Refund.objects.filter(on__range=(trend_start, t), payment__void=False)
        .values("on")
        .annotate(s=Sum("amount"))
    }
    invoiced_by_day = {
        str(row["issued_on"]): row["s"]
        for row in Document.objects.filter(doc_type=DocType.INVOICE, void=False, issued_on__range=(trend_start, t))
        .values("issued_on")
        .annotate(s=Sum("total"))
    }
    trend = [
        {
            "day": str(day),
            "collected": paid_by_day.get(str(day), 0) - refunded_by_day.get(str(day), 0),
            "invoiced": invoiced_by_day.get(str(day), 0),
        }
        for day in (trend_start + timedelta(days=i) for i in range(14))
    ]
    return Response(
        {
            "trend": trend,
            "cash_collected": received.aggregate(s=Coalesce(Sum("amount"), 0))["s"] - refunds_today,
            "refunds_today": refunds_today,
            "collected_by_method": {
                row["method"]: row["s"] for row in received.values("method").annotate(s=Sum("amount"))
            },
            "invoiced": Document.objects.filter(doc_type=DocType.INVOICE, void=False, issued_on=t).aggregate(
                s=Coalesce(Sum("total"), 0)
            )["s"],
            "owed": open_inv.aggregate(s=Coalesce(Sum("bal"), 0))["s"],
            "overdue_count": open_inv.filter(due_on__lt=t).count(),
            "reorder_count": sum(1 for p in prods if levels[p.pk] <= p.reorder_level),
            "alerts": [
                {"id": a.pk, "message": a.message, "at": a.created_at}
                for a in Alert.objects.filter(resolved=False)[:10]
            ],
            "new_leads": QuoteRequest.objects.filter(status="new").count(),
            "recent": [document_json(d) for d in recent],
        }
    )


@ledger_view(["GET"], perm="report.view")
def report_money(request):
    start, end = period(request)
    pays = Payment.objects.filter(received_on__range=(start, end)).exclude(method=Payment.Method.CREDIT_NOTE)
    voids = Payment.objects.filter(void=True, voided_at__date__range=(start, end)).exclude(
        method=Payment.Method.CREDIT_NOTE
    )
    from .models import Refund

    refunds = Refund.objects.filter(payment__void=False, on__range=(start, end))
    by_day = {}
    for row in pays.values("received_on").annotate(s=Sum("amount")).order_by("received_on"):
        by_day[str(row["received_on"])] = {"in": row["s"], "out": 0}
    for row in refunds.values("on").annotate(s=Sum("amount")):
        by_day.setdefault(str(row["on"]), {"in": 0, "out": 0})["out"] += row["s"]
    for row in voids.values("voided_at__date").annotate(s=Sum("amount")):
        by_day.setdefault(str(row["voided_at__date"]), {"in": 0, "out": 0})["out"] += row["s"]
    money_in = pays.aggregate(s=Coalesce(Sum("amount"), 0))["s"]
    refunds_out = refunds.aggregate(s=Coalesce(Sum("amount"), 0))["s"]
    voided_payments = voids.aggregate(s=Coalesce(Sum("amount"), 0))["s"]
    data = {
        "from": start,
        "to": end,
        "money_in": money_in,
        "by_method": {r["method"]: r["s"] for r in pays.values("method").annotate(s=Sum("amount"))},
        "refunds_out": refunds_out,
        "voided_payments": voided_payments,
        "money_net": money_in - refunds_out - voided_payments,
        "by_day": [{"day": k, **v} for k, v in sorted(by_day.items())],
    }
    if is_owner(request.user):
        received = StockMovement.objects.filter(
            kind=StockMovement.Kind.RECEIVE, created_at__date__range=(start, end), unit_cost__isnull=False
        )
        data["stock_bought"] = sum(m.qty * m.unit_cost for m in received)
    return Response(data)


@ledger_view(["GET"], perm="report.view")
def report_aging(request):
    t = services.today()
    buckets = {"0-30": 0, "31-60": 0, "61-90": 0, "90+": 0}
    per_customer = {}
    for inv in services.invoices_with_balance().filter(void=False, bal__gt=0).select_related("customer"):
        age = (t - inv.issued_on).days
        key = "0-30" if age <= 30 else "31-60" if age <= 60 else "61-90" if age <= 90 else "90+"
        buckets[key] += inv.bal
        row = per_customer.setdefault(
            inv.customer_id,
            {"customer": inv.customer.name, "id": inv.customer_id, **{k: 0 for k in buckets}, "total": 0},
        )
        row[key] += inv.bal
        row["total"] += inv.bal
    return Response(
        {
            "buckets": buckets,
            "total": sum(buckets.values()),
            "customers": sorted(per_customer.values(), key=lambda r: -r["total"]),
        }
    )


def _billed_lines(start, end):
    return SaleLine.objects.filter(invoice__void=False, invoice__issued_on__range=(start, end), voided=False)


@ledger_view(["GET"], perm="report.view")
def report_sales(request):
    start, end = period(request)
    invoices = list(
        Document.objects.filter(doc_type=DocType.INVOICE, issued_on__range=(start, end)).select_related("customer")
    )
    credits = list(
        Document.objects.filter(doc_type=DocType.CREDIT_NOTE, issued_on__range=(start, end)).select_related("customer")
    )
    voids = list(
        Document.objects.filter(
            doc_type__in=[DocType.INVOICE, DocType.CREDIT_NOTE],
            void=True,
            voided_at__date__range=(start, end),
        ).select_related("customer")
    )
    events = [(doc, 1) for doc in invoices] + [(doc, -1) for doc in credits]
    events.extend((doc, -1 if doc.doc_type == DocType.INVOICE else 1) for doc in voids)
    customer_rows = {}
    by_product = {}
    gross_invoiced = credit_total = voided_invoice_total = voided_credit_total = 0
    for doc, sign in events:
        row = customer_rows.setdefault(
            doc.customer_id,
            {
                "id": doc.customer_id,
                "name": doc.customer.name,
                "total": 0,
                "invoice_count": 0,
                "credit_note_count": 0,
            },
        )
        row["total"] += sign * doc.total
        if sign == 1 and doc.doc_type == DocType.INVOICE:
            gross_invoiced += doc.total
            if not doc.void:
                row["invoice_count"] += 1
        elif sign == -1 and doc.doc_type == DocType.CREDIT_NOTE:
            credit_total += doc.total
            if not doc.void:
                row["credit_note_count"] += 1
        elif sign == -1 and doc.doc_type == DocType.INVOICE:
            voided_invoice_total += doc.total
        elif sign == 1 and doc.doc_type == DocType.CREDIT_NOTE:
            voided_credit_total += doc.total
        for line in doc.lines.select_related("product"):
            key = line.product.name if line.product_id else "Custom jobs and services"
            product_row = by_product.setdefault(key, {"name": key, "qty": 0, "sales": 0})
            product_row["sales"] += sign * line.amount
            product_row["qty"] += sign * line.qty
    return Response(
        {
            "from": start,
            "to": end,
            "gross_invoiced": gross_invoiced,
            "credits_issued": credit_total,
            "voided_invoices": voided_invoice_total,
            "voided_credit_notes": voided_credit_total,
            "total": gross_invoiced - credit_total - voided_invoice_total + voided_credit_total,
            "by_customer": sorted(customer_rows.values(), key=lambda row: -row["total"])[:100],
            "by_product": sorted(by_product.values(), key=lambda r: -r["sales"]),
            "note": (
                "Invoice and credit-note activity is grouped by issue date; voids are reversed on the date they "
                "were voided. All amounts include VAT."
            ),
        }
    )


@ledger_view(["GET"], perm="report.profit")
def report_profit(request):
    start, end = period(request)
    rows, revenue, cost, unknown = {}, 0, 0, 0
    for sl in _billed_lines(start, end).select_related("product"):
        sale = sl.qty * sl.unit_price
        key = sl.product.name if sl.product_id else "Custom jobs and services"
        row = rows.setdefault(key, {"name": key, "sales": 0, "cost": 0, "profit": 0, "cost_unknown": 0})
        row["sales"] += sale
        revenue += sale
        if sl.unit_cost is None:
            row["cost_unknown"] += sale
            unknown += sale
        else:
            c = sl.qty * sl.unit_cost
            row["cost"] += c
            row["profit"] += sale - c
            cost += c
    return Response(
        {
            "from": start,
            "to": end,
            "sales_ex_vat": revenue,
            "cost": cost,
            "profit": revenue - unknown - cost,
            "sales_without_cost": unknown,
            "note": "Profit counts only items with a cost price. Sales without a cost price are listed separately.",
            "items": sorted(rows.values(), key=lambda r: -r["profit"]),
        }
    )


@ledger_view(["GET"], perm="report.view")
def report_vat(request):
    year = int(request.query_params.get("year") or services.today().year)
    months = {m: {"month": m, "taxable": 0, "exempt": 0, "vat": 0} for m in range(1, 13)}
    docs = Document.objects.filter(doc_type__in=[DocType.INVOICE, DocType.CREDIT_NOTE], void=False, year=year)
    for d in docs.prefetch_related("lines"):
        sign = 1 if d.doc_type == DocType.INVOICE else -1
        row = months[d.issued_on.month]
        for ln in d.lines.all():
            row["exempt" if ln.vat_exempt else "taxable"] += sign * ln.amount
            row["vat"] += sign * ln.vat
    return Response(
        {
            "year": year,
            "months": list(months.values()),
            "note": "Credit notes are subtracted in the month they were issued.",
        }
    )


# ---------- alerts, leads, uploads, QR, audit ----------


@ledger_view(["GET"], perm="report.view")
def alerts(request):
    return Response(
        [
            {"id": a.pk, "message": a.message, "resolved": a.resolved, "at": a.created_at, "customer_id": a.customer_id}
            for a in Alert.objects.all()[:100]
        ]
    )


@ledger_view(["POST"], perm="report.view")
def alert_resolve(request, pk):
    Alert.objects.filter(pk=pk).update(resolved=True)
    return Response({"ok": True})


def lead_json(q):
    return {
        "id": q.pk,
        "name": q.name,
        "company": q.company,
        "phone": q.phone,
        "email": q.email,
        "needs": q.needs,
        "quantity": q.quantity,
        "required_date": q.required_date,
        "status": q.status,
        "created_at": q.created_at,
    }


@ledger_view(["GET"], perm="sale.record")
def leads(request):
    qs = QuoteRequest.objects.all()
    if request.query_params.get("status"):
        qs = qs.filter(status=request.query_params["status"])
    return Response([lead_json(q) for q in qs[:300]])


@ledger_view(["PATCH"], perm="sale.record")
def lead_detail(request, pk):
    q = get_object_or_404(QuoteRequest, pk=pk)
    status = body(request).get("status")
    if status not in dict(QuoteRequest.STATUS_CHOICES):
        raise ValueError("Status must be New, Contacted, Quoted or Closed.")
    before = {"status": q.status}
    q.status = status
    with transaction.atomic():
        q.save(update_fields=["status", "updated_at"])
        services.audit(
            request.user,
            "update",
            "lead",
            q.pk,
            f"Lead from {q.name} marked {status}",
            before=before,
            after={"status": status},
        )
    return Response(lead_json(q))


@ledger_view(["GET"], perm="sale.record")
def uploads(request):
    from pathlib import Path

    return Response(
        [
            {
                "id": f.pk,
                "reference": f"ES-F{f.pk}",
                "original_filename": f.original_filename,
                "converted_filename": Path(f.converted_file.name).name if f.converted_file else "",
                "name": f.name,
                "phone": f.phone,
                "note": f.note,
                "created_at": f.created_at,
            }
            for f in FileSubmission.objects.all()[:300]
        ]
    )


@ledger_view(["GET"], perm="sale.record")
def upload_file(request, pk, kind):
    from quotes.views import _file_response

    f = get_object_or_404(FileSubmission, pk=pk)
    field = f.uploaded_file if kind == "original" else f.converted_file if kind == "converted" else None
    if not field:
        return Response({"detail": "That file is not available."}, status=404)
    try:
        return _file_response(field)
    except (FileNotFoundError, OSError):
        return Response({"detail": "This file is no longer stored on the server."}, status=404)


def upload_page_url() -> str:
    return f"{settings.ESICOM_PUBLIC_SITE_URL.rstrip('/')}/upload/"


@ledger_view(["GET"], perm="sale.record")
def qr_code(request):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=12, border=4)
    qr.add_data(upload_page_url())
    qr.make(fit=True)
    out = BytesIO()
    qr.make_image(fill_color="#10243d", back_color="white").save(out, format="PNG")
    resp = HttpResponse(out.getvalue(), content_type="image/png")
    resp["Cache-Control"] = "private, max-age=300"
    resp["X-Upload-Url"] = upload_page_url()
    return resp


@ledger_view(["GET"], perm="sale.record")
def qr_info(request):
    return Response({"url": upload_page_url()})


@ledger_view(["GET"], perm="audit.view")
def audit_log(request):
    qs = AuditLog.objects.select_related("user")
    if request.query_params.get("q"):
        qs = qs.filter(summary__icontains=request.query_params["q"])
    return Response(
        [
            {
                "id": a.pk,
                "at": a.at,
                "user": (a.user.get_full_name() or a.user.email) if a.user else "System",
                "action": a.action,
                "entity": a.entity,
                "entity_id": a.entity_id,
                "summary": a.summary,
                "role": a.role,
                "before": a.before,
                "after": a.after,
                "reason": a.reason,
                "request_id": a.request_id,
            }
            for a in qs[:500]
        ]
    )


# ---------- role permissions, approvals, deliveries and portal scope (Step 09) ----------


@ledger_view(["GET"], owner_only=True)
def permission_matrix(request):
    matrix = permissions.role_permissions()
    return Response(
        {
            "roles": [
                {
                    "name": name,
                    "label": label,
                    "description": description,
                    "permissions": sorted(matrix.get(name, set())),
                }
                for name, (label, description) in permissions.ROLE_DEFINITIONS.items()
            ],
            "permissions": [
                {"codename": code, "name": name, "description": description}
                for code, (name, description) in permissions.PERMISSIONS.items()
            ],
        }
    )


def stock_event_json(event):
    approval = ApprovalRequest.objects.filter(
        source_type="stock_event", source_id=str(event.pk)
    ).first()
    return {
        "id": event.pk,
        "product": {"id": event.product_id, "name": event.product.name},
        "kind": event.kind,
        "kind_label": event.get_kind_display(),
        "quantity": event.quantity,
        "status": event.status,
        "note": event.note,
        "reason": event.reason,
        "occurred_at": event.occurred_at,
        "recorded_at": event.recorded_at,
        "requested_by": event.requested_by.email if event.requested_by else None,
        "decided_by": event.decided_by.email if event.decided_by else None,
        "decided_at": event.decided_at,
        "approval_id": approval.pk if approval else None,
        "approval_status": approval.status if approval else None,
    }


def approval_json(approval):
    return {
        "id": approval.pk,
        "type": approval.type,
        "source_type": approval.source_type,
        "source_id": approval.source_id,
        "status": approval.status,
        "requested_by": approval.requested_by.email if approval.requested_by else None,
        "decided_by": approval.decided_by.email if approval.decided_by else None,
        "decided_at": approval.decided_at,
        "reason": approval.reason,
        "payload": approval.payload,
        "created_at": approval.created_at,
    }


@ledger_view(["GET", "POST"], perm="stock.event.create")
def stock_events(request):
    if request.method == "POST":
        data = body(request)
        product = get_object_or_404(Product, pk=data.get("product_id"))
        kind = str(data.get("kind") or "")
        qty = whole_qty(data.get("qty"), "Quantity")
        note = clean_text(data.get("note") or data.get("reason"), "Reason", max_len=300)
        event, approval = services.create_stock_event(request.user, product, kind, qty, note)
        event = StockEvent.objects.select_related("product", "requested_by", "decided_by").get(pk=event.pk)
        return Response({**stock_event_json(event), "approval_id": approval.pk if approval else None}, status=201)
    qs = StockEvent.objects.select_related("product", "requested_by", "decided_by")
    if not (is_owner(request.user) or is_admin_or_owner(request.user)):
        qs = qs.filter(requested_by=request.user)
    return Response([stock_event_json(e) for e in qs[:300]])


@ledger_view(["GET"], perm="stock.event.approve")
def approvals(request):
    qs = ApprovalRequest.objects.select_related("requested_by", "decided_by")
    status = request.query_params.get("status")
    if status in ApprovalRequest.Status.values:
        qs = qs.filter(status=status)
    return Response([approval_json(a) for a in qs[:200]])


@ledger_view(["POST"], perm="stock.event.approve")
def approval_decide(request, pk):
    approval = get_object_or_404(ApprovalRequest, pk=pk)
    data = body(request)
    decision = str(data.get("decision") or "").strip().lower()
    reason = clean_text(data.get("reason"), "Reason", max_len=300)
    event, approval = services.decide_stock_event_approval(request.user, approval, decision, reason)
    event = StockEvent.objects.select_related("product", "requested_by", "decided_by").get(pk=event.pk)
    return Response({"event": stock_event_json(event), "approval": approval_json(approval)})


@ledger_view(["POST"], perm="return.inspect")
def return_line_inspect(request, pk):
    line = get_object_or_404(ReturnLine, pk=pk)
    data = body(request)
    outcome = str(data.get("outcome") or "").strip().lower()
    cause = str(data.get("cause") or "").strip().lower()
    note = clean_text(data.get("note"), "Note", max_len=300)
    inspection = services.inspect_return_line(request.user, line, outcome, cause, note)
    return Response(
        {
            "id": inspection.pk,
            "line_id": line.pk,
            "outcome": inspection.outcome,
            "cause": inspection.cause,
            "note": inspection.note,
            "inspector": request.user.email,
            "inspected_at": inspection.inspected_at,
        },
        status=201,
    )


def delivery_scope(user):
    qs = SalesOrder.objects.select_related("customer", "delivery_person").prefetch_related(
        "lines__product"
    )
    if permissions.has_permission(user, "delivery.view_all"):
        return qs
    return qs.filter(delivery_person=user)


def delivery_json(order):
    """Assigned-delivery payload: no prices, costs, discounts or internal notes."""
    return {
        "id": order.pk,
        "number": order.number,
        "status": order.status,
        "requested_date": order.requested_date,
        "area": order.area,
        "delivery_note": order.delivery_note,
        "delivered_at": order.delivered_at,
        "delivery_confirmed_by": order.delivery_confirmed_by,
        "dispatched_at": order.dispatched_at,
        "customer": {
            "name": order.customer.name,
            "phone": display_ke_phone(order.customer.phone),
            "address": order.customer.address,
        },
        "items": [
            {
                "description": ln.description or (ln.product.name if ln.product_id else ""),
                "quantity": ln.quantity,
            }
            for ln in order.lines.all()
        ],
    }


@ledger_view(["GET"], perm="delivery.view_assigned")
def deliveries(request):
    return Response([delivery_json(o) for o in delivery_scope(request.user)[:200]])


@ledger_view(["POST"], perm="delivery.mark_delivered")
def delivery_delivered(request, pk):
    order = delivery_scope(request.user).filter(pk=pk).first()
    if order is None:
        return Response({"detail": "Not found."}, status=404)
    if order.status == SalesOrder.Status.DELIVERED:
        raise ValueError("This delivery is already marked Delivered.")
    if order.status == SalesOrder.Status.CANCELLED:
        raise ValueError("This order was cancelled.")
    with transaction.atomic():
        locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
        if locked.status == SalesOrder.Status.DELIVERED:
            raise ValueError("This delivery is already marked Delivered.")
        before = {"status": locked.status, "delivered_at": locked.delivered_at}
        locked.status = SalesOrder.Status.DELIVERED
        locked.delivered_at = timezone.now()
        locked.delivery_confirmed_by = SalesOrder.ConfirmedBy.COMPANY
        locked.save(update_fields=["status", "delivered_at", "delivery_confirmed_by"])
        services.audit(
            request.user,
            "delivered",
            "sales_order",
            locked.pk,
            f"Marked order {locked.number} Delivered",
            before=before,
            after={"status": "delivered", "confirmed_by": "company"},
        )
    return Response(delivery_json(delivery_scope(request.user).get(pk=order.pk)))


@ledger_view(["POST"], perm="sale.record")
def delivery_confirm(request, pk):
    order = delivery_scope(request.user).filter(pk=pk).first()
    if order is None:
        # Owner/admin may confirm any; fall back to direct lookup for sale.record users.
        order = SalesOrder.objects.filter(pk=pk).first()
    if order is None:
        return Response({"detail": "Not found."}, status=404)
    data = body(request)
    confirmed_date = parse_date(data.get("confirmed_date"), "Confirmed date")
    with transaction.atomic():
        locked = services.confirm_order(request.user, order, confirmed_date=confirmed_date)
    return Response(delivery_json(delivery_scope(request.user).get(pk=locked.pk) if delivery_scope(request.user).filter(pk=locked.pk).exists() else locked))


@ledger_view(["POST"], perm="delivery.view_all")
def delivery_assign(request, pk):
    order = SalesOrder.objects.filter(pk=pk).first()
    if order is None:
        return Response({"detail": "Not found."}, status=404)
    data = body(request)
    person_id = data.get("delivery_person_id") or data.get("delivery_person")
    if person_id in (None, ""):
        person = None
    else:
        person = get_object_or_404(User, pk=person_id)
    with transaction.atomic():
        locked = services.assign_delivery(request.user, order, person)
    return Response(delivery_json(delivery_scope(request.user).get(pk=locked.pk) if delivery_scope(request.user).filter(pk=locked.pk).exists() else locked))


@ledger_view(["POST"], perm="delivery.view_all")
def delivery_dispatch(request, pk):
    order = SalesOrder.objects.filter(pk=pk).first()
    if order is None:
        return Response({"detail": "Not found."}, status=404)
    data = body(request)
    person_id = data.get("delivery_person_id") or data.get("delivery_person")
    person = None
    if person_id not in (None, ""):
        person = get_object_or_404(User, pk=person_id)
    note = clean_text(data.get("delivery_note", ""), "Delivery note", max_len=300) if data.get("delivery_note") not in (None, "") else None
    with transaction.atomic():
        locked = services.dispatch_order(request.user, order, delivery_person=person, delivery_note=note)
    return Response(delivery_json(delivery_scope(request.user).get(pk=locked.pk) if delivery_scope(request.user).filter(pk=locked.pk).exists() else locked))


@ledger_view(["POST"], perm="delivery.view_assigned")
def delivery_attempt(request, pk):
    order = delivery_scope(request.user).filter(pk=pk).first()
    if order is None:
        order = SalesOrder.objects.filter(pk=pk).first()
    if order is None:
        return Response({"detail": "Not found."}, status=404)
    data = body(request)
    note = clean_text(data.get("note", data.get("delivery_note", "")), "Note", max_len=300)
    with transaction.atomic():
        locked = services.record_delivery_attempt(request.user, order, note)
    return Response(delivery_json(delivery_scope(request.user).get(pk=locked.pk) if delivery_scope(request.user).filter(pk=locked.pk).exists() else locked))



def portal_view(methods):
    def deco(fn):
        fn = handles_errors(fn)
        fn = permission_classes([IsCustomerAccount])(fn)
        fn = authentication_classes([PortalSessionAuthentication])(fn)
        return api_view(methods)(fn)

    return deco


@portal_view(["GET"])
def portal_catalogue(request):
    if not permissions.has_permission(request.user, "portal.self"):
        return Response({"detail": "Your role cannot do this."}, status=403)
    if auth.customer_for_user(request.user) is None:
        return Response({"detail": "No customer profile is linked to this account."}, status=404)
    rows = Product.objects.filter(active=True).order_by("name")
    return Response(
        [{"id": p.pk, "name": p.name, "unit": p.unit, "price": p.price, "vat_exempt": p.vat_exempt} for p in rows]
    )


@portal_view(["POST"])
def portal_order_create(request):
    customer = auth.customer_for_user(request.user)
    if customer is None:
        return Response({"detail": "No customer profile is linked to this account."}, status=404)
    data = body(request)
    items = parse_items(data.get("items"), can_exempt=False, with_vat=flag(data.get("with_vat", True)))
    requested_date = parse_date(data.get("requested_date"), "Requested date")
    area = clean_text(data.get("area", ""), "Area", max_len=120)
    delivery_charge = 0
    if data.get("delivery_charge") not in (None, ""):
        delivery_charge = whole_kes(data.get("delivery_charge"), "Delivery charge", minimum=0)
    paid_now = 0
    if data.get("paid_now") not in (None, ""):
        paid_now = whole_kes(data.get("paid_now"), "Paid now", minimum=0)
    order = services.place_portal_order(
        request.user,
        customer,
        items,
        requested_date=requested_date,
        area=area,
        delivery_charge=delivery_charge,
        paid_now=paid_now,
        payment_method=str(data.get("payment_method") or "mpesa"),
    )
    return Response(
        {
            "id": order.pk,
            "number": order.number,
            "status": order.status,
            "requested_date": order.requested_date,
            "lines": [
                {"description": ln.description, "quantity": ln.quantity, "unit_price": ln.unit_price}
                for ln in order.lines.all()
            ],
        },
        status=201,
    )


@portal_view(["GET"])
def portal_me(request):
    if not permissions.has_permission(request.user, "portal.self"):
        return Response({"detail": "Your role cannot do this."}, status=403)
    customer = auth.customer_for_user(request.user)
    if customer is None:
        return Response({"detail": "No customer profile is linked to this account."}, status=404)
    return Response(
        {
            "id": customer.pk,
            "name": customer.name,
            "email": customer.email,
            "phone": display_ke_phone(customer.phone),
            "address": customer.address,
            "kra_pin": customer.kra_pin,
            "email_verified": bool(customer.email_verified_at),
            "role": "customer",
            "permissions": permissions.permissions_for(request.user),
        }
    )


@portal_view(["POST"])
def portal_order_delivered(request, pk):
    from .models import SalesOrder as _SO
    order = _SO.objects.filter(pk=pk).first()
    if order is None:
        return Response({"detail": "Not found."}, status=404)
    try:
        locked = services.customer_mark_delivered(request.user, order)
    except Exception as e:
        return Response({"detail": str(e)}, status=400)
    return Response({"id": locked.pk, "number": locked.number, "status": locked.status, "delivered_at": locked.delivered_at})


# ---------- chart of accounts and accounting periods (Step 10) ----------


def account_json(account):
    return {
        "id": account.pk,
        "code": account.code,
        "name": account.name,
        "type": account.type,
        "type_label": account.get_type_display(),
        "active": account.active,
    }


@ledger_view(["GET"], perm="report.view")
def accounts(request):
    return Response([account_json(a) for a in Account.objects.all()])


@ledger_view(["GET"], perm="report.view")
def accounts_export(request):
    response = HttpResponse(accounting.chart_csv(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="chart-of-accounts.csv"'
    return response


def period_json(period):
    return {
        "id": period.pk,
        "month": period.month,
        "status": period.status,
        "locked_at": period.locked_at,
        "reopened_by": period.reopened_by.email if period.reopened_by else None,
        "reopen_reason": period.reopen_reason,
        "reopened_at": period.reopened_at,
    }


@ledger_view(["GET"], perm="report.view")
def accounting_periods(request):
    rows = AccountingPeriod.objects.select_related("reopened_by")[:240]
    return Response([period_json(p) for p in rows])


@ledger_view(["POST"], perm="period.reopen")
def accounting_period_lock(request, month):
    reason = clean_text(body(request).get("reason"), "Reason", max_len=300)
    period = accounting.lock_month(month, user=request.user, reason=reason)
    return Response(period_json(period))


@ledger_view(["POST"], perm="period.reopen")
def accounting_period_reopen(request, pk):
    period = get_object_or_404(AccountingPeriod.objects.select_related("reopened_by"), pk=pk)
    reason = clean_text(body(request).get("reason"), "Reason", min_len=3, max_len=300)
    period = accounting.reopen_period(period, request.user, reason)
    return Response(period_json(period))


def _supplier_json(s):
    return {
        "id": s.pk,
        "name": s.name,
        "phone": s.phone,
        "email": s.email,
        "kra_pin": s.kra_pin,
        "notes": s.notes,
        "active": s.active,
        "created_at": s.created_at,
        "updated_at": s.updated_at,
    }


@ledger_view(["GET", "POST"], perm="supplier.view")
def suppliers(request):
    if request.method == "POST":
        if not is_admin_or_owner(request.user):
            raise ValueError("Only the owner or admin can create suppliers.")
        data = body(request)
        name = clean_text(data.get("name"), "Supplier name", min_len=2, max_len=160)
        if Supplier.objects.filter(name__iexact=name).exists():
            raise ValueError("A supplier with this name already exists.")
        s = Supplier.objects.create(
            name=name,
            phone=clean_text(data.get("phone", ""), "Phone", max_len=30),
            email=(data.get("email") or "").strip(),
            kra_pin=clean_text(data.get("kra_pin", ""), "KRA PIN", max_len=20),
            notes=clean_text(data.get("notes", ""), "Notes", max_len=500),
            active=flag(data.get("active", True)),
            created_by=request.user,
        )
        services.audit(request.user, "create", "supplier", s.pk, f"Created supplier {s.name}")
        return Response(_supplier_json(s), status=201)
    qs = Supplier.objects.all()
    q = request.query_params.get("q", "").strip()
    if q:
        qs = qs.filter(name__icontains=q)
    qs = qs.filter(active=request.query_params.get("active", "1") != "0")
    return Response([_supplier_json(s) for s in qs[:500]])


@ledger_view(["GET", "PATCH"], perm="supplier.view")
def supplier_detail(request, pk):
    s = get_object_or_404(Supplier, pk=pk)
    if request.method == "PATCH":
        if not is_admin_or_owner(request.user):
            raise ValueError("Only the owner or admin can edit suppliers.")
        data = body(request)
        if "name" in data:
            name = clean_text(data["name"], "Supplier name", min_len=2, max_len=160)
            if Supplier.objects.filter(name__iexact=name).exclude(pk=s.pk).exists():
                raise ValueError("A supplier with this name already exists.")
            s.name = name
        if "phone" in data:
            s.phone = clean_text(data["phone"], "Phone", max_len=30)
        if "email" in data:
            s.email = (data["email"] or "").strip()
        if "kra_pin" in data:
            s.kra_pin = clean_text(data["kra_pin"], "KRA PIN", max_len=20)
        if "notes" in data:
            s.notes = clean_text(data["notes"], "Notes", max_len=500)
        if "active" in data:
            s.active = flag(data["active"])
        s.save()
        services.audit(request.user, "update", "supplier", s.pk, f"Updated supplier {s.name}")
    # transaction history / balance based on posted purchases
    purchases = s.purchases.all() if hasattr(s, "purchases") else []
    total = sum(getattr(p, "total", 0) for p in purchases)
    return Response({
        **_supplier_json(s),
        "purchase_count": len(purchases) if not hasattr(purchases, "count") else purchases.count(),
        "total_purchased": total,
    })


@ledger_view(["GET", "POST"], perm="supplier.view")
def purchases(request):
    if request.method == "POST":
        if not is_admin_or_owner(request.user):
            raise ValueError("Only the owner or admin can record purchases.")
        data = body(request)
        from .blueprint_models import Supplier
        supplier = Supplier.objects.get(pk=int(data["supplier"]))
        payment_method = data.get("payment_method", "cash")
        reference = clean_text(data.get("reference", ""), "Reference", max_len=60)
        occurred_at = parse_date(data.get("occurred_at"), "Occurred at", required=True)
        from django.utils import timezone as _tz
        if occurred_at is None:
            occurred_at = _tz.now()
        else:
            # combine date with current time
            import datetime as _dt
            occurred_at = _tz.make_aware(_dt.datetime.combine(occurred_at, _dt.time.min))
        lines_raw = data.get("lines") or []
        lines = []
        for ln in lines_raw:
            from .models import Product
            lines.append({
                "product": Product.objects.get(pk=int(ln["product"])),
                "quantity": int(ln["quantity"]),
                "unit_cost": int(ln["unit_cost"]),
                "vat_amount": int(ln.get("vat_amount", 0)),
            })
        vat_amount = int(data.get("vat_amount", 0))

        def make():
            p = services.create_purchase(
                request.user, supplier, payment_method, reference, occurred_at, lines, vat_amount
            )
            return {
                "id": p.pk,
                "number": p.number,
                "supplier": p.supplier_id,
                "payment_method": p.payment_method,
                "reference": p.reference,
                "vat_amount": p.vat_amount,
                "total": p.total,
                "occurred_at": p.occurred_at,
            }

        return once(request, make)
    qs = __import__("ledger.blueprint_models", fromlist=["Purchase"]).Purchase.objects.all()
    return Response([
        {
            "id": p.pk,
            "number": p.number,
            "supplier": p.supplier_id,
            "supplier_name": p.supplier.name,
            "payment_method": p.payment_method,
            "reference": p.reference,
            "vat_amount": p.vat_amount,
            "total": p.total,
            "occurred_at": p.occurred_at,
            "line_count": p.lines.count(),
        }
        for p in qs[:200]
    ])


# ---------- Steps 28-39: deposits, returns, branding, expenses, reports ----------


@ledger_view(["POST"], perm="sale.record")
def order_cancel(request, pk):
    order = get_object_or_404(SalesOrder, pk=pk)
    reason = clean_text(body(request).get("reason", ""), "Reason", max_len=300)
    order = services.cancel_order(request.user, order, reason=reason)
    return Response({"id": order.pk, "number": order.number, "status": order.status})


@ledger_view(["POST"], perm="refund.approve")
def cancellation_refund(request, pk):
    from .blueprint_models import OrderCancellation

    cancellation = get_object_or_404(OrderCancellation.objects.select_related("order"), pk=pk)
    data = body(request)
    amount = None
    if data.get("amount") not in (None, ""):
        amount = whole_kes(data.get("amount"), "Refund amount", minimum=1)
    cancellation = services.record_refund(
        request.user,
        cancellation=cancellation,
        method=str(data.get("method") or "cash"),
        reference=clean_text(data.get("reference"), "Reference", min_len=2, max_len=60),
        amount=amount,
    )
    return Response(
        {
            "id": cancellation.pk,
            "order_number": cancellation.order.number,
            "refund_status": cancellation.refund_status,
            "refund_method": cancellation.refund_method,
            "refund_reference": cancellation.refund_reference,
            "refunded_at": cancellation.refunded_at,
        }
    )


def return_case_json(case):
    return {
        "id": case.pk,
        "number": case.number,
        "status": case.status,
        "invoice": case.invoice_id,
        "customer": case.customer_id,
        "delivered_at": case.delivered_at,
        "reported_at": case.reported_at,
        "reason": case.reason,
        "lines": [
            {"id": ln.pk, "product": ln.product_id, "quantity": ln.quantity, "status": ln.status}
            for ln in case.lines.all()
        ],
    }


@ledger_view(["GET", "POST"], perm="return.inspect")
def return_cases(request):
    from .blueprint_models import ReturnCase

    if request.method == "POST":
        data = body(request)
        invoice = get_object_or_404(Document, pk=int(data.get("invoice")))
        items = []
        for raw in data.get("items") or []:
            items.append(
                {"product": raw.get("product_id", raw.get("product")), "qty": raw.get("qty", raw.get("quantity"))}
            )
        delivered_at = parse_date(data.get("delivered_at"), "Delivered at")
        case = services.create_return_case(
            request.user,
            invoice,
            delivered_at=delivered_at,
            items=items,
            reason=clean_text(data.get("reason", ""), "Reason", max_len=300),
        )
        return Response(return_case_json(case), status=201)
    qs = ReturnCase.objects.select_related("customer", "invoice").prefetch_related("lines")
    return Response([return_case_json(c) for c in qs[:200]])


def service_json(s):
    return {"id": s.pk, "name": s.name, "unit": s.unit, "price": s.price, "active": s.active}


def seed_services():
    from .blueprint_models import Service

    if Service.objects.exists():
        return
    for name, unit, price in [
        ("Printing", "page", 10),
        ("Printing (Colour)", "page", 20),
        ("Photocopy", "page", 10),
        ("Photocopy (Colour)", "page", 20),
        ("Scanning", "page", 30),
        ("Lamination", "sheet", 100),
        ("Binding", "book", 150),
        ("Typing", "page", 0),
    ]:
        Service.objects.create(name=name, unit=unit, price=price)


# Product photos and product names taken from the public website, so the ledger starts
# with the same range the business sells. Prices start at 0 (editable) and stock at 0.
_auto_seed_done = False

WEBSITE_PRODUCTS = [
    ("bulk-print-materials.jpg", "Bulk print materials", "piece", 0),
    ("computer-consumables.jpg", "Computer consumables", "piece", 0),
    ("computer-printer-supplies.jpg", "Computer and printer supplies", "piece", 0),
    ("esicom-asset-tags.jpg", "Esicom asset tags", "piece", 0),
    ("esicom-branded-diary.jpg", "Esicom branded diary", "piece", 0),
    ("esicom-business-cards.jpg", "Esicom business cards", "piece", 0),
    ("esicom-notebook-ivory.jpg", "Esicom notebook (ivory)", "piece", 0),
    ("esicom-polo-reference.jpg", "Esicom polo shirt", "piece", 0),
    ("notebook-design-reference.jpeg", "Notebook design reference", "piece", 0),
    ("office-printers.jpg", "Office printers", "piece", 0),
    ("office-stationery.jpg", "Office stationery", "piece", 0),
    ("paper-filing.jpg", "Paper and filing", "piece", 0),
    ("print-business-cards.jpg", "Printed business cards", "piece", 0),
]


def seed_products(force=False):
    """Create ledger products from the website photos. Idempotent by name."""
    from pathlib import Path

    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage

    from .models import Product

    global _auto_seed_done
    if not force:
        if _auto_seed_done:
            return
    photo_dir = Path(__file__).resolve().parent / "fixtures" / "product_photos"
    for filename, name, unit, price in WEBSITE_PRODUCTS:
        product = Product.objects.filter(name__iexact=name).first()
        if product is None:
            product = Product.objects.create(name=name, unit=unit, price=price, reorder_level=5)
        # Fill in the photo when the product has none and the image file is available.
        if not product.photo:
            src = photo_dir / filename
            if not src.is_file():
                continue
            try:
                from io import BytesIO

                from PIL import Image, ImageOps

                raw_bytes = src.read_bytes()
                if len(raw_bytes) > 10 * 1024 * 1024:
                    continue
                img = Image.open(BytesIO(raw_bytes))
                img = ImageOps.exif_transpose(img)
                img = img.convert("RGB")
                img.thumbnail((1000, 1000))
                out = BytesIO()
                img.save(out, format="JPEG", quality=82, optimize=True)
                processed = out.getvalue()
            except Exception:  # noqa: BLE001  skip unreadable images
                continue
            try:
                saved_name = default_storage.save(
                    f"products/{product.pk}-website.jpg", ContentFile(processed)
                )
                product.photo = saved_name
                product.save(update_fields=["photo"])
            except Exception:  # noqa: BLE001  storage may be read-only in tests
                continue

    if not force:
        _auto_seed_done = True


def expense_json(e):
    return {
        "id": e.pk,
        "category": e.category,
        "account": e.account.code,
        "amount": e.amount,
        "method": e.method,
        "reference": e.reference,
        "occurred_at": e.occurred_at,
        "recorded_at": e.recorded_at,
        "note": e.note,
    }


@ledger_view(["GET", "POST"], perm="expense.record")
def expenses(request):
    from datetime import datetime as _dt
    from datetime import time as _time

    from .blueprint_models import Expense

    if request.method == "POST":
        data = body(request)
        occurred_at = None
        day = parse_date(data.get("occurred_at"), "Occurred at")
        if day is not None:
            occurred_at = timezone.make_aware(_dt.combine(day, _time.min))
        expense = services.record_expense(
            request.user,
            category=clean_text(data.get("category"), "Category", min_len=2, max_len=80),
            account=str(data.get("account") or ""),
            amount=whole_kes(data.get("amount"), "Amount", minimum=1),
            method=str(data.get("method") or "cash"),
            reference=clean_text(data.get("reference", ""), "Reference", max_len=60),
            occurred_at=occurred_at,
            note=clean_text(data.get("note", ""), "Note", max_len=300),
        )
        return Response(expense_json(expense), status=201)
    return Response([expense_json(e) for e in Expense.objects.select_related("account")[:300]])


@ledger_view(["GET", "POST"], perm="sale.record")
def service_list(request):
    from .blueprint_models import Service

    seed_services()
    if request.method == "POST":
        data = body(request)
        name = clean_text(data.get("name"), "Service name", min_len=2, max_len=120)
        unit = clean_text(data.get("unit") or "job", "Unit", min_len=1, max_len=30)
        price = whole_kes(data.get("price", 0), "Price", minimum=0)
        s = Service.objects.create(name=name, unit=unit, price=price, active=flag(data.get("active", True)))
        services.audit(request.user, "create", "service", s.pk, f"Added service {s.name}")
        return Response(service_json(s), status=201)
    qs = Service.objects.filter(active=True) if request.query_params.get("active") != "0" else Service.objects.all()
    return Response([service_json(s) for s in qs.order_by("name")])


@ledger_view(["GET", "PATCH"], perm="sale.record")
def service_detail(request, pk):
    from .blueprint_models import Service

    s = get_object_or_404(Service, pk=pk)
    if request.method == "PATCH":
        data = body(request)
        if "name" in data:
            s.name = clean_text(data.get("name"), "Service name", min_len=2, max_len=120)
        if "unit" in data:
            s.unit = clean_text(data.get("unit"), "Unit", min_len=1, max_len=30)
        if "price" in data:
            s.price = whole_kes(data.get("price"), "Price", minimum=0)
        if "active" in data:
            s.active = flag(data.get("active"))
        s.save()
        return Response(service_json(s))
    return Response(service_json(s))


def design_version_json(v):
    return {
        "id": v.pk,
        "version_number": v.version_number,
        "front_description": v.front_description,
        "back_description": v.back_description,
        "design_text": v.design_text,
        "status": v.status,
        "approved_at": v.approved_at,
        "approved_by": v.approved_by_id,
    }


def branding_job_json(job, detail=False, include_costs=False):
    data = {
        "id": job.pk,
        "number": job.number,
        "customer": job.customer_id,
        "item_description": job.item_description,
        "customer_visible_status": job.customer_visible_status,
        "internal_status": job.internal_status,
        "agreed_price": job.agreed_price,
        "deposit": job.deposit,
        "discount": job.discount,
        "deposit_required": job.deposit_required,
        "approved_design_version": job.approved_design_version_id,
        "locked_at": job.locked_at,
    }
    if detail:
        data["design_versions"] = [design_version_json(v) for v in job.design_versions.all()]
        data["meetings"] = [
            {"id": m.pk, "meeting_time": m.meeting_time, "attendees": m.attendees, "agreed": m.agreed, "visibility": m.visibility}
            for m in job.meetings.all()
        ]
        if include_costs:
            data["costs"] = [
                {"id": c.pk, "kind": c.kind, "amount": c.amount, "reference": c.reference}
                for c in job.costs.all()
            ]
    return data


@ledger_view(["GET", "POST"], perm="sale.record")
def branding_jobs(request):
    from .blueprint_models import BrandingJob

    if request.method == "POST":
        data = body(request)
        customer = customer_from(data, request)
        job = services.create_branding_job(
            request.user,
            customer,
            data.get("item_description"),
            front_description=data.get("front_description", ""),
            back_description=data.get("back_description", ""),
            agreed_price=int(data.get("agreed_price") or 0),
            deposit=int(data.get("deposit") or 0),
            discount=int(data.get("discount") or 0),
            deposit_required=flag(data.get("deposit_required")),
            payment_method=str(data.get("payment_method") or "cash"),
        )
        return Response(
            branding_job_json(job, detail=True, include_costs=permissions.has_permission(request.user, "cost.view")),
            status=201,
        )
    qs = BrandingJob.objects.prefetch_related("design_versions", "meetings", "costs")
    can_see_costs = permissions.has_permission(request.user, "cost.view")
    return Response([branding_job_json(j, detail=True, include_costs=can_see_costs) for j in qs[:200]])


@ledger_view(["GET"], perm="sale.record")
def branding_job_detail(request, pk):
    from .blueprint_models import BrandingJob

    job = get_object_or_404(BrandingJob.objects.prefetch_related("design_versions", "meetings", "costs"), pk=pk)
    return Response(
        branding_job_json(job, detail=True, include_costs=permissions.has_permission(request.user, "cost.view"))
    )


@ledger_view(["POST"], perm="sale.record")
def branding_job_design(request, pk):
    from .blueprint_models import BrandingJob

    job = get_object_or_404(BrandingJob, pk=pk)
    data = body(request)
    version = services.submit_design_version(
        request.user,
        job,
        data.get("front_description", ""),
        data.get("back_description", ""),
        logo_file=data.get("logo_file") or None,
        design_text=data.get("design_text", ""),
    )
    return Response(design_version_json(version), status=201)


@ledger_view(["POST"], perm="sale.record")
def design_version_approve(request, pk):
    from .blueprint_models import DesignVersion

    version = get_object_or_404(DesignVersion, pk=pk)
    version = services.approve_design_version(request.user, version)
    return Response(design_version_json(version))


@ledger_view(["POST"], perm="sale.record")
def branding_job_price(request, pk):
    from .blueprint_models import BrandingJob

    job = get_object_or_404(BrandingJob, pk=pk)
    data = body(request)
    job = services.update_branding_price(
        request.user,
        job,
        agreed_price=int(data["agreed_price"]) if "agreed_price" in data else None,
        discount=int(data["discount"]) if "discount" in data else None,
    )
    return Response(branding_job_json(job, detail=True))


@ledger_view(["POST"], perm="sale.record")
def branding_job_meeting(request, pk):
    from datetime import datetime as _dt

    from .blueprint_models import BrandingJob

    job = get_object_or_404(BrandingJob, pk=pk)
    data = body(request)
    raw_time = data.get("meeting_time") or timezone.now().isoformat()
    meeting_time = timezone.now() if not raw_time else _dt.fromisoformat(str(raw_time).replace("Z", "+00:00"))
    if timezone.is_naive(meeting_time):
        meeting_time = timezone.make_aware(meeting_time)
    meeting = services.record_job_meeting(
        request.user,
        job,
        meeting_time,
        data.get("attendees", ""),
        agreed=data.get("agreed", ""),
        visibility=data.get("visibility", "internal"),
    )
    return Response({"id": meeting.pk, "meeting_time": meeting.meeting_time, "visibility": meeting.visibility}, status=201)


@ledger_view(["POST"], perm="sale.record")
def branding_job_cost(request, pk):
    from .blueprint_models import BrandingJob

    job = get_object_or_404(BrandingJob, pk=pk)
    data = body(request)
    cost = services.record_job_cost(
        request.user,
        job,
        str(data.get("kind") or ""),
        whole_kes(data.get("amount"), "Amount", minimum=1),
        reference=clean_text(data.get("reference", ""), "Reference", max_len=100),
    )
    return Response({"id": cost.pk, "kind": cost.kind, "amount": cost.amount}, status=201)


@ledger_view(["POST"], perm="sale.record")
def branding_job_production(request, pk):
    from .blueprint_models import BrandingJob

    job = get_object_or_404(BrandingJob, pk=pk)
    items = []
    for raw in body(request).get("items") or []:
        product = get_object_or_404(Product, pk=int(raw.get("product_id", raw.get("product"))))
        items.append((product, int(raw.get("qty", raw.get("quantity") or 0))))
    job = services.start_branding_production(request.user, job, items=items)
    return Response(branding_job_json(job, detail=True))


@ledger_view(["POST"], perm="sale.record")
def branding_job_deliver(request, pk):
    from .blueprint_models import BrandingJob

    job = get_object_or_404(BrandingJob, pk=pk)
    job = services.deliver_branding_job(request.user, job)
    return Response(
        branding_job_json(job, detail=True, include_costs=permissions.has_permission(request.user, "cost.view"))
    )


@ledger_view(["POST"], perm="sale.record")
def branding_job_cancel(request, pk):
    from .blueprint_models import BrandingJob

    job = get_object_or_404(BrandingJob, pk=pk)
    data = body(request)
    job = services.cancel_branding_job(
        request.user,
        job,
        reason=clean_text(data.get("reason", ""), "Reason", max_len=300),
        amount_charged=int(data.get("amount_charged") or 0),
    )
    return Response(branding_job_json(job, detail=True))


@ledger_view(["GET"], perm="report.view")
def dashboard(request):
    return Response(reports.owner_dashboard())


@ledger_view(["GET", "PUT"], perm="report.view")
def weekly_target(request):
    from .blueprint_models import SystemSetting

    row = SystemSetting.objects.filter(key="weekly_target").first()
    amount = 0
    if row and isinstance(row.value, dict):
        amount = int(row.value.get("amount") or 0)
    if request.method == "PUT":
        data = body(request)
        amount = whole_kes(data.get("amount", 0), "Weekly target", minimum=0)
        SystemSetting.objects.update_or_create(key="weekly_target", defaults={"value": {"amount": amount}})
        return Response({"amount": amount})
    return Response({"amount": amount})


@ledger_view(["GET"], perm="report.view")
def day_activity(request):
    from .blueprint_models import Expense
    from .models import DocType, Document, Payment

    day = parse_date(request.query_params.get("date"), "Date") or services.today()
    collected = Payment.objects.filter(void=False, received_on=day).exclude(method=Payment.Method.CREDIT_NOTE)
    invoiced = Document.objects.filter(doc_type=DocType.INVOICE, void=False, issued_on=day)
    expenses_qs = Expense.objects.filter(occurred_at__date=day)
    events = []
    for d in invoiced.select_related("customer"):
        events.append({
            "at": d.created_at,
            "kind": "sale",
            "title": f"Invoice {d.number}",
            "detail": d.customer.name,
            "amount": d.total,
            "lines": [
                {
                    "description": ln.description,
                    "qty": ln.qty,
                    "unit_price": ln.unit_price,
                    "amount": ln.amount,
                }
                for ln in d.lines.all()
            ],
            "customer": d.customer.name,
        })
    for p in collected.select_related("customer"):
        events.append({
            "at": getattr(p, "paid_at", None) or p.created_at,
            "kind": "payment",
            "title": f"Payment from {p.customer.name}",
            "detail": p.get_method_display(),
            "amount": p.amount,
            "reference": p.reference,
            "customer": p.customer.name,
        })
    for e in expenses_qs.select_related("account"):
        events.append({
            "at": e.recorded_at,
            "kind": "expense",
            "title": f"Expense: {e.category}",
            "detail": e.note or e.account.code,
            "amount": -e.amount,
            "category": e.category,
        })
    events.sort(key=lambda x: x["at"])
    # profit: sales ex vat - cogs - expenses
    sales_ex_vat = invoiced.aggregate(s=Coalesce(Sum("subtotal"), 0))["s"] - invoiced.aggregate(v=Coalesce(Sum("vat"), 0))["v"]
    # cogs from journal lines for invoices issued that day
    from .blueprint_models import JournalLine
    cogs = JournalLine.objects.filter(account__code="5000", entry__effective_date=day).aggregate(t=Coalesce(Sum("debit"), 0))["t"]
    expenses_total = expenses_qs.aggregate(t=Coalesce(Sum("amount"), 0))["t"]
    return Response(
        {
            "day": day.isoformat(),
            "collected": collected.aggregate(s=Coalesce(Sum("amount"), 0))["s"],
            "invoiced": invoiced.aggregate(s=Coalesce(Sum("total"), 0))["s"],
            "expenses": expenses_total,
            "profit": sales_ex_vat - cogs - expenses_total,
            "events": [
                {
                    "at": e["at"].isoformat() if hasattr(e["at"], "isoformat") else str(e["at"]),
                    "kind": e["kind"],
                    "title": e["title"],
                    "detail": e["detail"],
                    "amount": e["amount"],
                    "lines": e.get("lines", []),
                    "customer": e.get("customer"),
                    "reference": e.get("reference"),
                    "category": e.get("category"),
                }
                for e in events
            ],
        }
    )


@ledger_view(["GET"], perm="report.view")
def month_book(request):
    from .blueprint_models import Expense
    from .models import DocType, Document, Payment

    month = request.query_params.get("month") or services.today().strftime("%Y-%m")
    year, mon = (int(x) for x in month.split("-"))
    from calendar import monthrange

    last = monthrange(year, mon)[1]
    start = date(year, mon, 1)
    days = []
    for i in range(last):
        day = start + timedelta(days=i)
        collected = Payment.objects.filter(void=False, received_on=day).exclude(method=Payment.Method.CREDIT_NOTE).aggregate(s=Coalesce(Sum("amount"), 0))["s"]
        invoiced = Document.objects.filter(doc_type=DocType.INVOICE, void=False, issued_on=day).aggregate(s=Coalesce(Sum("total"), 0))["s"]
        expenses_total = Expense.objects.filter(occurred_at__date=day).aggregate(t=Coalesce(Sum("amount"), 0))["t"]
        days.append({"day": day.isoformat(), "collected": collected, "invoiced": invoiced, "expenses": expenses_total})
    return Response({"month": month, "days": days})


@ledger_view(["GET"], perm="report.view")
def reports_list(request):
    from .blueprint_models import ReportRun

    return Response(
        [
            {
                "id": r.pk,
                "kind": r.kind,
                "period": r.period,
                "file_path": r.file_path,
                "download_url": f"/api/ledger/reports/{r.pk}/download/",
                "generated_at": r.generated_at,
                "emailed_at": r.emailed_at,
                "corrected_of": r.corrected_of_id,
            }
            for r in ReportRun.objects.all()[:200]
        ]
    )


@ledger_view(["GET"], perm="report.view")
def report_download(request, pk):
    from .blueprint_models import ReportRun

    run = get_object_or_404(ReportRun, pk=pk)
    content = reports.read_report_file(run)
    if content is None:
        return Response({"detail": "The report file was not found in the archive."}, status=404)
    name = reports.report_download_name(run)
    content_type = "text/csv; charset=utf-8" if name.lower().endswith(".csv") else "application/octet-stream"
    return _export_response(content, name, content_type)


@ledger_view(["POST"], perm="report.view")
def reports_generate(request):
    data = body(request)
    kind = str(data.get("kind") or "").lower()
    from .blueprint_models import ReportRun

    corrected_of = None
    if data.get("corrected_of"):
        corrected_of = get_object_or_404(ReportRun, pk=int(data["corrected_of"]))
    if kind == ReportRun.Kind.DAILY:
        run = reports.generate_daily_report(request.user, data.get("period"), corrected_of=corrected_of)
    elif kind == ReportRun.Kind.WEEKLY:
        run = reports.generate_weekly_report(request.user, data.get("period"), corrected_of=corrected_of)
    elif kind == ReportRun.Kind.MONTHLY:
        run = reports.generate_monthly_report(request.user, data.get("period"), corrected_of=corrected_of)
    else:
        raise ValueError("Report kind must be daily, weekly or monthly.")
    return Response(
        {
            "id": run.pk,
            "kind": run.kind,
            "period": run.period,
            "file_path": run.file_path,
            "download_url": f"/api/ledger/reports/{run.pk}/download/",
            "generated_at": run.generated_at,
            "corrected_of": run.corrected_of_id,
        },
        status=201,
    )


def _export_response(content, filename, content_type):
    resp = HttpResponse(content, content_type=content_type)
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp["Cache-Control"] = "private, no-store"
    return resp


@ledger_view(["GET"], perm="report.view")
def kra_sales_export(request):
    start, end = period(request)
    fmt = request.query_params.get("format", "csv").lower()
    content = reports.kra_sales_export(start, end, "xlsx" if fmt == "xlsx" else "csv")
    if fmt == "xlsx":
        return _export_response(
            content, "kra-sales.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    return _export_response(content, "kra-sales.csv", "text/csv; charset=utf-8")


@ledger_view(["GET"], perm="report.view")
def kra_vat_export(request):
    start, end = period(request)
    fmt = request.query_params.get("format", "csv").lower()
    content = reports.kra_vat_export(start, end, "xlsx" if fmt == "xlsx" else "csv")
    if fmt == "xlsx":
        return _export_response(
            content, "kra-vat.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    return _export_response(content, "kra-vat.csv", "text/csv; charset=utf-8")


@ledger_view(["GET"], perm="report.view")
def kra_purchases_export(request):
    start, end = period(request)
    fmt = request.query_params.get("format", "csv").lower()
    content = reports.kra_purchases_export(start, end, "xlsx" if fmt == "xlsx" else "csv")
    if fmt == "xlsx":
        return _export_response(
            content, "kra-purchases.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    return _export_response(content, "kra-purchases.csv", "text/csv; charset=utf-8")


@ledger_view(["GET", "PUT"], owner_only=True)
def opening_balance(request):
    if request.method == "PUT":
        obj = opening_balances.save_draft(request.user, body(request))
        return Response(opening_balances.worksheet_json(obj))
    return Response(opening_balances.worksheet_json())


@ledger_view(["POST"], owner_only=True)
def opening_balance_preview(request):
    data = body(request)
    figures = opening_balances.clean_figures(data.get("figures"))
    preview = opening_balances.build_preview(figures)
    preview["cut_off_date"] = opening_balances.parse_cut_off(data.get("cut_off_date")).isoformat()
    return Response({"preview": preview})


@ledger_view(["POST"], owner_only=True)
def opening_balance_approve(request):
    data = body(request)
    obj = opening_balances.approve(
        request.user, data.get("approved_name", ""), data.get("digest")
    )
    return Response(opening_balances.worksheet_json(obj))


@ledger_view(["POST"], owner_only=True)
def opening_balance_post(request):
    data = body(request)
    obj = opening_balances.post(request.user, data.get("digest"))
    return Response(opening_balances.worksheet_json(obj))
