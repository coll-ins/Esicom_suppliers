"""Step 10 — chart of accounts and accounting-period controls."""

from datetime import date, timedelta

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from ledger import accounting, services
from ledger import blueprint_models as bm
from ledger.models import AuditLog, Customer, Payment, Product, Role

from .conftest import item, logged_in, make_user

pytestmark = pytest.mark.django_db


def post(client, url, data=None):
    return client.post(url, data or {}, content_type="application/json")


def previous_month_day(day=15):
    first_this_month = services.today().replace(day=1)
    previous = first_this_month - timedelta(days=1)
    return previous.replace(day=min(day, 28))


def test_chart_of_accounts_uses_exact_appendix_a_codes_names_and_types():
    accounts = list(bm.Account.objects.order_by("code").values_list("code", "name", "type"))
    assert accounts == accounting.CHART_OF_ACCOUNTS
    assert len(accounts) == 23
    assert len({code for code, _, _ in accounts}) == 23
    assert ("3000", "Owner’s capital", "equity") in accounts
    codes = {code for code, _, _ in accounts}
    assert "1300" not in codes  # no input VAT account (G-02)
    assert "2200" not in codes  # no refund-payable account (G-03)
    assert all(account.active for account in bm.Account.objects.all())


def test_chart_can_be_exported_and_only_owner_or_admin_can_read_it(owner_client, owner):
    admin = make_user("admin10@example.com", Role.ADMIN)
    admin_client = logged_in(admin)
    staff = make_user("staff10@example.com", Role.STAFF)
    staff_client = logged_in(staff)

    listed = owner_client.get("/api/ledger/accounts/")
    assert listed.status_code == 200
    rows = listed.json()
    assert [(r["code"], r["name"], r["type"]) for r in rows] == accounting.CHART_OF_ACCOUNTS
    assert listed.json()[0]["active"] is True

    exported = owner_client.get("/api/ledger/accounts/export/")
    assert exported.status_code == 200
    assert exported["Content-Type"].startswith("text/csv")
    body = exported.content.decode("utf-8")
    lines = body.splitlines()
    assert lines[0] == "code,name,type,active"
    assert "1000,Cash,asset,yes" in lines
    assert "3000,Owner’s capital,equity,yes" in lines
    assert len(lines) == 24

    assert admin_client.get("/api/ledger/accounts/").status_code == 200
    assert staff_client.get("/api/ledger/accounts/").status_code == 403
    assert staff_client.get("/api/ledger/accounts/export/").status_code == 403


def test_every_posting_uses_an_active_account(owner):
    entry = bm.JournalEntry.objects.create(
        number="ESI-JRN-2026-1001",
        effective_date=date(2026, 12, 15),
        source_type="test",
        source_id="active-account-test",
        idempotency_key="active-account-test",
        created_by=owner,
    )
    inactive = bm.Account.objects.get(code="6900")
    inactive.active = False
    inactive.save(update_fields=["active"])
    with pytest.raises(ValueError, match="active account"):
        bm.JournalLine.objects.create(entry=entry, account=inactive, debit=100, credit=0)
    with pytest.raises(ValueError, match="active account"):
        accounting.require_active_account(inactive)

    cash = bm.Account.objects.get(code="1000")
    line = bm.JournalLine.objects.create(entry=entry, account=cash, debit=100, credit=0)
    assert line.account_id == cash.pk


def test_viewing_a_report_does_not_lock_the_month(owner_client, owner):
    day = previous_month_day()
    month = day.strftime("%Y-%m")
    assert owner_client.get(f"/api/ledger/reports/money/?from={day}&to={day}").status_code == 200
    assert owner_client.get(f"/api/ledger/reports/sales/?from={day}&to={day}").status_code == 200
    assert owner_client.get("/api/ledger/reports/vat/").status_code == 200
    assert not accounting.is_locked(month)
    assert not bm.AccountingPeriod.objects.filter(month=month).exists()


def test_monthly_report_generation_locks_the_month_and_preserves_original_on_correction(owner):
    month = previous_month_day().strftime("%Y-%m")
    original = accounting.record_report_run("monthly", month, "reports/monthly/original.md", owner)
    period = bm.AccountingPeriod.objects.get(month=month)
    assert period.status == bm.AccountingPeriod.Status.LOCKED and period.locked_at is not None
    assert original.corrected_of_id is None
    assert AuditLog.objects.filter(action="lock", entity="accounting_period", entity_id=str(period.pk)).exists()
    assert AuditLog.objects.filter(action="generate_report", entity="report_run", entity_id=str(original.pk)).exists()

    # Generating the same original again is rejected; a correction is saved beside the original.
    with pytest.raises(ValueError, match="already exists"):
        accounting.record_report_run("monthly", month, "reports/monthly/duplicate.md", owner)
    corrected = accounting.record_report_run(
        "monthly", month, "reports/monthly/corrected.md", owner, corrected_of=original
    )
    assert corrected.pk != original.pk
    assert corrected.corrected_of_id == original.pk
    original.refresh_from_db()
    assert original.file_path == "reports/monthly/original.md"
    assert bm.ReportRun.objects.filter(kind="monthly", period=month).count() == 2
    with pytest.raises(ValueError, match="must match"):
        accounting.record_report_run("daily", "2026-12-15", "reports/wrong.md", owner, corrected_of=original)


def test_locked_month_rejects_backdated_payment_but_allows_viewing_and_current_payment(
    owner_client, owner, customer, paper
):
    locked_day = previous_month_day()
    month = locked_day.strftime("%Y-%m")
    accounting.lock_month(month, user=owner, reason="Monthly report generated")
    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice

    # Viewing the locked month stays available.
    view = owner_client.get(f"/api/ledger/reports/money/?from={locked_day}&to={locked_day}")
    assert view.status_code == 200
    assert owner_client.get("/api/ledger/documents/").status_code == 200

    # A payment back-dated into the locked month is rejected.
    blocked = post(
        owner_client,
        "/api/ledger/payments/",
        {
            "customer_id": customer.pk,
            "amount": invoice.total,
            "method": "cash",
            "received_on": str(locked_day),
            "invoice_ids": [invoice.pk],
        },
    )
    assert blocked.status_code == 400 and "locked" in blocked.json()["detail"]
    assert Payment.objects.filter(customer=customer).count() == 0

    # A payment recorded in the current period stays available and reduces the invoice.
    today = services.today()
    allowed = post(
        owner_client,
        "/api/ledger/payments/",
        {
            "customer_id": customer.pk,
            "amount": invoice.total,
            "method": "cash",
            "received_on": str(today),
            "invoice_ids": [invoice.pk],
        },
    )
    assert allowed.status_code == 201, allowed.content
    assert Payment.objects.filter(customer=customer, received_on=today).count() == 1


def test_owner_reopen_requires_reason_creates_audit_and_admin_is_denied(owner_client, owner):
    admin = make_user("adminreopen10@example.com", Role.ADMIN)
    admin_client = logged_in(admin)
    staff = make_user("staffreopen10@example.com", Role.STAFF)
    staff_client = logged_in(staff)
    month = previous_month_day().strftime("%Y-%m")
    period = accounting.lock_month(month, user=owner, reason="Monthly report generated")
    assert period.status == bm.AccountingPeriod.Status.LOCKED

    listed = owner_client.get("/api/ledger/periods/")
    assert listed.status_code == 200
    assert listed.json()[0]["month"] == month and listed.json()[0]["status"] == "locked"

    # Owner must give a reason.
    missing = post(owner_client, f"/api/ledger/periods/{period.pk}/reopen/", {})
    assert missing.status_code == 400 and "Reason" in missing.json()["detail"]

    # Admin and staff cannot reopen (G-10).
    assert post(admin_client, f"/api/ledger/periods/{period.pk}/reopen/", {"reason": "Try"}).status_code == 403
    assert post(staff_client, f"/api/ledger/periods/{period.pk}/reopen/", {"reason": "Try"}).status_code == 403
    assert post(owner_client, f"/api/ledger/periods/{month}/lock/").status_code == 400

    reopened = post(
        owner_client,
        f"/api/ledger/periods/{period.pk}/reopen/",
        {"reason": "Correct bank charges"},
    )
    assert reopened.status_code == 200, reopened.content
    period.refresh_from_db()
    assert period.status == bm.AccountingPeriod.Status.OPEN
    assert period.reopened_by == owner
    assert period.reopen_reason == "Correct bank charges"
    assert period.reopened_at is not None
    audit = AuditLog.objects.filter(action="reopen", entity="accounting_period", entity_id=str(period.pk)).latest("id")
    assert audit.user == owner and audit.role == "owner"
    assert audit.reason == "Correct bank charges"
    assert audit.before["status"] == "locked" and audit.after["status"] == "open"
    assert post(owner_client, f"/api/ledger/periods/{period.pk}/reopen/", {"reason": "Again"}).status_code == 400

    # Owner can lock again through the API; admin cannot.
    locked = post(owner_client, f"/api/ledger/periods/{month}/lock/", {"reason": "Month closed"})
    assert locked.status_code == 200 and locked.json()["status"] == "locked"
    assert post(admin_client, f"/api/ledger/periods/{month}/lock/").status_code == 403
    assert accounting.is_locked(month)


def test_backdated_payment_service_rejects_a_locked_month(owner, customer, paper):
    locked_day = previous_month_day()
    month = locked_day.strftime("%Y-%m")
    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    accounting.lock_month(month, user=owner, reason="Monthly report generated")
    with pytest.raises(services.LedgerError, match="locked"):
        services.record_payment(
            owner, customer, amount=invoice.total, method="cash", received_on=locked_day, invoice_ids=[invoice.pk]
        )
    assert not Payment.objects.filter(customer=customer).exists()


@pytest.mark.django_db(transaction=True)
def test_chart_migration_is_reversible_and_keeps_other_rows():
    before = [("ledger", "0008_step09_rbac")]
    latest = MigrationExecutor(connection).loader.graph.leaf_nodes("ledger")
    customer = Customer.objects.create(name="Step 10 customer", phone="+254700000010")
    product = Product.objects.create(name="Step 10 product", price=100)

    executor = MigrationExecutor(connection)
    executor.migrate(before)
    apps = executor.loader.project_state(before).apps
    assert apps.get_model("ledger", "Account").objects.count() == 0

    executor = MigrationExecutor(connection)
    executor.migrate(latest)
    assert bm.Account.objects.count() == 23
    assert list(bm.Account.objects.order_by("code").values_list("code", "name", "type")) == accounting.CHART_OF_ACCOUNTS
    assert Customer.objects.filter(pk=customer.pk, name="Step 10 customer").exists()
    assert Product.objects.filter(pk=product.pk, name="Step 10 product").exists()
