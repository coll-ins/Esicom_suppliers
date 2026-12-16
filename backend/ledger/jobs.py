"""Daily and scheduled jobs. They run automatically on API requests (see middleware.py);
a free scheduled ping (.github/workflows/daily-ping.yml) makes sure requests happen.
`python manage.py run_daily_jobs` runs them by hand.

Due-date reminders run once per day. Scheduled reports follow G-20 in Africa/Nairobi:
daily at 20:00, weekly on Sunday at 20:00, monthly on the 1st at 08:00. Refund-due
reminders run once per pending cancellation per day.
"""

import hashlib
import logging
import threading
import time as _time
from datetime import datetime, timedelta
from datetime import time as dt_time

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import money
from .models import JobRun, ReminderSent

logger = logging.getLogger(__name__)
_lock = threading.Lock()
_started_for = {"day": None}  # this process already started today's daily run
_scheduled_lock = threading.Lock()
_scheduled_last_check = {"at": 0.0}


def send_due_reminders(today) -> dict:
    """For each unpaid invoice, send the latest reminder whose date has come.

    Earlier reminders that were missed (server asleep) are marked skipped, never sent late:
    a "due in 3 days" email after the due date would be wrong.
    """
    from .emails import send_reminder
    from .services import invoices_with_balance

    order = ["before_3", "due", "after_7"]
    sent = skipped = 0
    invoices = (
        invoices_with_balance()
        .filter(void=False, bal__gt=0, due_on__isnull=False, due_on__gte=today - timedelta(days=7))
        .select_related("customer")
    )
    for inv in invoices:
        dates = money.reminder_dates(inv.due_on)
        done = set(inv.reminders.values_list("kind", flat=True))
        reached = [k for k in order if dates[k] <= today and k not in done]
        if not reached:
            continue
        latest = reached[-1]
        for k in reached[:-1]:
            ReminderSent.objects.get_or_create(invoice=inv, kind=k, defaults={"skipped": True})
            skipped += 1
        # Only a reminder for its own day is sent; anything older is recorded as skipped.
        if dates[latest] != today or not inv.customer.email:
            ReminderSent.objects.get_or_create(invoice=inv, kind=latest, defaults={"skipped": True})
            skipped += 1
            continue
        try:
            with transaction.atomic():
                ReminderSent.objects.create(invoice=inv, kind=latest)
        except IntegrityError:
            continue  # another worker sent it
        if send_reminder(inv, latest, inv.bal):
            sent += 1
        else:
            ReminderSent.objects.filter(invoice=inv, kind=latest).update(skipped=True)
    return {"sent": sent, "skipped": skipped}


def run_daily_jobs(today, *, force=False) -> dict | None:
    """Runs once per day. Returns None if today's run already happened.

    The day is marked done only after the run finishes, so a run killed halfway (server
    asleep, redeploy) is retried. ReminderSent rows stop any email going out twice.
    """
    if not force and JobRun.objects.filter(name="daily", day=today).exists():
        return None
    result = send_due_reminders(today)
    try:
        with transaction.atomic():
            JobRun.objects.create(name="daily", day=today)
    except IntegrityError:
        pass  # another worker finished first
    logger.info("Daily jobs for %s: %s", today, result)
    return result


def run_daily_jobs_in_background(today) -> None:
    if _started_for["day"] == today:
        return
    if JobRun.objects.filter(name="daily", day=today).exists():
        _started_for["day"] = today
        return
    if not _lock.acquire(blocking=False):
        return
    _started_for["day"] = today

    def work():
        try:
            run_daily_jobs(today)
        except Exception:
            logger.exception("Daily jobs failed")
        finally:
            from django.db import connection

            connection.close()
            _lock.release()

    threading.Thread(target=work, daemon=True).start()


def _local_time(now=None) -> datetime:
    if now is None:
        return timezone.localtime()
    if timezone.is_naive(now):
        now = timezone.make_aware(now, timezone.get_current_timezone())
    return timezone.localtime(now)


def scheduled_report_targets(now=None) -> list[dict]:
    """Report periods due for the most recent G-20 schedule at or before ``now``."""
    local = _local_time(now)
    today = local.date()
    current_time = local.time()
    # Daily at 20:00; the report covers that calendar day.
    daily_day = today if current_time >= dt_time(20, 0) else today - timedelta(days=1)
    # Weekly on Sunday at 20:00; the report covers the Sunday-Saturday week that ended.
    days_since_sunday = (today.weekday() + 1) % 7
    last_sunday = today - timedelta(days=days_since_sunday)
    if days_since_sunday == 0 and current_time < dt_time(20, 0):
        last_sunday -= timedelta(days=7)
    weekly_start = last_sunday - timedelta(days=7)
    # Monthly on the 1st at 08:00; the report covers the month before that 1st.
    first_this_month = today.replace(day=1)
    if today.day == 1 and current_time < dt_time(8, 0):
        schedule_first = (first_this_month - timedelta(days=1)).replace(day=1)
    else:
        schedule_first = first_this_month
    monthly_period = (schedule_first - timedelta(days=1)).strftime("%Y-%m")
    return [
        {"kind": "daily", "period": daily_day.isoformat(), "email": False},
        {"kind": "weekly", "period": weekly_start.isoformat(), "email": True},
        {"kind": "monthly", "period": monthly_period, "email": True},
    ]


def _owner_user():
    from django.contrib.auth import get_user_model

    return (
        get_user_model()
        .objects.filter(is_active=True, ledger_profile__role="owner")
        .order_by("pk")
        .first()
    )


def _alert_job_failure(job: str, period: str, exc: Exception, now=None) -> None:
    from . import emails

    local_day = _local_time(now).date().isoformat()
    digest = hashlib.sha256(f"{job}:{period}:{local_day}".encode()).hexdigest()
    key = f"ledger-job-failure:{digest}"
    try:
        first = cache.add(key, 1, 6 * 3600)
    except Exception:  # noqa: BLE001  cache failure must not hide the job result
        first = True
    if first:
        emails.send_job_failure_alert(job, period, str(exc))


def run_scheduled_reports(now=None) -> dict:
    """Generate and email report runs that are due and not yet saved/sent."""
    from . import emails, reports
    from .blueprint_models import ReportRun

    now = now or timezone.now()
    summary = {"generated": [], "emailed": [], "failed": []}
    for target in scheduled_report_targets(now):
        kind = target["kind"]
        period = target["period"]
        label = f"{kind}:{period}"
        try:
            run = ReportRun.objects.filter(
                kind=kind, period=period, corrected_of__isnull=True
            ).first()
            generated = False
            if run is None:
                user = _owner_user()
                try:
                    if kind == ReportRun.Kind.DAILY:
                        run = reports.generate_daily_report(user, period)
                    elif kind == ReportRun.Kind.WEEKLY:
                        run = reports.generate_weekly_report(user, period)
                    else:
                        run = reports.generate_monthly_report(user, period)
                    generated = True
                except Exception:
                    run = ReportRun.objects.filter(
                        kind=kind, period=period, corrected_of__isnull=True
                    ).first()
                    if run is None:
                        raise
            emailed = False
            if target["email"]:
                with transaction.atomic():
                    run = ReportRun.objects.select_for_update().get(pk=run.pk)
                    if run.emailed_at is None:
                        if not emails.send_report_ready(run):
                            raise RuntimeError("The report email could not be sent.")
                        run.emailed_at = timezone.now()
                        run.save(update_fields=["emailed_at"])
                        emailed = True
            if generated:
                summary["generated"].append(label)
            if emailed:
                summary["emailed"].append(label)
        except Exception as exc:  # noqa: BLE001  one failed report must not block the others
            logger.exception("Scheduled %s report for %s failed", kind, period)
            summary["failed"].append(label)
            _alert_job_failure(f"{kind} report", period, exc, now)
    return summary


def send_refund_due_reminders(now=None) -> dict:
    """Email the owner once per day for each cancelled paid order with a pending refund."""
    from . import emails
    from .blueprint_models import OrderCancellation

    now = now or timezone.now()
    if timezone.is_naive(now):
        now = timezone.make_aware(now, timezone.get_current_timezone())
    local_day = timezone.localtime(now).date()
    sent = already = failed = 0
    pending = OrderCancellation.objects.filter(
        refund_status=OrderCancellation.RefundStatus.PENDING
    ).select_related("order")
    for cancellation in pending:
        marker = f"refund-due:{cancellation.pk}"
        if JobRun.objects.filter(name=marker, day=local_day).exists():
            already += 1
            continue
        deadline = cancellation.cancelled_at + timedelta(hours=24)
        order = cancellation.order
        if emails.send_refund_due(order, order.paid_now or 0, due_by=deadline, now=now):
            try:
                with transaction.atomic():
                    JobRun.objects.create(name=marker, day=local_day)
            except IntegrityError:
                pass  # another worker sent today's reminder
            sent += 1
        else:
            failed += 1
            logger.error("Refund due reminder for %s could not be sent", order.number)
    return {"sent": sent, "already": already, "failed": failed}


def run_scheduled_jobs(now=None) -> dict:
    """Run time-based report schedules and refund-due reminders."""
    now = now or timezone.now()
    return {
        "reports": run_scheduled_reports(now),
        "refunds": send_refund_due_reminders(now),
    }


def run_scheduled_jobs_in_background(now=None) -> None:
    """Check scheduled jobs on an API request, at most once every 30 seconds."""
    current = _time.monotonic()
    if current - _scheduled_last_check["at"] < 30:
        return
    if not _scheduled_lock.acquire(blocking=False):
        return
    _scheduled_last_check["at"] = current
    run_at = now or timezone.now()

    def work():
        try:
            run_scheduled_jobs(run_at)
        except Exception:
            logger.exception("Scheduled jobs failed")
        finally:
            from django.db import connection

            connection.close()
            _scheduled_lock.release()

    threading.Thread(target=work, daemon=True).start()
