"""Step 09 — role-based access control and approval workflow."""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from ledger import permissions, services
from ledger.blueprint_models import (
    ApprovalRequest,
    BrandingJob,
    OrderLine,
    Permission,
    ReturnCase,
    ReturnInspection,
    ReturnLine,
    SalesOrder,
    StockEvent,
    SystemSetting,
    UserRole,
)
from ledger.blueprint_models import Role as DbRole
from ledger.models import Customer, Role, StockMovement

from .conftest import item, logged_in, make_user

pytestmark = pytest.mark.django_db
User = get_user_model()


def post(client, url, data=None):
    return client.post(url, data or {}, content_type="application/json")


def patch(client, url, data=None):
    return client.patch(url, data or {}, content_type="application/json")


def internal_client(email, role):
    user = make_user(email, role)
    return user, logged_in(user)


def customer_account(email, name):
    """Create a portal customer through the public signup flow and log in."""
    client = Client()
    body = {"name": name, "email": email, "password": "Customer-Pass-2026!"}
    response = post(client, "/api/ledger/auth/customer/signup/", body)
    assert response.status_code == 201, response.content
    login = post(client, "/api/ledger/auth/customer/login/", {"email": email, "password": body["password"]})
    assert login.status_code == 200, login.content
    return Customer.objects.get(email=email), login.json(), client


def test_roles_permissions_and_default_matrix_are_in_the_database(owner_client):
    assert set(DbRole.objects.values_list("name", flat=True)) >= {
        "owner",
        "admin",
        "staff",
        "delivery",
        "customer",
        "walk_in",
    }
    assert Permission.objects.filter(codename="users.manage").exists()
    assert Permission.objects.filter(codename="price.change").exists()
    stored = SystemSetting.objects.get(key="role_permissions").value
    assert stored["owner"] == sorted(permissions.PERMISSIONS)
    assert "users.manage" not in stored["admin"] and "audit.view" in stored["admin"]
    assert "report.view" not in stored["staff"] and "price.change" not in stored["staff"]
    assert stored["delivery"] == ["delivery.mark_delivered", "delivery.view_assigned"]
    assert stored["customer"] == ["portal.self"]
    assert stored["walk_in"] == []

    response = owner_client.get("/api/ledger/permissions/")
    assert response.status_code == 200
    roles = {r["name"]: r for r in response.json()["roles"]}
    assert set(roles) == set(permissions.ROLE_DEFINITIONS)
    assert "users.manage" in roles["owner"]["permissions"]
    assert "users.manage" not in roles["admin"]["permissions"]


def test_owner_creating_a_user_stores_the_role_assignment(owner_client):
    response = post(
        owner_client,
        "/api/ledger/users/",
        {"name": "Admin Person", "email": "adminrbac@example.com", "password": "Strong-Pass-2026!", "role": "admin"},
    )
    assert response.status_code == 201
    user = User.objects.get(email="adminrbac@example.com")
    assert list(UserRole.objects.filter(user=user).values_list("role__name", flat=True)) == ["admin"]
    body = response.json()
    assert "audit.view" in body["permissions"] and "users.manage" not in body["permissions"]


def test_admin_allowed_actions_and_g09_g10_denials(owner_client, owner, customer, paper):
    admin, admin_client = internal_client("admin09@example.com", Role.ADMIN)
    # Allowed: reports, dashboard, profit, audit view/export (G-25), cost view, product edits, void.
    for path in ("home/", "reports/money/", "reports/profit/", "audit/", "products/", "customers/"):
        assert admin_client.get(f"/api/ledger/{path}").status_code == 200, path
    product = admin_client.get("/api/ledger/products/").json()[0]
    assert product["cost_price"] == 500
    edited = patch(admin_client, f"/api/ledger/products/{paper.pk}/", {"name": "A4 paper ream 80gsm"})
    assert edited.status_code == 200

    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    voided = post(admin_client, f"/api/ledger/documents/{invoice.pk}/void/", {"reason": "Wrong customer"})
    assert voided.status_code == 200 and voided.json()["void"] is True

    # Denied: user/role management and owner-reserved settings.
    assert admin_client.get("/api/ledger/users/").status_code == 403
    assert (
        post(
            admin_client,
            "/api/ledger/users/",
            {"name": "Sneaky", "email": "sneaky09@example.com", "password": "Strong-Pass-2026!", "role": "staff"},
        ).status_code
        == 403
    )
    assert admin_client.get("/api/ledger/settings/").status_code == 403
    assert (
        admin_client.put("/api/ledger/settings/", {"vat_percent": 0}, content_type="application/json").status_code
        == 403
    )
    assert admin_client.get("/api/ledger/permissions/").status_code == 403

    # Denied: price, credit limit, refund, discounts, stock-event approval, period reopen.
    price = patch(admin_client, f"/api/ledger/products/{paper.pk}/", {"price": 700})
    assert price.status_code == 400 and "Only the owner" in price.json()["detail"]
    paper.refresh_from_db()
    assert paper.price == 650
    added = post(admin_client, "/api/ledger/products/", {"name": "Admin pens", "price": 20})
    assert added.status_code == 400 and "Only the owner" in added.json()["detail"]
    limit = patch(admin_client, f"/api/ledger/customers/{customer.pk}/", {"credit_limit": 5000})
    assert limit.status_code == 400 and "Only the owner" in limit.json()["detail"]
    assert (
        post(admin_client, f"/api/ledger/customers/{customer.pk}/refund/", {"amount": 1, "note": "test"}).status_code
        == 403
    )
    assert admin_client.get("/api/ledger/approvals/").status_code == 403
    for code in (
        "users.manage",
        "settings.manage",
        "price.change",
        "discount.give",
        "credit_limit.change",
        "refund.approve",
        "period.reopen",
        "account_mapping.change",
        "delivery_charge.override",
        "stock.event.approve",
    ):
        assert permissions.has_permission(admin, code) is False, code
        assert permissions.has_permission(owner, code) is True, code
    for code in ("audit.view", "cost.view", "report.view", "expense.record", "return.inspect"):
        assert permissions.has_permission(admin, code) is True, code


def test_staff_allowed_actions_and_secret_boundaries(owner_client, owner, customer, paper):
    staff, staff_client = internal_client("staff09@example.com", Role.STAFF)
    sale = post(
        staff_client,
        "/api/ledger/sales/",
        {"walk_in": True, "items": [{"product_id": paper.pk, "qty": 1}], "paid_now": {"amount": 650, "method": "cash"}},
    )
    assert sale.status_code == 201, sale.content
    assert staff_client.get("/api/ledger/customers/").status_code == 200
    assert staff_client.get("/api/ledger/documents/").status_code == 200
    assert staff_client.get("/api/ledger/buy-list/").status_code == 200

    # No cost data through list, detail, movements or nested payloads.
    listing = staff_client.get("/api/ledger/products/").json()[0]
    assert "cost_price" not in listing
    detail = staff_client.get(f"/api/ledger/products/{paper.pk}/").json()
    assert "cost_price" not in detail and all("unit_cost" not in m for m in detail["movements"])

    # No price setting, product creation, discounts, expenses, reports, audit or owner screens.
    assert patch(staff_client, f"/api/ledger/products/{paper.pk}/", {"price": 700}).status_code == 400
    assert patch(staff_client, f"/api/ledger/products/{paper.pk}/", {"name": "Renamed"}).status_code == 400
    assert post(staff_client, "/api/ledger/products/", {"name": "Staff pens", "price": 20}).status_code == 400
    assert (
        post(staff_client, "/api/ledger/products/", {"name": "Staff pens", "price": 20, "cost_price": 10}).status_code
        == 400
    )
    for path in (
        "home/",
        "reports/money/",
        "reports/aging/",
        "reports/sales/",
        "reports/profit/",
        "reports/vat/",
        "alerts/",
        "audit/",
        "users/",
        "settings/",
        "permissions/",
        "approvals/",
    ):
        assert staff_client.get(f"/api/ledger/{path}").status_code == 403, path
    for code in (
        "cost.view",
        "supplier.view",
        "price.change",
        "discount.give",
        "expense.record",
        "report.view",
        "report.profit",
        "audit.view",
        "users.manage",
        "settings.manage",
    ):
        assert permissions.has_permission(staff, code) is False, code

    # Staff void stays off until the owner allows it in Settings.
    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    blocked = post(staff_client, f"/api/ledger/documents/{invoice.pk}/void/", {"reason": "Wrong customer"})
    assert blocked.status_code == 400 and "Only the owner" in blocked.json()["detail"]
    owner_client.put("/api/ledger/settings/", {"staff_can_void": True}, content_type="application/json")
    allowed = post(staff_client, f"/api/ledger/documents/{invoice.pk}/void/", {"reason": "Wrong customer"})
    assert allowed.status_code == 200 and allowed.json()["void"] is True


def test_changing_the_database_permission_matrix_changes_access(owner_client):
    admin, admin_client = internal_client("adminmatrix09@example.com", Role.ADMIN)
    assert admin_client.get("/api/ledger/home/").status_code == 200
    row = SystemSetting.objects.get(key="role_permissions")
    matrix = dict(row.value)
    matrix["admin"] = [code for code in matrix["admin"] if code != "report.view"]
    row.value = matrix
    row.save(update_fields=["value"])
    assert admin_client.get("/api/ledger/home/").status_code == 403
    assert permissions.has_permission(admin, "report.view") is False
    assert owner_client.get("/api/ledger/home/").status_code == 200


def test_staff_stock_event_waits_for_owner_approval_while_owner_and_admin_post_immediately(owner_client):
    staff, staff_client = internal_client("staffstock09@example.com", Role.STAFF)
    admin, admin_client = internal_client("adminstock09@example.com", Role.ADMIN)
    owner = User.objects.get(email="owner@example.com")
    product = services.add_product(owner, opening_qty=20, name="Step 9 stock", price=100, cost_price=60)
    movements_before = StockMovement.objects.filter(product=product).count()

    requested = post(
        staff_client,
        "/api/ledger/stock-events/",
        {"product_id": product.pk, "kind": "damaged", "qty": 3, "note": "Box crushed in store room"},
    )
    assert requested.status_code == 201, requested.content
    body = requested.json()
    assert body["status"] == "pending" and body["approval_status"] == "pending"
    event = StockEvent.objects.get(pk=body["id"])
    approval = ApprovalRequest.objects.get(pk=body["approval_id"])
    assert event.status == StockEvent.Status.PENDING and event.decided_by_id is None
    assert approval.status == ApprovalRequest.Status.PENDING and approval.requested_by == staff
    assert product.on_hand() == 20
    assert StockMovement.objects.filter(product=product).count() == movements_before
    assert services.AuditLog.objects.filter(action="request", entity="stock_event", entity_id=str(event.pk)).exists()
    assert services.AuditLog.objects.filter(action="approval_request", entity="approval_request").exists()

    # Only the owner sees and decides approvals; staff see only their own event.
    assert staff_client.get("/api/ledger/approvals/").status_code == 403
    assert admin_client.get("/api/ledger/approvals/").status_code == 403
    assert owner_client.get("/api/ledger/approvals/").json()[0]["id"] == approval.pk
    assert [e["id"] for e in staff_client.get("/api/ledger/stock-events/").json()] == [event.pk]
    assert (
        post(admin_client, f"/api/ledger/approvals/{approval.pk}/decide/", {"decision": "approve"}).status_code == 403
    )

    approved = post(
        owner_client,
        f"/api/ledger/approvals/{approval.pk}/decide/",
        {"decision": "approve", "reason": "Confirmed damaged"},
    )
    assert approved.status_code == 200, approved.content
    assert approved.json()["event"]["status"] == "posted"
    assert approved.json()["approval"]["status"] == "approved"
    event.refresh_from_db()
    approval.refresh_from_db()
    assert event.status == StockEvent.Status.POSTED and event.decided_by == owner
    assert approval.status == ApprovalRequest.Status.APPROVED and approval.decided_by == owner
    assert product.on_hand() == 17
    movement = StockMovement.objects.filter(product=product, kind=StockMovement.Kind.TAKE_OUT).latest("id")
    assert movement.qty == -3 and movement.created_by == owner
    audit = services.AuditLog.objects.filter(action="approve", entity="stock_event", entity_id=str(event.pk)).latest(
        "id"
    )
    assert audit.role == "owner" and audit.after["status"] == "posted"

    # Deciding again does nothing.
    again = post(owner_client, f"/api/ledger/approvals/{approval.pk}/decide/", {"decision": "approve"})
    assert again.status_code == 400 and product.on_hand() == 17

    # Owner and admin post their own stock entries immediately and audited.
    owner_entry = post(
        owner_client,
        "/api/ledger/stock-events/",
        {"product_id": product.pk, "kind": "business_internal_use", "qty": 2, "note": "Office use"},
    )
    assert owner_entry.status_code == 201 and owner_entry.json()["status"] == "posted"
    assert owner_entry.json()["approval_id"] is None and product.on_hand() == 15
    assert services.AuditLog.objects.filter(action="post", entity="stock_event", role="owner").exists()
    admin_entry = post(
        admin_client,
        "/api/ledger/stock-events/",
        {"product_id": product.pk, "kind": "missing", "qty": 1, "note": "Count check"},
    )
    assert admin_entry.status_code == 201 and admin_entry.json()["status"] == "posted"
    assert product.on_hand() == 14


def test_rejected_stock_event_and_failed_approval_leave_stock_unchanged(owner_client, owner, customer, paper):
    staff, staff_client = internal_client("staffreject09@example.com", Role.STAFF)

    rejected = post(
        staff_client,
        "/api/ledger/stock-events/",
        {"product_id": paper.pk, "kind": "personal_internal_use", "qty": 4, "note": "Personal use"},
    ).json()
    rejection = post(
        owner_client,
        f"/api/ledger/approvals/{rejected['approval_id']}/decide/",
        {"decision": "reject", "reason": "Not approved"},
    )
    assert rejection.status_code == 200
    assert rejection.json()["event"]["status"] == "rejected"
    assert rejection.json()["approval"]["status"] == "rejected"
    assert paper.on_hand() == 20
    assert not StockMovement.objects.filter(product=paper, kind=StockMovement.Kind.TAKE_OUT).exists()
    assert services.AuditLog.objects.filter(action="reject", entity="stock_event", reason="Not approved").exists()

    # Requested while stock is enough, then stock falls before approval: approval fails cleanly.
    pending = post(
        staff_client,
        "/api/ledger/stock-events/",
        {"product_id": paper.pk, "kind": "count_difference", "qty": 10, "note": "Shortage found"},
    ).json()
    services.record_sale(owner, customer, [item(paper, 15)])
    assert paper.on_hand() == 5
    failed = post(owner_client, f"/api/ledger/approvals/{pending['approval_id']}/decide/", {"decision": "approve"})
    assert failed.status_code == 400 and "left in stock" in failed.json()["detail"]
    assert ApprovalRequest.objects.get(pk=pending["approval_id"]).status == ApprovalRequest.Status.PENDING
    assert StockEvent.objects.get(pk=pending["id"]).status == StockEvent.Status.PENDING
    assert paper.on_hand() == 5


def test_staff_take_out_endpoint_creates_pending_request_not_stock_change(owner_client, owner, paper):
    staff, staff_client = internal_client("stafftake09@example.com", Role.STAFF)
    requested = post(
        staff_client,
        f"/api/ledger/products/{paper.pk}/take-out/",
        {"qty": 2, "reason": "Office use"},
    )
    assert requested.status_code == 200, requested.content
    assert requested.json()["pending_approval"] is True
    assert paper.on_hand() == 20
    approval = ApprovalRequest.objects.get(pk=requested.json()["approval_id"])
    assert approval.source_type == "stock_event" and approval.status == ApprovalRequest.Status.PENDING

    immediate = post(
        owner_client,
        f"/api/ledger/products/{paper.pk}/take-out/",
        {"qty": 1, "reason": "Office use"},
    )
    assert immediate.status_code == 200 and immediate.json()["pending_approval"] is False
    assert paper.on_hand() == 19


def test_staff_return_inspection_posts_immediately_and_is_audited(owner, owner_client, customer, paper):
    staff, staff_client = internal_client("staffinspect09@example.com", Role.STAFF)
    delivery, delivery_client = internal_client("deliveryinspect09@example.com", Role.DELIVERY)
    invoice = services.record_sale(owner, customer, [item(paper, 2)]).invoice
    case = ReturnCase.objects.create(
        number="ESI-RET-2026-0001",
        invoice=invoice,
        customer=customer,
        delivered_at=timezone.now(),
        reason="Damaged on delivery",
    )
    line = ReturnLine.objects.create(case=case, product=paper, quantity=1)

    assert (
        post(delivery_client, f"/api/ledger/return-lines/{line.pk}/inspect/", {"outcome": "passed"}).status_code == 403
    )
    bad_cause = post(
        staff_client,
        f"/api/ledger/return-lines/{line.pk}/inspect/",
        {"outcome": "passed", "cause": "not_on_the_list", "note": "Check"},
    )
    assert bad_cause.status_code == 400
    inspected = post(
        staff_client,
        f"/api/ledger/return-lines/{line.pk}/inspect/",
        {"outcome": "passed", "cause": "company_fault", "note": "Pack was torn"},
    )
    assert inspected.status_code == 201, inspected.content
    assert inspected.json()["outcome"] == "passed" and inspected.json()["cause"] == "company_fault"
    record = ReturnInspection.objects.get(line=line)
    assert record.inspector == staff and record.outcome == "passed"
    event = services.AuditLog.objects.filter(action="inspect", entity="return_line", entity_id=str(line.pk)).latest(
        "id"
    )
    assert event.role == "staff" and event.after == {"inspected": True, "outcome": "passed", "cause": "company_fault"}

    duplicate = post(
        staff_client,
        f"/api/ledger/return-lines/{line.pk}/inspect/",
        {"outcome": "faulty", "cause": "company_fault"},
    )
    assert duplicate.status_code == 400 and ReturnInspection.objects.filter(line=line).count() == 1

    owner_ok = post(
        owner_client,
        f"/api/ledger/return-lines/{line.pk}/inspect/",
        {"outcome": "faulty", "cause": "wrong_item"},
    )
    assert owner_ok.status_code == 400  # already inspected


def test_delivery_person_sees_only_assigned_deliveries_and_marks_own_delivered(owner, owner_client, customer):
    delivery_one, one_client = internal_client("delivery109@example.com", Role.DELIVERY)
    delivery_two, _ = internal_client("delivery209@example.com", Role.DELIVERY)
    staff, staff_client = internal_client("staffdelivery09@example.com", Role.STAFF)
    product = services.add_product(owner, opening_qty=10, name="Step 9 delivery item", price=500, cost_price=300)
    today = date.today()
    own = SalesOrder.objects.create(
        number="ESI-ORD-2026-0001",
        customer=customer,
        status=SalesOrder.Status.OUT_FOR_DELIVERY,
        requested_date=today + timedelta(days=1),
        area="Kilimani",
        delivery_person=delivery_one,
    )
    OrderLine.objects.create(
        order=own, product=product, description="Delivery item", quantity=2, unit_price=500, discount=50
    )
    other = SalesOrder.objects.create(
        number="ESI-ORD-2026-0002",
        customer=customer,
        status=SalesOrder.Status.OUT_FOR_DELIVERY,
        requested_date=today + timedelta(days=1),
        delivery_person=delivery_two,
    )
    OrderLine.objects.create(order=other, product=product, description="Delivery item", quantity=1, unit_price=500)
    staff_assigned = SalesOrder.objects.create(
        number="ESI-ORD-2026-0003",
        customer=customer,
        status=SalesOrder.Status.PLACED,
        requested_date=today + timedelta(days=2),
        delivery_person=staff,
    )

    listed = one_client.get("/api/ledger/deliveries/")
    assert listed.status_code == 200
    rows = listed.json()
    assert [r["id"] for r in rows] == [own.pk]
    payload = rows[0]
    assert payload["customer"] == {"name": "Acme Ltd", "phone": "0712 345 678", "address": ""}
    assert payload["items"] == [{"description": "Delivery item", "quantity": 2}]
    for forbidden in ("unit_price", "delivery_charge", "discount", "paid_now", "created_by"):
        assert forbidden not in payload
    assert "unit_price" not in str(payload) and "300" not in str(payload)

    # Delivery role cannot use any internal endpoint.
    for path in ("home/", "customers/", "products/", "documents/", "payments/", "audit/", "approvals/"):
        assert one_client.get(f"/api/ledger/{path}").status_code == 403, path

    # Another person's delivery cannot be viewed or marked.
    assert one_client.post(f"/api/ledger/deliveries/{other.pk}/delivered/").status_code == 404
    other.refresh_from_db()
    assert other.status == SalesOrder.Status.OUT_FOR_DELIVERY
    done = one_client.post(f"/api/ledger/deliveries/{own.pk}/delivered/")
    assert done.status_code == 200, done.content
    assert done.json()["status"] == "delivered" and done.json()["delivered_at"] is not None
    own.refresh_from_db()
    assert own.status == SalesOrder.Status.DELIVERED and own.delivery_confirmed_by == SalesOrder.ConfirmedBy.COMPANY
    audit = services.AuditLog.objects.filter(action="delivered", entity="sales_order", entity_id=str(own.pk)).latest(
        "id"
    )
    assert audit.role == "delivery" and audit.after["status"] == "delivered"
    assert one_client.post(f"/api/ledger/deliveries/{own.pk}/delivered/").status_code == 400

    # Staff sees only deliveries assigned to them; owner sees all.
    assert [r["id"] for r in staff_client.get("/api/ledger/deliveries/").json()] == [staff_assigned.pk]
    assert staff_client.post(f"/api/ledger/deliveries/{own.pk}/delivered/").status_code == 404
    assert {r["id"] for r in owner_client.get("/api/ledger/deliveries/").json()} == {
        own.pk,
        other.pk,
        staff_assigned.pk,
    }


def test_customer_is_scoped_to_own_profile_and_own_records_only(owner, owner_client, paper):
    customer_a, login_a, client_a = customer_account("scope-a09@example.com", "Scope Customer A")
    customer_b, _, _ = customer_account("scope-b09@example.com", "Scope Customer B")
    user_a = customer_a.account_user
    user_b = customer_b.account_user
    assert list(UserRole.objects.filter(user=user_a).values_list("role__name", flat=True)) == ["customer"]
    assert login_a["permissions"] == ["portal.self"]

    own = client_a.get("/api/ledger/portal/me/")
    assert own.status_code == 200 and own.json()["email"] == "scope-a09@example.com"
    assert own.json()["name"] == "Scope Customer A"
    assert "credit_limit" not in own.json() and "balance" not in own.json()
    # No customer id parameter exists to reach another customer.
    assert client_a.get(f"/api/ledger/portal/me/?customer_id={customer_b.pk}").json()["id"] == customer_a.pk
    for path in (
        "home/",
        "customers/",
        "documents/",
        "payments/",
        "products/",
        "deliveries/",
        "stock-events/",
        "audit/",
        "reports/money/",
    ):
        assert client_a.get(f"/api/ledger/{path}").status_code == 403, path
    assert owner_client.get("/api/ledger/portal/me/").status_code == 403

    invoice_a = services.record_sale(owner, customer_a, [item(paper, 1)]).invoice
    invoice_b = services.record_sale(owner, customer_b, [item(paper, 1)]).invoice
    order_a = SalesOrder.objects.create(number="ESI-ORD-2026-0011", customer=customer_a, requested_date=date.today())
    order_b = SalesOrder.objects.create(number="ESI-ORD-2026-0012", customer=customer_b, requested_date=date.today())
    return_a = ReturnCase.objects.create(
        number="ESI-RET-2026-0011", invoice=invoice_a, customer=customer_a, delivered_at=timezone.now(), reason="A"
    )
    return_b = ReturnCase.objects.create(
        number="ESI-RET-2026-0012", invoice=invoice_b, customer=customer_b, delivered_at=timezone.now(), reason="B"
    )
    job_a = BrandingJob.objects.create(number="ESI-JOB-2026-0011", customer=customer_a, item_description="Shirts")
    job_b = BrandingJob.objects.create(number="ESI-JOB-2026-0012", customer=customer_b, item_description="Mugs")

    for obj_a, obj_b in (
        (customer_a, customer_b),
        (invoice_a, invoice_b),
        (order_a, order_b),
        (return_a, return_b),
        (job_a, job_b),
    ):
        assert permissions.customer_owns(user_a, obj_a) is True
        assert permissions.customer_owns(user_a, obj_b) is False
        assert permissions.customer_owns(user_b, obj_b) is True
    assert permissions.customer_owns(user_a, paper) is False
    assert permissions.customer_owns(user_b, None) is False
