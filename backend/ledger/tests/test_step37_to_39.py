"""Focused tests for Blueprint steps 37-39: reports, KRA exports and owner dashboard."""

import io
import zipfile
from datetime import date

import pytest
from django.utils import timezone

from ledger import reports, services
from ledger.blueprint_models import AccountingPeriod, Purchase, ReportRun, Supplier

from .conftest import item, logged_in

pytestmark = pytest.mark.django_db


def test_daily_report_creates_immutable_run_and_archive_file(owner, customer, paper):
    invoice = services.record_sale(owner, customer, [item(paper, 2)]).invoice
    day = timezone.localdate()
    run = reports.generate_daily_report(owner, day)
    assert run.kind == ReportRun.Kind.DAILY
    assert run.period == day.isoformat()
    path = run.file_path
    assert "reports" in path and "/week-" in path.replace("\\", "/")
    summary = reports.daily_report_summary(day)
    assert summary["invoices_count"] == 1
    assert summary["sales_total"] == invoice.total
    # Second original for the same period is rejected; a correction links to the original.
    with pytest.raises(ValueError):
        reports.generate_daily_report(owner, day)
    corrected = reports.generate_daily_report(owner, day, corrected_of=run)
    assert corrected.corrected_of_id == run.pk
    assert ReportRun.objects.get(pk=run.pk).corrected_of_id is None


def test_weekly_report_uses_sunday_to_saturday(owner, customer, paper):
    # 2026-12-13 is a Sunday.
    sunday = date(2026, 12, 13)
    summary = reports.weekly_report_summary(date(2026, 12, 16))
    assert summary["from"] == sunday.isoformat()
    assert summary["to"] == "2026-12-19"
    assert reports.weekly_period(sunday) == "2026-12-13"
    run = reports.generate_weekly_report(owner, sunday)
    assert run.kind == ReportRun.Kind.WEEKLY
    assert run.period == "2026-12-13"


def test_monthly_report_locks_month_and_keeps_original_after_correction(owner, customer, paper):
    month = timezone.localdate().strftime("%Y-%m")
    run = reports.generate_monthly_report(owner, month)
    assert run.kind == ReportRun.Kind.MONTHLY
    period = AccountingPeriod.objects.get(month=month)
    assert period.status == AccountingPeriod.Status.LOCKED
    summary = reports.monthly_report_summary(month)
    assert "receivables_outstanding" in summary and "inventory_value" in summary
    corrected = reports.generate_monthly_report(owner, month, corrected_of=run)
    assert corrected.corrected_of_id == run.pk
    assert ReportRun.objects.filter(kind="monthly", period=month, corrected_of__isnull=True).count() == 1


def test_kra_exports_reconcile_and_open_as_csv_and_xlsx(owner, customer):
    customer.kra_pin = "P051234567X"
    customer.save(update_fields=["kra_pin"])
    product = services.add_product(owner, opening_qty=10, name="KRA item", price=1160, cost_price=700)
    invoice = services.record_sale(owner, customer, [item(product, 1)]).invoice
    today = timezone.localdate()
    rows = reports.sales_export_rows(today, today)
    assert rows[0][0] == "document_type"
    row = rows[1]
    assert row[1] == invoice.number
    assert row[4] == "P051234567X"
    assert row[8] == invoice.total
    assert "".join(map(str, row)).find("P051234567X") >= 0

    csv_text = reports.kra_sales_export(today, today)
    assert invoice.number in csv_text and "customer_kra_pin" in csv_text

    xlsx = reports.kra_sales_export(today, today, "xlsx")
    assert xlsx[:2] == b"PK"
    with zipfile.ZipFile(io.BytesIO(xlsx)) as zf:
        names = zf.namelist()
        assert "xl/workbook.xml" in names and "xl/worksheets/sheet1.xml" in names
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert invoice.number in sheet

    vat_rows = reports.vat_summary_rows(today, today)
    assert len(vat_rows) >= 2
    total_vat = sum(r[4] for r in vat_rows[1:])
    assert total_vat == invoice.vat

    supplier = Supplier.objects.create(name="KRA Supplier", kra_pin="P079876543Z")
    Purchase.objects.create(
        number="ESI-PUR-2026-9002", supplier=supplier, payment_method="cash",
        occurred_at=timezone.now(), vat_amount=160, total=1160,
    )
    p_rows = reports.purchase_export_rows(today, today)
    assert p_rows[1][3] == "P079876543Z"
    assert "ESI-PUR-2026-9002" in reports.kra_purchases_export(today, today)


def test_dashboard_reconciles_to_ledger(owner, customer, paper):
    invoice = services.record_sale(owner, customer, [item(paper, 1)]).invoice
    services.record_payment(owner, customer, amount=invoice.total, method="cash", invoice_ids=[invoice.pk])
    data = reports.owner_dashboard()
    assert data["today_sales"] == invoice.total
    assert data["today_payments"]["total"] == invoice.total
    assert data["account_balances"]["cash"] == invoice.total
    assert data["customer_balances"] == 0
    assert data["overdue_count"] == 0


def test_expense_api_denies_staff_and_posts_for_owner(owner, staff):
    staff_client = logged_in(staff)
    owner_client = logged_in(owner)
    denied = staff_client.post(
        "/api/ledger/expenses/",
        {"category": "Rent", "account": "6000", "amount": 1000, "method": "cash"},
        content_type="application/json",
    )
    assert denied.status_code == 403
    ok = owner_client.post(
        "/api/ledger/expenses/",
        {
            "category": "Rent",
            "account": "6000",
            "amount": 1000,
            "method": "cash",
            "reference": "R1",
            "occurred_at": timezone.localdate().isoformat(),
        },
        content_type="application/json",
    )
    assert ok.status_code == 201, ok.content
    listed = owner_client.get("/api/ledger/expenses/")
    assert listed.status_code == 200 and len(listed.json()) == 1
    assert staff_client.get("/api/ledger/expenses/").status_code == 403


def test_report_download_for_saved_reports_and_permissions(owner, staff, customer, paper):
    from pathlib import Path

    from django.conf import settings

    reports.generate_daily_report(owner, date(2026, 12, 17))
    reports.generate_weekly_report(owner, date(2026, 12, 13))
    reports.generate_monthly_report(owner, "2026-11")
    owner_client = logged_in(owner)
    staff_client = logged_in(staff)
    filenames = set()
    for run in ReportRun.objects.all():
        resp = owner_client.get(f"/api/ledger/reports/{run.pk}/download/")
        assert resp.status_code == 200
        assert resp["Cache-Control"] == "private, no-store"
        disposition = resp["Content-Disposition"]
        assert disposition.startswith('attachment; filename="')
        filenames.add(disposition.split('filename="', 1)[1].rstrip('"'))
        assert b"metric,value" in resp.content
        assert staff_client.get(f"/api/ledger/reports/{run.pk}/download/").status_code == 403
    assert filenames == {
        "daily-2026-12-17.csv",
        "weekly-2026-12-13.csv",
        "monthly-2026-11.csv",
    }

    last = ReportRun.objects.get(kind="monthly", period="2026-11")
    saved = reports.report_file_path(last)
    assert saved is not None
    saved.unlink()
    assert owner_client.get(f"/api/ledger/reports/{last.pk}/download/").status_code == 404

    outside = ReportRun.objects.create(
        kind="daily",
        period="2026-12-16",
        file_path=(Path(settings.BASE_DIR) / "manage.py").as_posix(),
    )
    assert owner_client.get(f"/api/ledger/reports/{outside.pk}/download/").status_code == 404


def test_dashboard_and_report_api_for_owner(owner, staff):
    owner_client = logged_in(owner)
    staff_client = logged_in(staff)
    assert owner_client.get("/api/ledger/dashboard/").status_code == 200
    assert staff_client.get("/api/ledger/dashboard/").status_code == 403
    today = timezone.localdate().isoformat()
    created = owner_client.post(
        "/api/ledger/reports/generate/",
        {"kind": "daily", "period": today},
        content_type="application/json",
    )
    assert created.status_code == 201, created.content
    assert created.json()["download_url"] == f"/api/ledger/reports/{created.json()['id']}/download/"
    listed = owner_client.get("/api/ledger/reports/")
    assert listed.status_code == 200 and listed.json()[0]["download_url"] == created.json()["download_url"]
    csv_resp = owner_client.get(f"/api/ledger/kra/sales/?from={today}&to={today}&format=csv")
    assert csv_resp.status_code == 200 and b"invoice_number" in csv_resp.content
    xlsx_resp = owner_client.get(f"/api/ledger/kra/sales/?from={today}&to={today}&format=xlsx")
    assert xlsx_resp.status_code == 200 and xlsx_resp.content[:2] == b"PK"
