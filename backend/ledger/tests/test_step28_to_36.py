"""Focused tests for Blueprint steps 28-36: deposits, returns, refunds, branding and expenses."""

from datetime import timedelta

import pytest
from django.utils import timezone

from ledger import services
from ledger.blueprint_models import (
    Account,
    BrandingJob,
    JournalEntry,
    OrderCancellation,
    Purchase,
    PurchaseLine,
    ReturnLine,
    Supplier,
    SupplierIssue,
)
from ledger.models import Customer, Role

from .conftest import item, make_user

pytestmark = pytest.mark.django_db


def _debits(entry):
    return sum(ln.debit for ln in entry.lines.all())


def _account_totals(entry):
    return {(ln.account.code, ln.debit, ln.credit) for ln in entry.lines.all()}


# ---------- Step 28: deposits and pre-delivery cancellation ----------


def test_pre_delivery_money_is_customer_deposit_not_sales(owner, paper):
    customer = Customer.objects.create(name="Deposit Co", email="dep@example.com")
    order = services.place_portal_order(
        owner, customer, [item(paper, 2)], paid_now=paper.price * 2, payment_method="mpesa"
    )
    entry = JournalEntry.objects.get(source_type="deposit", source_id=order.number)
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in entry.lines.all()}
    assert codes["1010"] == (paper.price * 2, 0)
    assert codes["2100"] == (0, paper.price * 2)
    assert "4000" not in codes
    assert not JournalEntry.objects.filter(source_type="sale").exists()


@pytest.mark.parametrize("method,account", [("cash", "1000"), ("mpesa", "1010"), ("bank", "1020")])
def test_deposit_method_maps_to_the_right_cash_account(owner, paper, method, account):
    customer = Customer.objects.create(name=f"Deposit {method}", email=f"dep-{method}@example.com")
    order = services.place_portal_order(
        owner, customer, [item(paper, 1)], paid_now=paper.price, payment_method=method
    )
    entry = JournalEntry.objects.get(source_type="deposit", source_id=order.number)
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in entry.lines.all()}
    assert codes[account] == (paper.price, 0)
    assert codes["2100"] == (0, paper.price)
    with pytest.raises(services.LedgerError):
        services.place_portal_order(owner, customer, [item(paper, 1)], paid_now=paper.price, payment_method="cheque")


def test_unpaid_cancellation_creates_no_journal(owner, paper):
    customer = Customer.objects.create(name="Cancel Co", email="cancel@example.com")
    order = services.place_portal_order(owner, customer, [item(paper, 1)])
    before = JournalEntry.objects.count()
    cancelled = services.cancel_order(owner, order, reason="Customer changed mind")
    assert cancelled.status == "cancelled"
    assert OrderCancellation.objects.get(order=order).refund_status == OrderCancellation.RefundStatus.NONE
    assert JournalEntry.objects.count() == before
    with pytest.raises(services.LedgerError):
        services.cancel_order(owner, order)


def test_paid_cancellation_sets_refund_pending_and_refund_posts_once(owner, paper):
    customer = Customer.objects.create(name="Refund Co", email="refund@example.com")
    paid = paper.price
    order = services.place_portal_order(owner, customer, [item(paper, 1)], paid_now=paid)
    services.cancel_order(owner, order, reason="Out of time")
    cancellation = OrderCancellation.objects.get(order=order)
    assert cancellation.refund_status == OrderCancellation.RefundStatus.PENDING
    services.record_refund(owner, order, method="cash", reference="REF-1", amount=paid)
    cancellation.refresh_from_db()
    assert cancellation.refund_status == OrderCancellation.RefundStatus.PAID
    entry = JournalEntry.objects.get(source_type="refund", source_id=order.number)
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in entry.lines.all()}
    assert codes["2100"] == (paid, 0)
    assert codes["1000"] == (0, paid)
    # Same reference retry is idempotent: no second journal or crash.
    services.record_refund(owner, order, method="cash", reference="REF-1", amount=paid)
    assert JournalEntry.objects.filter(source_type="refund", source_id=order.number).count() == 1
    with pytest.raises(services.LedgerError):
        services.record_refund(owner, order, method="cash", reference="REF-2", amount=paid)


def test_refund_requires_owner_permission(staff, owner, paper):
    customer = Customer.objects.create(name="Perm Co", email="perm@example.com")
    order = services.place_portal_order(owner, customer, [item(paper, 1)], paid_now=paper.price)
    services.cancel_order(owner, order, reason="Test")
    admin = make_user("refund-admin@example.com", Role.ADMIN)
    with pytest.raises(services.LedgerError):
        services.record_refund(staff, order, method="cash", reference="X", amount=paper.price)
    # G-10: refund approval is owner-only; admin is denied.
    with pytest.raises(services.LedgerError):
        services.record_refund(admin, order, method="cash", reference="X", amount=paper.price)


def test_refund_flow_audit_matches_the_recorded_refund(owner_client, owner, paper):
    customer = Customer.objects.create(name="Audit Refund Co", email="auditrefund@example.com")
    order = services.place_portal_order(
        owner, customer, [item(paper, 1)], paid_now=paper.price, payment_method="mpesa"
    )
    cancel = owner_client.post(
        f"/api/ledger/orders/{order.pk}/cancel/",
        {"reason": "Customer cancelled"},
        content_type="application/json",
    )
    assert cancel.status_code == 200, cancel.content
    cancellation = OrderCancellation.objects.get(order=order)
    assert cancellation.refund_status == OrderCancellation.RefundStatus.PENDING
    refund = owner_client.post(
        f"/api/ledger/cancellations/{cancellation.pk}/refund/",
        {"method": "mpesa", "reference": "REF-AUDIT-1", "amount": paper.price},
        content_type="application/json",
    )
    assert refund.status_code == 200, refund.content
    assert refund.json()["refund_status"] == OrderCancellation.RefundStatus.PAID
    event = services.AuditLog.objects.filter(
        action="refund", entity="order_cancellation", entity_id=str(cancellation.pk)
    ).get()
    assert event.before == {"refund_status": "pending"}
    assert event.after == {
        "refund_status": "paid",
        "amount": paper.price,
        "method": "mpesa",
        "reference": "REF-AUDIT-1",
    }
    entry = JournalEntry.objects.get(source_type="refund", source_id=order.number)
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in entry.lines.all()}
    assert codes["2100"] == (paper.price, 0)
    assert codes["1010"] == (0, paper.price)


# ---------- Steps 29-30: return window, inspection, supplier issue ----------


def _sold(owner, customer, paper, qty=2):
    return services.record_sale(owner, customer, [item(paper, qty)]).invoice


def test_return_window_boundary_and_validation(owner, customer, paper):
    invoice = _sold(owner, customer, paper, 2)
    now = timezone.now()
    case = services.create_return_case(
        owner,
        invoice,
        delivered_at=now - timedelta(days=3),
        items=[{"product": paper.pk, "qty": 1}],
        reason="Damaged",
        reported_at=now,
    )
    assert case.lines.count() == 1
    with pytest.raises(services.LedgerError):
        services.create_return_case(
            owner,
            invoice,
            delivered_at=now - timedelta(days=3, seconds=1),
            items=[{"product": paper.pk, "qty": 1}],
            reason="Late",
            reported_at=now,
        )
    # Over quantity and duplicate quantities are rejected.
    with pytest.raises(services.LedgerError):
        services.create_return_case(
            owner, invoice, delivered_at=now, items=[{"product": paper.pk, "qty": 2}], reason="Too many"
        )
    # Wrong customer association is rejected.
    other = Customer.objects.create(name="Other Co", email="other@example.com")
    with pytest.raises(services.LedgerError):
        services.create_return_case(
            owner, invoice, customer=other, delivered_at=now, items=[{"product": paper.pk, "qty": 1}], reason="x"
        )
    # Returned stock stays in inspection and is not sellable.
    assert services.stock_balance(paper) == 18  # 20 opened - 2 sold, unchanged


def test_passed_inspection_restocks_original_layer_and_faulty_writes_off(owner, staff, customer, paper):
    supplier = Supplier.objects.create(name="Layer Supplier")
    purchase = Purchase.objects.create(
        number="ESI-PUR-2026-9001", supplier=supplier, payment_method="cash", occurred_at=timezone.now(), total=1000
    )
    PurchaseLine.objects.create(
        purchase=purchase, product=paper, quantity=10, unit_cost=paper.cost_price, line_total=1000
    )
    invoice = _sold(owner, customer, paper, 2)
    case = services.create_return_case(
        owner,
        invoice,
        delivered_at=timezone.now(),
        items=[{"product": paper.pk, "qty": 1}, {"product": paper.pk, "qty": 1}],
        reason="Check",
    )
    line_a, line_b = list(case.lines.all())
    stock_before = services.stock_balance(paper)
    assert stock_before == 18

    passed = services.inspect_return_line(staff, line_a, "passed", "company_fault", "Fine")
    assert passed.outcome == "passed"
    assert services.stock_balance(paper) == stock_before + 1
    layer = ReturnLine.objects.get(pk=line_a.pk).original_layer
    assert layer is not None and layer.unit_cost == paper.cost_price

    faulty = services.inspect_return_line(staff, line_b, "faulty", "manufacturing_defect", "Torn")
    assert faulty.outcome == "faulty"
    assert services.stock_balance(paper) == stock_before + 1  # faulty not sellable
    entry = JournalEntry.objects.get(source_type="return_writeoff", source_id=str(line_b.pk))
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in entry.lines.all()}
    assert codes["5100"] == (paper.cost_price, 0)
    assert codes["1200"] == (0, paper.cost_price)
    issue = SupplierIssue.objects.get(inspection=faulty)
    assert issue.supplier == supplier and issue.product == paper


# ---------- Steps 33-35: branding ----------


def test_branding_design_versions_and_price_lock(owner, staff, customer):
    job = services.create_branding_job(
        owner, customer, "Branded diaries", agreed_price=5000, deposit=1000, deposit_required=True
    )
    assert BrandingJob.objects.filter(pk=job.pk).exists()
    entry = JournalEntry.objects.get(source_type="branding_deposit", source_id=job.number)
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in entry.lines.all()}
    assert codes["1000"] == (1000, 0)
    assert codes["2100"] == (0, 1000)
    mpesa_job = services.create_branding_job(
        owner, customer, "Branded mugs", agreed_price=2000, deposit=300, payment_method="mpesa"
    )
    mpesa_entry = JournalEntry.objects.get(source_type="branding_deposit", source_id=mpesa_job.number)
    mpesa_codes = {ln.account.code: (ln.debit, ln.credit) for ln in mpesa_entry.lines.all()}
    assert mpesa_codes["1010"] == (300, 0) and mpesa_codes["2100"] == (0, 300)

    v1 = services.submit_design_version(owner, job, "Front logo", "Back contact", design_text="Logo text")
    assert v1.version_number == 1
    v2 = services.submit_design_version(owner, job, "Front logo 2", "Back contact 2", design_text="New text")
    assert v2.version_number == 2
    with pytest.raises(services.LedgerError):
        services.submit_design_version(owner, job, "Front", "Back")  # no logo and no text
    with pytest.raises(services.LedgerError):
        services.submit_design_version(owner, job, "Front", "")  # front/back required

    services.update_branding_price(owner, job, agreed_price=5500)
    services.approve_design_version(owner, v2)
    job.refresh_from_db()
    assert job.approved_design_version_id == v2.pk
    assert job.locked_at is not None
    with pytest.raises(services.LedgerError):
        services.update_branding_price(owner, job, agreed_price=100)
    with pytest.raises(services.LedgerError):
        services.submit_design_version(owner, job, "Front", "Back", design_text="x")

    meeting = services.record_job_meeting(
        owner, job, timezone.now(), "Owner, Customer", agreed="Logo approved", visibility="internal"
    )
    assert meeting.visibility == "internal"
    with pytest.raises(services.LedgerError):
        services.record_job_cost(staff, job, "printer_charge", 200)  # staff cannot see/record cost


def test_branding_production_wip_and_delivery(owner, customer, paper):
    job = services.create_branding_job(owner, customer, "Branded shirts", agreed_price=4000, deposit=500)
    v = services.submit_design_version(owner, job, "Front", "Back", design_text="Shirt")
    services.approve_design_version(owner, v)
    services.record_job_cost(owner, job, "printer_charge", 1200, reference="PRN-1")
    wip_entry = JournalEntry.objects.get(source_type="job_cost")
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in wip_entry.lines.all()}
    assert codes["1250"] == (1200, 0) and codes["1000"] == (0, 1200)

    stock_before = services.stock_balance(paper)
    services.start_branding_production(owner, job, items=[(paper, 2)])
    assert services.stock_balance(paper) == stock_before - 2
    wip_total = sum(c.amount for c in job.costs.all())
    assert wip_total == 1200 + 2 * paper.cost_price

    services.deliver_branding_job(owner, job)
    entry = JournalEntry.objects.get(source_type="branding_sale", source_id=job.number)
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in entry.lines.all()}
    assert codes["2100"] == (500, 0)
    assert codes["1100"] == (3500, 0)
    assert codes["4000"] == (0, 4000)
    assert codes["5000"] == (wip_total, 0)
    assert codes["1250"] == (0, wip_total)
    assert _debits(entry) == sum(ln.credit for ln in entry.lines.all())
    with pytest.raises(services.LedgerError):
        services.deliver_branding_job(owner, job)


def test_branding_cancellation_posts_kept_amount_and_clears_wip(owner, customer):
    job = services.create_branding_job(owner, customer, "Banners", agreed_price=3000)
    v = services.submit_design_version(owner, job, "Front", "Back", design_text="Banner")
    services.approve_design_version(owner, v)
    services.record_job_cost(owner, job, "printer_charge", 800)
    services.start_branding_production(owner, job)
    services.cancel_branding_job(owner, job, reason="Owner decision", amount_charged=1000)
    job.refresh_from_db()
    assert job.internal_status == BrandingJob.InternalStatus.CANCELLED
    entry = JournalEntry.objects.get(source_type="branding_cancel", source_id=job.number)
    codes = {ln.account.code: (ln.debit, ln.credit) for ln in entry.lines.all()}
    assert codes["4000"] == (0, 1000)
    assert codes["5000"] == (800, 0)


# ---------- Step 36: expenses ----------


def test_expense_permissions_validation_and_journal(owner, staff):
    rent = Account.objects.get(code="6000")
    with pytest.raises(services.LedgerError):
        services.record_expense(staff, category="Rent", account=rent, amount=1000)
    with pytest.raises(services.LedgerError):
        services.record_expense(owner, category="Rent", account=rent, amount=0)
    cash_account = Account.objects.get(code="1000")
    with pytest.raises(services.LedgerError):
        services.record_expense(owner, category="Bad", account=cash_account, amount=100)
    expense = services.record_expense(
        owner, category="Rent", account="6000", amount=15000, method="mpesa", reference="QWE123"
    )
    entry = JournalEntry.objects.get(source_type="expense", source_id=str(expense.pk))
    codes = set(_account_totals(entry))
    assert ("6000", 15000, 0) in codes
    assert ("1010", 0, 15000) in codes
    assert expense.created_by_id == owner.pk
