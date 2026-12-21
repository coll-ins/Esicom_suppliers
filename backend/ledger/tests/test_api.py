import re
from io import BytesIO

import pytest
from django.core import mail
from django.test import Client
from django.urls import get_resolver
from pypdf import PdfReader

from ledger import services
from ledger.models import Customer, LoginAttempt

from .conftest import PASSWORD, item, logged_in

pytestmark = pytest.mark.django_db
PUBLIC = {
    "auth/csrf/",
    "auth/login/",
    "auth/reset/request/",
    "auth/reset/confirm/",
    "auth/mfa/verify/",
    "auth/mfa/recover/",
    "auth/mfa/recover/confirm/",
    "auth/customer/signup/",
    "auth/customer/verify/",
    "auth/customer/verify/resend/",
    "auth/customer/login/",
    "auth/customer/logout/",
}


def ledger_paths():
    resolver = get_resolver()
    for pattern in resolver.url_patterns:
        if str(pattern.pattern) == "api/ledger/":
            for sub in pattern.url_patterns:
                yield re.sub(r"<int:\w+>", "1", re.sub(r"<str:\w+>", "original", str(sub.pattern)))


def post(client, url, data=None):
    return client.post(url, data or {}, content_type="application/json")


def test_every_ledger_endpoint_requires_login():
    c = Client()
    paths = list(ledger_paths())
    assert len(paths) > 40
    for p in paths:
        if p in PUBLIC:
            continue
        for method in ("get", "post"):
            r = getattr(c, method)(f"/api/ledger/{p}", content_type="application/json")
            assert r.status_code in (401, 403, 405), (p, method, r.status_code)
            assert r.status_code != 200


def test_staff_cannot_reach_owner_endpoints(staff_client):
    for p in ("users/", "settings/", "audit/", "reports/profit/"):
        assert staff_client.get(f"/api/ledger/{p}").status_code == 403, p


def test_staff_never_sees_cost(owner, staff_client, paper):
    r = staff_client.get("/api/ledger/products/")
    assert "cost_price" not in r.json()[0]
    detail = staff_client.get(f"/api/ledger/products/{paper.pk}/").json()
    assert "cost_price" not in detail and all("unit_cost" not in m for m in detail["movements"])
    r = post(staff_client, "/api/ledger/products/", {"name": "Pens", "price": 20, "cost_price": 10})
    assert r.status_code == 400 and "owner" in r.json()["detail"]
    # Step 09: staff have no access to company reports, including the money report.
    assert staff_client.get("/api/ledger/reports/money/").status_code == 403


def test_owner_sees_cost(owner_client, paper):
    assert owner_client.get("/api/ledger/products/").json()[0]["cost_price"] == 500


def test_staff_vat_exempt_needs_owner_permission(staff_client, paper, owner_client):
    r = staff_client.patch(f"/api/ledger/products/{paper.pk}/", {"vat_exempt": True}, content_type="application/json")
    assert r.status_code == 400
    owner_client.put("/api/ledger/settings/", {"staff_can_set_vat_exempt": True}, content_type="application/json")
    r = staff_client.patch(f"/api/ledger/products/{paper.pk}/", {"vat_exempt": True}, content_type="application/json")
    assert r.status_code == 200 and r.json()["vat_exempt"] is True


def test_staff_cannot_void(staff_client, owner, customer, paper):
    inv = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    r = post(staff_client, f"/api/ledger/documents/{inv.pk}/void/", {"reason": "nope"})
    assert r.status_code == 400 and "Only the owner" in r.json()["detail"]


def test_login_lockout_after_five_failures(owner):
    c = Client()
    for _ in range(5):
        r = post(c, "/api/ledger/auth/login/", {"email": owner.email, "password": "wrong"})
        assert r.status_code == 400
    assert "locked" in r.json()["detail"]
    r = post(c, "/api/ledger/auth/login/", {"email": owner.email, "password": PASSWORD})
    assert r.status_code == 429  # even the right password waits 15 minutes
    LoginAttempt.objects.update(locked_until=None, failures=0)
    assert post(c, "/api/ledger/auth/login/", {"email": owner.email, "password": PASSWORD}).status_code == 200


def test_lockout_also_applies_to_unknown_emails():
    c = Client()
    for _ in range(5):
        post(c, "/api/ledger/auth/login/", {"email": "nobody@example.com", "password": "x"})
    r = post(c, "/api/ledger/auth/login/", {"email": "nobody@example.com", "password": "x"})
    assert r.status_code == 429


def test_password_reset_by_email_code(owner):
    c = Client()
    r = post(c, "/api/ledger/auth/reset/request/", {"email": owner.email})
    assert r.status_code == 200
    code = re.search(r"\b(\d{6})\b", mail.outbox[0].body).group(1)
    r = post(
        c,
        "/api/ledger/auth/reset/confirm/",
        {"email": owner.email, "code": "000000" if code != "000000" else "111111", "password": "New-Password-123!"},
    )
    assert r.status_code == 400
    r = post(
        c, "/api/ledger/auth/reset/confirm/", {"email": owner.email, "code": code, "password": "New-Password-123!"}
    )
    assert r.status_code == 200
    assert (
        post(
            c, "/api/ledger/auth/reset/confirm/", {"email": owner.email, "code": code, "password": "Other-Pass-456!"}
        ).status_code
        == 400
    )
    assert (
        post(c, "/api/ledger/auth/login/", {"email": owner.email, "password": "New-Password-123!"}).status_code == 200
    )


def test_reset_request_does_not_reveal_accounts():
    r = post(Client(), "/api/ledger/auth/reset/request/", {"email": "nobody@example.com"})
    assert r.status_code == 200 and len(mail.outbox) == 0


def test_log_out_everywhere(owner):
    phone, laptop = logged_in(owner), logged_in(owner)
    assert laptop.get("/api/ledger/auth/me/").status_code == 200
    assert post(phone, "/api/ledger/auth/logout-all/").status_code == 200
    assert laptop.get("/api/ledger/auth/me/").status_code == 403
    assert logged_in(owner).get("/api/ledger/auth/me/").status_code == 200


def test_removed_staff_is_logged_out(owner_client, staff, staff_client):
    assert post(owner_client, f"/api/ledger/users/{staff.pk}/remove/").status_code == 200
    assert staff_client.get("/api/ledger/home/").status_code == 403


def test_owner_adds_staff(owner_client):
    r = post(
        owner_client, "/api/ledger/users/", {"name": "Jane Wanjiku", "email": "jane@example.com", "password": "short"}
    )
    assert r.status_code == 400
    r = post(
        owner_client,
        "/api/ledger/users/",
        {"name": "Jane Wanjiku", "email": "jane@example.com", "password": "Jane-Starting-Pass-1"},
    )
    assert r.status_code == 201 and r.json()["role"] == "staff"
    c = Client()
    r = post(c, "/api/ledger/auth/login/", {"email": "jane@example.com", "password": "Jane-Starting-Pass-1"})
    assert r.status_code == 200 and c.get("/api/ledger/reports/profit/").status_code == 403


def test_csrf_is_enforced_for_logged_in_requests(owner):
    c = Client(enforce_csrf_checks=True)
    c.get("/api/ledger/auth/csrf/")
    token = c.cookies["csrftoken"].value
    r = c.post(
        "/api/ledger/auth/login/",
        {"email": owner.email, "password": PASSWORD},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert r.status_code == 200
    r = c.post("/api/ledger/customers/", {"name": "No Token"}, content_type="application/json")
    assert r.status_code == 403
    r = c.post(
        "/api/ledger/customers/",
        {"name": "With Token"},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value,
    )
    assert r.status_code == 201


def test_login_without_csrf_token_is_rejected(owner):
    c = Client(enforce_csrf_checks=True)
    r = c.post("/api/ledger/auth/login/", {"email": owner.email, "password": PASSWORD}, content_type="application/json")
    assert r.status_code == 403


# ---------- validation ----------


@pytest.mark.parametrize(
    "phone,ok",
    [
        ("0712345678", True),
        ("0112 345 678", True),
        ("+254712345678", True),
        ("254712345678", True),
        ("0812345678", False),
        ("071234567", False),
        ("+255712345678", False),
        ("hello", False),
    ],
)
def test_customer_phone_validation(owner_client, phone, ok):
    r = post(owner_client, "/api/ledger/customers/", {"name": "Test Co", "phone": phone})
    assert (r.status_code == 201) is ok, r.content
    if not ok:
        assert "07, 01 or +254" in r.json()["detail"]


@pytest.mark.parametrize("name", ["", "a", "!!!", "x" * 161])
def test_customer_name_rejects_gibberish(owner_client, name):
    assert post(owner_client, "/api/ledger/customers/", {"name": name}).status_code == 400


def test_money_must_be_whole_shillings(owner_client):
    r = post(owner_client, "/api/ledger/products/", {"name": "Pens", "price": "20.50"})
    assert r.status_code == 400 and "No cents" in r.json()["detail"]
    r = post(owner_client, "/api/ledger/products/", {"name": "Pens", "price": "1,500", "opening_qty": 3})
    assert r.status_code == 201 and r.json()["price"] == 1500 and r.json()["on_hand"] == 3


def test_stock_cannot_be_edited_directly(owner_client, paper):
    r = owner_client.patch(f"/api/ledger/products/{paper.pk}/", {"on_hand": 999}, content_type="application/json")
    assert r.status_code == 400 and "Receive or Take out" in r.json()["detail"]


def test_issued_documents_cannot_be_edited(owner_client, owner, customer, paper):
    inv = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    r = owner_client.patch(f"/api/ledger/documents/{inv.pk}/update/", {"total": 1}, content_type="application/json")
    assert r.status_code == 400
    r = owner_client.patch(
        f"/api/ledger/documents/{inv.pk}/update/", {"etims_number": "KRA123"}, content_type="application/json"
    )
    assert r.status_code == 200 and r.json()["etims_number"] == "KRA123"


# ---------- flows ----------


def test_cash_sale_with_receipt_over_api(staff_client, paper):
    r = post(
        staff_client,
        "/api/ledger/sales/",
        {
            "walk_in": True,
            "items": [{"product_id": paper.pk, "qty": 2}, {"description": "Lamination", "qty": 2, "unit_price": 50}],
            "paid_now": {"amount": 1700, "method": "mpesa", "reference": "tkb7xy12ab"},
            "receipt": True,
            "with_vat": True,
        },
    )
    assert r.status_code == 201, r.content
    data = r.json()
    # paper 1300 + VAT 208, lamination 100 + VAT 16
    assert data["invoice"]["total"] == 1624 and data["invoice"]["status"] == "paid"
    assert data["overpaid"] == 76 and data["receipt"]["total"] == 1624
    pdf = staff_client.get(f"/api/ledger/documents/{data['receipt']['id']}/pdf/")
    text = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert "RECEIPT" in text and "1,624" in text and "TKB7XY12AB" in text


def test_sale_blocked_over_stock_over_api(staff_client, customer, paper):
    r = post(
        staff_client, "/api/ledger/sales/", {"customer_id": customer.pk, "items": [{"product_id": paper.pk, "qty": 21}]}
    )
    assert r.status_code == 400 and "only 20 left" in r.json()["detail"]


def test_sale_with_new_customer_rolls_back_on_error(staff_client, paper):
    r = post(
        staff_client,
        "/api/ledger/sales/",
        {"new_customer": {"name": "Fresh Co", "phone": "0712345678"}, "items": [{"product_id": paper.pk, "qty": 99}]},
    )
    assert r.status_code == 400
    assert not Customer.objects.filter(name="Fresh Co").exists()


def test_invoice_pdf_total_matches(owner_client, owner, customer, paper):
    inv = services.record_sale(owner, customer, [item(paper, 3)]).invoice
    r = owner_client.get(f"/api/ledger/documents/{inv.pk}/pdf/")
    assert r["Content-Type"] == "application/pdf"
    text = "\n".join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)
    assert inv.number in text and f"{inv.total:,}" in text


def test_statement_pdf_and_email(owner_client, owner, customer, paper):
    services.record_sale(owner, customer, [item(paper, 1)])
    r = post(owner_client, f"/api/ledger/customers/{customer.pk}/statement/", {})
    assert r["Content-Type"] == "application/pdf"
    assert "754" in "\n".join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)
    r = post(owner_client, f"/api/ledger/customers/{customer.pk}/statement/", {"email": True})
    assert r.status_code == 200 and mail.outbox[-1].to == [customer.email]


def test_documents_filter_by_status(owner_client, owner, customer, paper):
    a = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    services.record_sale(owner, customer, [item(paper, 1)], payment={"amount": 754, "method": "cash"})
    unpaid = owner_client.get("/api/ledger/documents/?type=INV&status=unpaid").json()
    assert [d["id"] for d in unpaid] == [a.pk]
    assert len(owner_client.get("/api/ledger/documents/?type=INV&status=paid").json()) == 1


def test_reports_respond(owner_client, owner, customer, paper):
    services.record_sale(owner, customer, [item(paper, 2)], payment={"amount": 1508, "method": "cash"})
    for p in (
        "home/",
        "reports/money/",
        "reports/aging/",
        "reports/sales/",
        "reports/profit/",
        "reports/vat/",
        "buy-list/",
    ):
        assert owner_client.get(f"/api/ledger/{p}").status_code == 200, p
    profit = owner_client.get("/api/ledger/reports/profit/").json()
    assert profit["sales_ex_vat"] == 1300 and profit["cost"] == 1000 and profit["profit"] == 300
    vat = owner_client.get("/api/ledger/reports/vat/").json()
    assert sum(m["vat"] for m in vat["months"]) == 208
    home = owner_client.get("/api/ledger/home/").json()
    assert home["cash_collected"] == 1508 and home["invoiced"] == 1508


def test_qr_code_is_staff_only_png(staff_client):
    r = staff_client.get("/api/ledger/qr.png")
    assert r.status_code == 200 and r["Content-Type"] == "image/png"
    assert r["X-Upload-Url"].endswith("/upload/")
    assert Client().get("/api/ledger/qr.png").status_code == 403


def test_audit_log_records_actions(owner_client, owner, customer, paper):
    services.record_sale(owner, customer, [item(paper, 1)])
    entries = owner_client.get("/api/ledger/audit/").json()
    assert any("Issued ESI-INV" in e["summary"] for e in entries)
    assert any(e["action"] == "login" for e in entries)


def test_retried_sale_with_same_key_is_saved_once(staff_client, paper):
    body = {
        "walk_in": True,
        "items": [{"product_id": paper.pk, "qty": 1}],
        "paid_now": {"amount": 754, "method": "cash"},
    }
    first = staff_client.post("/api/ledger/sales/", body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="k-1")
    again = staff_client.post("/api/ledger/sales/", body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="k-1")
    assert first.status_code == again.status_code == 201
    assert first.json()["invoice"]["number"] == again.json()["invoice"]["number"]
    assert paper.on_hand() == 19


def test_failed_sale_does_not_burn_the_key(staff_client, paper):
    bad = {"walk_in": True, "items": [{"product_id": paper.pk, "qty": 99}], "paid_now": {"amount": 1, "method": "cash"}}
    assert (
        staff_client.post(
            "/api/ledger/sales/", bad, content_type="application/json", HTTP_IDEMPOTENCY_KEY="k-2"
        ).status_code
        == 400
    )
    good = {
        "walk_in": True,
        "items": [{"product_id": paper.pk, "qty": 1}],
        "paid_now": {"amount": 754, "method": "cash"},
    }
    assert (
        staff_client.post(
            "/api/ledger/sales/", good, content_type="application/json", HTTP_IDEMPOTENCY_KEY="k-2"
        ).status_code
        == 201
    )


def test_payment_cannot_be_backdated_far(owner_client, owner, customer, paper):
    services.record_sale(owner, customer, [item(paper, 1)])
    r = post(
        owner_client,
        "/api/ledger/payments/",
        {"customer_id": customer.pk, "amount": 754, "method": "cash", "received_on": "0001-01-01"},
    )
    assert r.status_code == 400 and "60 days" in r.json()["detail"]


def test_new_reset_code_does_not_cancel_the_earlier_one(owner):
    c = Client()
    post(c, "/api/ledger/auth/reset/request/", {"email": owner.email})
    first = re.search(r"\b(\d{6})\b", mail.outbox[0].body).group(1)
    post(c, "/api/ledger/auth/reset/request/", {"email": owner.email})
    r = post(c, "/api/ledger/auth/reset/confirm/", {"email": owner.email, "code": first, "password": "short"})
    assert r.status_code == 400  # weak password rejected...
    r = post(
        c, "/api/ledger/auth/reset/confirm/", {"email": owner.email, "code": first, "password": "Brand-New-Pass-77"}
    )
    assert r.status_code == 200  # ...without using up the code, and the earlier code still works


def test_admin_login_is_locked_after_five_failures(owner):
    owner.is_staff = True
    owner.save()
    c = Client()
    for _ in range(5):
        c.post("/admin/login/", {"username": owner.email, "password": "wrong"})
    r = c.post("/admin/login/", {"username": owner.email, "password": PASSWORD})
    assert r.status_code == 200 and b"locked" in r.content  # stays on the login page


def test_staff_cannot_refund_through_credit_note(owner, staff_client, customer, paper):
    from ledger.models import BusinessSettings

    s = BusinessSettings.load()
    s.staff_can_void = True
    s.save()
    inv = services.record_sale(owner, customer, [item(paper, 1)], payment={"amount": 754, "method": "cash"}).invoice
    r = post(
        staff_client,
        f"/api/ledger/documents/{inv.pk}/credit-note/",
        {"items": [{"description": "Discount", "qty": 1, "unit_price": 100}], "reason": "Agreed", "overpay": "refund"},
    )
    assert r.status_code == 400 and "Only the owner can refund" in r.json()["detail"]
    r = post(
        staff_client,
        f"/api/ledger/documents/{inv.pk}/credit-note/",
        {"items": [{"description": "Discount", "qty": 1, "unit_price": 100}], "reason": "Agreed", "overpay": "credit"},
    )
    assert r.status_code == 201


def test_receive_by_the_pack_multiplies_units_and_divides_cost(owner_client, owner):
    r = post(
        owner_client,
        "/api/ledger/products/",
        {
            "name": "Biscuits",
            "price": 10,
            "cost_price": 8,
            "unit": "piece",
            "pack_size": 24,
            "pack_label": "box",
            "opening_qty": 0,
        },
    )
    assert r.status_code == 201, r.content
    pid = r.json()["id"]
    r = post(owner_client, f"/api/ledger/products/{pid}/receive/", {"qty": 2, "by_pack": True, "unit_cost": 192})
    assert r.status_code == 200, r.content
    assert r.json()["on_hand"] == 48  # 2 boxes x 24
    m = owner_client.get(f"/api/ledger/products/{pid}/").json()["movements"][0]
    assert m["unit_cost"] == 8  # 192 / 24 per box = 8 per biscuit
    assert m["note"] == "2 boxes (24 piece each)"


def test_receive_one_pack_uses_singular_label(owner_client):
    r = post(
        owner_client, "/api/ledger/products/", {"name": "Toner", "price": 100, "pack_size": 6, "pack_label": "box"}
    )
    pid = r.json()["id"]
    post(owner_client, f"/api/ledger/products/{pid}/receive/", {"qty": 1, "by_pack": True})
    m = owner_client.get(f"/api/ledger/products/{pid}/").json()["movements"][0]
    assert m["note"] == "1 box (6 piece each)"


def test_receive_by_pack_rounds_cost_half_up(owner_client, owner):
    r = post(
        owner_client,
        "/api/ledger/products/",
        {
            "name": "Sweets",
            "price": 5,
            "unit": "piece",
            "pack_size": 3,
            "pack_label": "pack",
            "opening_qty": 0,
        },
    )
    pid = r.json()["id"]
    r = post(owner_client, f"/api/ledger/products/{pid}/receive/", {"qty": 1, "by_pack": True, "unit_cost": 10})
    assert r.json()["on_hand"] == 3
    m = owner_client.get(f"/api/ledger/products/{pid}/").json()["movements"][0]
    assert m["unit_cost"] == 3  # 10/3 = 3.33 -> rounds to 3 (half-up on the x2 form)


def test_pack_size_over_one_requires_a_pack_name(owner_client):
    r = post(owner_client, "/api/ledger/products/", {"name": "Loose biscuits", "price": 10, "pack_size": 24})
    assert r.status_code == 400 and "Name the pack" in r.json()["detail"]


def test_staff_cannot_set_pack_cost(owner_client, staff_client):
    r = post(
        owner_client,
        "/api/ledger/products/",
        {
            "name": "Boxed pens",
            "price": 20,
            "unit": "piece",
            "pack_size": 10,
            "pack_label": "box",
        },
    )
    pid = r.json()["id"]
    r = post(staff_client, f"/api/ledger/products/{pid}/receive/", {"qty": 1, "by_pack": True, "unit_cost": 100})
    assert r.status_code == 400 and "owner" in r.json()["detail"]
    r = post(staff_client, f"/api/ledger/products/{pid}/receive/", {"qty": 1, "by_pack": True})
    assert r.status_code == 200 and r.json()["on_hand"] == 10


def test_sale_has_no_vat_unless_customer_asks_for_it(staff_client, paper):
    def sale(amount, **extra):
        body = {
            "walk_in": True,
            "items": [{"product_id": paper.pk, "qty": 1}],
            "paid_now": {"amount": amount, "method": "cash"},
        }
        r = post(staff_client, "/api/ledger/sales/", {**body, **extra})
        assert r.status_code == 201, r.content
        return r.json()["invoice"]

    assert sale(650)["total"] == 650 and sale(650)["vat"] == 0
    assert sale(754, with_vat=True)["total"] == 754


def test_quick_sale_endpoint_is_just_a_normal_walk_in_sale(staff_client, paper):
    r = post(
        staff_client,
        "/api/ledger/sales/",
        {
            "walk_in": True,
            "items": [{"product_id": paper.pk, "qty": 1}],
            "paid_now": {"amount": 650, "method": "cash"},
        },
    )
    assert r.status_code == 201, r.content
    assert r.json()["invoice"]["status"] == "paid"


def test_product_photo_upload_get_and_remove(owner_client, staff_client, paper):
    import base64

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (2000, 1500), "navy").save(buf, format="PNG")
    data = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    r = post(owner_client, f"/api/ledger/products/{paper.pk}/photo/", {"photo": data})
    assert r.status_code == 200 and r.json()["photo"]
    g = owner_client.get(f"/api/ledger/products/{paper.pk}/photo/")
    assert g.status_code == 200 and g["Content-Type"] == "image/jpeg"
    img = Image.open(BytesIO(g.content))
    assert max(img.size) == 1000
    assert post(staff_client, f"/api/ledger/products/{paper.pk}/photo/", {"photo": data}).status_code == 400
    bad = post(owner_client, f"/api/ledger/products/{paper.pk}/photo/", {"photo": "data:image/png;base64,bm90IGFuIGltYWdl"})
    assert bad.status_code == 400
    d = owner_client.delete(f"/api/ledger/products/{paper.pk}/photo/")
    assert d.status_code == 200 and d.json()["photo"] == ""
    assert owner_client.get(f"/api/ledger/products/{paper.pk}/photo/").status_code == 404


# ---------- branding job creation (API contract) ----------

def test_branding_job_create_with_existing_customer(owner_client, customer):
    r = post(owner_client, "/api/ledger/branding-jobs/", {
        "customer_id": customer.pk,
        "item_description": "T-shirts",
        "agreed_price": 5000,
    })
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["item_description"] == "T-shirts"
    assert body["customer"] == customer.pk or body.get("customer_id") == customer.pk
    # it shows up on the list
    lst = owner_client.get("/api/ledger/branding-jobs/").json()
    assert any(j["id"] == body["id"] for j in lst)


def test_branding_job_create_with_new_customer(owner_client):
    r = post(owner_client, "/api/ledger/branding-jobs/", {
        "new_customer": {"name": "Fresh Brand Co", "phone": "0712345678", "email": "fresh@example.com"},
        "item_description": "Bags",
        "agreed_price": 4000,
    })
    assert r.status_code == 201, r.content
    from ledger.models import Customer
    assert Customer.objects.filter(name="Fresh Brand Co").exists()


def test_branding_job_create_walk_in(owner_client):
    r = post(owner_client, "/api/ledger/branding-jobs/", {
        "walk_in": True,
        "item_description": "Pens",
        "agreed_price": 1000,
    })
    assert r.status_code == 201, r.content


def test_branding_job_create_rejects_legacy_customer_field(owner_client, customer):
    # regression guard: frontend must send customer_id, not customer
    r = post(owner_client, "/api/ledger/branding-jobs/", {
        "customer": customer.pk,
        "item_description": "Mugs",
        "agreed_price": 500,
    })
    assert r.status_code == 400
