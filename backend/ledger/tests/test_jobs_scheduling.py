"""Focused tests for scheduled report emails and refund-due reminders (G-20, Step 32)."""

from datetime import datetime, timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.utils import timezone

from ledger import jobs, reports, services
from ledger.blueprint_models import AccountingPeriod, OrderCancellation, ReportRun
from ledger.models import Role

from .conftest import item, make_user

pytestmark = pytest.mark.django_db


def local_at(year, month, day, hour, minute=0):
    return timezone.make_aware(
        datetime(year, month, day, hour, minute), timezone.get_current_timezone()
    )


def targets(now):
    return {t["kind"]: t for t in jobs.scheduled_report_targets(now)}


def test_scheduled_report_targets_follow_nairobi_times():
    before_daily = targets(local_at(2026, 12, 17, 19, 59))
    at_daily = targets(local_at(2026, 12, 17, 20, 0))
    assert before_daily["daily"]["period"] == "2026-12-16"
    assert at_daily["daily"]["period"] == "2026-12-17"
    assert before_daily["weekly"]["period"] == "2026-12-06"
    assert before_daily["monthly"]["period"] == "2026-11"

    # 2026-12-20 is a Sunday. The report covers the Sunday-Saturday week that ended.
    before_weekly = targets(local_at(2026, 12, 20, 19, 59))
    at_weekly = targets(local_at(2026, 12, 20, 20, 0))
    assert before_weekly["weekly"]["period"] == "2026-12-06"
    assert at_weekly["weekly"]["period"] == "2026-12-13"

    before_monthly = targets(local_at(2026, 12, 1, 7, 59))
    at_monthly = targets(local_at(2026, 12, 1, 8, 0))
    assert before_monthly["monthly"]["period"] == "2026-10"
    assert at_monthly["monthly"]["period"] == "2026-11"


def test_scheduled_reports_generate_and_email_owner_only(owner, customer, paper):
    admin = make_user("admin2@example.com", Role.ADMIN)
    staff = make_user("staff2@example.com", Role.STAFF)
    now = local_at(2026, 12, 17, 10, 0)

    result = jobs.run_scheduled_jobs(now)

    assert set(result["reports"]["generated"]) == {
        "daily:2026-12-16",
        "weekly:2026-12-06",
        "monthly:2026-11",
    }
    assert set(result["reports"]["emailed"]) == {"weekly:2026-12-06", "monthly:2026-11"}
    daily = ReportRun.objects.get(kind="daily", period="2026-12-16")
    weekly = ReportRun.objects.get(kind="weekly", period="2026-12-06")
    monthly = ReportRun.objects.get(kind="monthly", period="2026-11")
    assert daily.emailed_at is None
    assert weekly.emailed_at is not None and monthly.emailed_at is not None
    assert AccountingPeriod.objects.get(month="2026-11").status == AccountingPeriod.Status.LOCKED

    assert len(mail.outbox) == 2
    assert all(msg.to == [owner.email] for msg in mail.outbox)
    assert owner.email not in {admin.email, staff.email}
    attachments = {msg.attachments[0][0] for msg in mail.outbox}
    assert attachments == {"weekly-2026-12-06.csv", "monthly-2026-11.csv"}

    again = jobs.run_scheduled_jobs(now)
    assert again["reports"]["generated"] == []
    assert again["reports"]["emailed"] == []
    assert len(mail.outbox) == 2
    assert ReportRun.objects.count() == 3


def test_scheduled_report_failure_alerts_owner(owner, monkeypatch):
    cache.clear()

    def fail_daily(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr("ledger.reports.generate_daily_report", fail_daily)
    now = local_at(2026, 12, 17, 10, 0)
    result = jobs.run_scheduled_jobs(now)

    assert "daily:2026-12-16" in result["reports"]["failed"]
    alerts = [msg for msg in mail.outbox if "scheduled job failed" in msg.subject]
    assert len(alerts) == 1
    assert alerts[0].to == [owner.email]
    assert "daily report" in alerts[0].subject
    assert "disk full" in alerts[0].body


def test_refund_due_reminders_alert_owner_once_per_day_until_paid(
    owner, customer, paper, monkeypatch
):
    make_user("admin2@example.com", Role.ADMIN)
    make_user("staff2@example.com", Role.STAFF)
    order = services.place_portal_order(
        owner, customer, [item(paper, 1)], paid_now=paper.price, payment_method="mpesa"
    )
    services.cancel_order(owner, order, reason="Customer cancelled")
    cancellation = OrderCancellation.objects.get(order=order)
    assert cancellation.refund_status == OrderCancellation.RefundStatus.PENDING
    due = reports.owner_dashboard()["refund_due"][0]
    assert due["id"] == cancellation.pk
    assert due["due_by"] == cancellation.cancelled_at + timedelta(hours=24)
    now = timezone.now()

    def no_reports(now=None):
        return {"generated": [], "emailed": [], "failed": []}

    monkeypatch.setattr(jobs, "run_scheduled_reports", no_reports)
    first = jobs.run_scheduled_jobs(now)
    assert first["refunds"]["sent"] == 1
    assert len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.to == [owner.email]
    assert order.number in msg.subject and order.number in msg.body
    assert "24-hour refund deadline" in msg.body

    second = jobs.run_scheduled_jobs(now)
    assert second["refunds"] == {"sent": 0, "already": 1, "failed": 0}
    assert len(mail.outbox) == 1

    later = now + timedelta(days=1)
    third = jobs.run_scheduled_jobs(later)
    assert third["refunds"]["sent"] == 1
    assert len(mail.outbox) == 2
    assert "has passed" in mail.outbox[-1].body

    services.record_refund(
        owner, order, method="cash", reference="REF-REMINDER-1", amount=paper.price
    )
    after_paid = jobs.run_scheduled_jobs(later + timedelta(days=1))
    assert after_paid["refunds"]["sent"] == 0
    assert len(mail.outbox) == 2
