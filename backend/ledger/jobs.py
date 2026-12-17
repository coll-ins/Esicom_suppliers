"""Daily jobs. They run automatically on the first request of each day (see middleware.py);
a free scheduled ping (.github/workflows/daily-ping.yml) makes sure that request happens.
`python manage.py run_daily_jobs` runs them by hand."""

import logging
import threading

from django.db import IntegrityError, transaction

from .models import Alert, JobRun

logger = logging.getLogger(__name__)
_lock = threading.Lock()
_started_for = {"day": None}  # this process already started today's run


def send_overdue_alerts(today) -> dict:
    """Keep one owner-only dashboard/email alert for outstanding overdue invoices.

    Customer reminders are deliberately not sent; the owner contacts customers.
    """
    from .services import invoices_with_balance

    invoices = (
        invoices_with_balance()
        .filter(void=False, bal__gt=0, due_on__isnull=False, due_on__lt=today)
        .select_related("customer")
        .order_by("due_on", "number")
    )
    overdue = list(invoices)
    alert = Alert.objects.filter(kind="overdue", customer__isnull=True, resolved=False).first()
    if overdue:
        total = sum(invoice.bal for invoice in overdue)
        numbers = ", ".join(invoice.number for invoice in overdue[:20])
        suffix = f" and {len(overdue) - 20} more" if len(overdue) > 20 else ""
        message = (
            f"{len(overdue)} overdue invoice(s), KES {total:,} outstanding: {numbers}{suffix}. "
            "The owner should contact the customer(s)."
        )
        if alert:
            if alert.message != message:
                alert.message = message
                alert.save(update_fields=["message"])
        else:
            alert = Alert.objects.create(kind="overdue", message=message)
            from .emails import send_alert

            transaction.on_commit(lambda: send_alert(alert.pk))
    elif alert:
        alert.resolved = True
        alert.save(update_fields=["resolved"])
    return {"overdue": len(overdue)}


def run_daily_jobs(today, *, force=False) -> dict | None:
    """Runs once per day. Returns None if today's run already happened.

    The day is marked done only after the run finishes, so a failed run is retried.
    The overdue alert is updated in place and does not create duplicate notifications."""
    if not force and JobRun.objects.filter(name="daily", day=today).exists():
        return None
    result = send_overdue_alerts(today)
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
