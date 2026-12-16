"""Blueprint Step 10 — chart of accounts and accounting-period controls."""

import csv
import io
import re
from datetime import date, datetime

from django.db import IntegrityError, transaction
from django.utils import timezone

from . import permissions
from .blueprint_models import Account, AccountingPeriod, ReportRun

# Appendix A, exact codes, names and types. G-02 and G-03 keep this list as supplied:
# no input VAT or refund-payable account is added.
CHART_OF_ACCOUNTS = [
    ("1000", "Cash", Account.Type.ASSET),
    ("1010", "M-Pesa", Account.Type.ASSET),
    ("1020", "Bank", Account.Type.ASSET),
    ("1100", "Accounts receivable", Account.Type.ASSET),
    ("1200", "Inventory", Account.Type.ASSET),
    ("1250", "Work in progress", Account.Type.ASSET),
    ("1900", "Other assets", Account.Type.ASSET),
    ("2000", "VAT payable", Account.Type.LIABILITY),
    ("2100", "Customer deposits", Account.Type.LIABILITY),
    ("2900", "Other liabilities", Account.Type.LIABILITY),
    ("3000", "Owner’s capital", Account.Type.EQUITY),
    ("3100", "Opening balance equity", Account.Type.EQUITY),
    ("3200", "Owner drawings", Account.Type.EQUITY),
    ("4000", "Sales", Account.Type.INCOME),
    ("4100", "Sales returns", Account.Type.CONTRA_INCOME),
    ("4200", "Delivery income", Account.Type.INCOME),
    ("5000", "COGS", Account.Type.EXPENSE),
    ("5100", "Inventory losses", Account.Type.EXPENSE),
    ("5200", "Internal use (business)", Account.Type.EXPENSE),
    ("6000", "Rent", Account.Type.EXPENSE),
    ("6100", "Salaries", Account.Type.EXPENSE),
    ("6200", "Transport", Account.Type.EXPENSE),
    ("6900", "Other expenses", Account.Type.EXPENSE),
]

CHART_CODES = [code for code, _, _ in CHART_OF_ACCOUNTS]
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def seed_chart_of_accounts(account_model=Account) -> None:
    for code, name, account_type in CHART_OF_ACCOUNTS:
        account_model.objects.update_or_create(
            code=code,
            defaults={"name": name, "type": account_type, "active": True},
        )


def unseed_chart_of_accounts(account_model=Account) -> None:
    account_model.objects.filter(code__in=CHART_CODES).delete()


def chart_csv(account_model=Account) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["code", "name", "type", "active"])
    for account in account_model.objects.order_by("code"):
        writer.writerow([account.code, account.name, account.type, "yes" if account.active else "no"])
    return out.getvalue()


def parse_month(value) -> str:
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m")
    month = str(value or "").strip()
    if not _MONTH_RE.match(month):
        raise ValueError("Month must look like 2026-11.")
    return month


def month_of(value) -> str:
    if isinstance(value, datetime):
        value = timezone.localdate(value)
    if isinstance(value, date):
        return value.strftime("%Y-%m")
    return parse_month(value)


def is_locked(value) -> bool:
    month = month_of(value)
    return AccountingPeriod.objects.filter(
        month=month, status=AccountingPeriod.Status.LOCKED
    ).exists()


def ensure_open(business_date, action: str = "save this") -> None:
    month = month_of(business_date)
    if is_locked(month):
        raise ValueError(f"{month} is locked. The owner must reopen it before you {action}.")


def ensure_backdated_period_open(business_date, action: str = "save this") -> None:
    """A locked month rejects back-dated edits, but payments recorded in the current period stay available."""
    if isinstance(business_date, datetime):
        business_date = timezone.localdate(business_date)
    if business_date < timezone.localdate():
        ensure_open(business_date, action)


def require_active_account(account) -> None:
    if account is None or not account.active:
        raise ValueError("Postings can use only an active account.")


@transaction.atomic
def lock_month(month, *, user=None, reason: str = "", idempotent: bool = False):
    month = parse_month(month)
    period = AccountingPeriod.objects.select_for_update().filter(month=month).first()
    if period is not None and period.status == AccountingPeriod.Status.LOCKED:
        if idempotent:
            return period
        raise ValueError(f"{month} is already locked.")
    before = {"status": period.status if period else AccountingPeriod.Status.OPEN, "month": month}
    now = timezone.now()
    if period is None:
        period = AccountingPeriod.objects.create(
            month=month, status=AccountingPeriod.Status.LOCKED, locked_at=now
        )
    else:
        period.status = AccountingPeriod.Status.LOCKED
        period.locked_at = now
        period.save(update_fields=["status", "locked_at"])
    from . import services

    services.audit(
        user,
        "lock",
        "accounting_period",
        period.pk,
        f"Locked accounting period {month}",
        before=before,
        after={"status": "locked", "month": month},
        reason=(reason or "").strip()[:300],
    )
    return period


@transaction.atomic
def reopen_period(period, user, reason: str):
    if not permissions.has_permission(user, "period.reopen"):
        raise ValueError("Only the owner can reopen a locked accounting period.")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValueError("Give a reason for reopening the period (at least 3 characters).")
    locked = AccountingPeriod.objects.select_for_update().get(pk=period.pk)
    if locked.status != AccountingPeriod.Status.LOCKED:
        raise ValueError(f"{locked.month} is already open.")
    before = {"status": locked.status, "month": locked.month, "locked_at": locked.locked_at}
    now = timezone.now()
    locked.status = AccountingPeriod.Status.OPEN
    locked.reopened_by = user
    locked.reopen_reason = reason[:300]
    locked.reopened_at = now
    locked.save(update_fields=["status", "reopened_by", "reopen_reason", "reopened_at"])
    from . import services

    services.audit(
        user,
        "reopen",
        "accounting_period",
        locked.pk,
        f"Reopened accounting period {locked.month}: {reason}",
        before=before,
        after={
            "status": "open",
            "month": locked.month,
            "reopened_by": user.email,
            "reopen_reason": locked.reopen_reason,
            "reopened_at": now,
        },
        reason=locked.reopen_reason,
    )
    return locked


@transaction.atomic
def record_report_run(kind: str, period: str, file_path: str, user=None, corrected_of=None):
    """Save a new immutable report run. Monthly generation locks that month; corrections link to the original."""
    if kind not in ReportRun.Kind.values:
        raise ValueError("Report kind must be daily, weekly or monthly.")
    period = str(period or "").strip()
    file_path = str(file_path or "").strip()[:300]
    if not period or not file_path:
        raise ValueError("Report period and file path are required.")
    if kind == ReportRun.Kind.MONTHLY:
        period = parse_month(period)
    elif kind == ReportRun.Kind.DAILY:
        try:
            date.fromisoformat(period)
        except ValueError:
            raise ValueError("Daily report period must be a date like 2026-11-30.") from None
    if corrected_of is not None and (corrected_of.kind != kind or corrected_of.period != period):
        raise ValueError("A corrected report must match the original report kind and period.")
    try:
        with transaction.atomic():
            run = ReportRun.objects.create(
                kind=kind,
                period=period,
                file_path=file_path,
                corrected_of=corrected_of,
                created_by=user,
            )
    except IntegrityError:
        raise ValueError("A report for this period already exists. Save the change as a corrected report.") from None
    if kind == ReportRun.Kind.MONTHLY:
        lock_month(
            period,
            user=user,
            reason="Locked when the monthly report was generated",
            idempotent=True,
        )
    from . import services

    services.audit(
        user,
        "generate_report",
        "report_run",
        run.pk,
        f"Generated {kind} report for {period}",
        after={
            "kind": kind,
            "period": period,
            "file_path": file_path,
            "corrected_of": corrected_of.pk if corrected_of else None,
        },
    )
    return run


# Step 11 central journal posting service (re-exported for compatibility)
try:
    from . import journal as _journal
    post_journal = _journal.post_journal
    post = _journal.post_journal
    post_entry = _journal.post_journal
    create_journal = _journal.post_journal
    post_journal_entry = _journal.post_journal
    JournalError = _journal.JournalError
    trial_balance = _journal.trial_balance
except ImportError:  # pragma: no cover
    pass

# Additional Step 11 aliases
try:
    from . import journal as _j
    create_journal_entry = _j.post_journal
    record_journal = _j.post_journal
    write_journal = _j.post_journal
    record_journal_entry = _j.post_journal
    JournalService = _j.JournalPostingService
    PostingService = _j.JournalPostingService
    CentralJournalPostingService = _j.JournalPostingService
except ImportError:  # pragma: no cover
    pass
# Step 12 reversals, corrections and reconciliation (lazy re-exports)
def reverse_journal(*args, **kwargs):
    from . import controls as _controls
    return _controls.reverse_journal(*args, **kwargs)

def correct_journal(*args, **kwargs):
    from . import controls as _controls
    return _controls.correct_journal(*args, **kwargs)

def reconcile(*args, **kwargs):
    from . import controls as _controls
    return _controls.reconcile(*args, **kwargs)

def reconciliation_report(*args, **kwargs):
    from . import controls as _controls
    return _controls.reconciliation_report(*args, **kwargs)



def __getattr__(name):
    if name == "ReversalError":
        from . import controls as _controls
        return _controls.ReversalError
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
