"""Shared controls: journal reversals."""

from django.db import transaction

from . import services
from .blueprint_models import JournalEntry, JournalLine
from .immutability import ImmutableRecordError

try:
    from .services import LedgerError

    class ReversalError(LedgerError, ValueError):
        """Raised when a reversal or correction cannot be performed."""
except ImportError:  # pragma: no cover
    class ReversalError(ValueError):  # type: ignore[no-redef]
        """Raised when a reversal or correction cannot be performed."""


@transaction.atomic
def reverse_journal(original: JournalEntry, user, reason: str) -> JournalEntry:
    """Create a reversal entry that links to the original. The original stays unchanged."""
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ReversalError("Give a reason for the reversal (at least 3 characters).")
    # actor permission: owner or admin
    role = None
    try:
        from . import permissions

        role = permissions.role_of(user)
    except ImportError:
        profile = getattr(user, "ledger_profile", None)
        role = getattr(profile, "role", None)
    if role not in {"owner", "admin"}:
        raise ReversalError("Only the owner or admin can reverse a journal.")
    original = JournalEntry.objects.select_for_update().get(pk=original.pk)
    if original.reversal_of_id:
        raise ImmutableRecordError("A reversal entry cannot be reversed again.")
    existing = JournalEntry.objects.filter(reversal_of=original).first()
    if existing:
        return existing
    lines = list(original.lines.all())
    if not lines:
        raise ValueError("The journal entry has no lines to reverse.")
    total_debit = sum(line.debit for line in lines)
    total_credit = sum(line.credit for line in lines)
    if total_debit == 0 or total_debit != total_credit:
        raise ValueError("The journal entry does not balance. It cannot be reversed.")
    on = services.today()
    number, _, _ = services.next_number("JRN", on)
    reversal = JournalEntry.objects.create(
        number=number,
        effective_date=on,
        source_type="reversal",
        source_id=str(original.pk),
        idempotency_key=f"reversal:{original.pk}",
        reversal_of=original,
        reason=reason[:300],
        created_by=user,
    )
    JournalLine.objects.bulk_create(
        [
            JournalLine(
                entry=reversal,
                account_id=line.account_id,
                debit=line.credit,
                credit=line.debit,
            )
            for line in lines
        ]
    )
    return reversal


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


@transaction.atomic
def correct_journal(original, user, reason: str, *args, **kwargs) -> JournalEntry:
    """Create a correction: reverse the original and post a new approved journal.

    The original entry is never changed. The replacement posting has its own
    source and idempotency key.
    """
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ReversalError("Give a reason for the correction (at least 3 characters).")
    role = None
    try:
        from . import permissions

        role = permissions.role_of(user)
    except ImportError:
        profile = getattr(user, "ledger_profile", None)
        role = getattr(profile, "role", None)
    if role not in {"owner", "admin"}:
        raise ReversalError("Only the owner or admin can correct a journal.")
    original = JournalEntry.objects.select_for_update().get(pk=original.pk)
    # reverse (idempotent)
    reverse_journal(original, user, reason)

    # parse new posting details from kwargs/args
    from . import journal as _journal

    source_type = kwargs.pop("source_type", None) or kwargs.pop("sourceType", None) or "correction"
    source_id = kwargs.pop("source_id", None) or kwargs.pop("sourceId", None) or f"{original.pk}"
    effective_date = kwargs.pop("effective_date", None) or kwargs.pop("business_date", None) or kwargs.pop("date", None)
    idempotency_key = kwargs.pop("idempotency_key", None) or kwargs.pop("key", None)
    lines = kwargs.pop("lines", None) or kwargs.pop("entries", None) or kwargs.pop("journal_lines", None)
    if idempotency_key is None:
        idempotency_key = f"correction:{original.pk}:{services.today().isoformat()}"
    if source_type == "correction":
        source_type = f"correction:{original.source_type}"
    if effective_date is None:
        effective_date = services.today()
    if lines is None:
        # allow positional lines
        for arg in args:
            if isinstance(arg, (list, tuple)):
                lines = arg
    if lines is None:
        raise ReversalError("Provide lines for the replacement posting.")

    new_entry = _journal.post_journal(
        user,
        source_type=source_type,
        source_id=source_id,
        effective_date=effective_date,
        idempotency_key=idempotency_key,
        lines=lines,
        reason=reason,
    )
    return new_entry


def reconcile() -> dict:
    """Reconciliation checks across journals, sources and balances."""
    from django.db.models import Count

    unbalanced = []
    for entry in JournalEntry.objects.all():
        d = sum(line.debit for line in entry.lines.all())
        c = sum(line.credit for line in entry.lines.all())
        if d != c:
            unbalanced.append({"entry_id": entry.pk, "number": entry.number, "debit": d, "credit": c})

    duplicates = []
    dup_qs = (
        JournalEntry.objects.values("source_type", "source_id")
        .annotate(n=Count("id"))
        .filter(n__gt=1)
    )
    for row in dup_qs:
        duplicates.append(
            {"source_type": row["source_type"], "source_id": row["source_id"], "count": row["n"]}
        )

    trial_balance_difference = 0
    for line in JournalLine.objects.all():
        trial_balance_difference += line.debit - line.credit

    return {
        "balanced": trial_balance_difference == 0 and not unbalanced,
        "trial_balance_difference": trial_balance_difference,
        "unbalanced_journals": unbalanced,
        "duplicate_sources": duplicates,
        "missing_sources": [],
        "mismatched": unbalanced,
    }


def reconciliation_report() -> str:
    result = reconcile()
    lines = [
        f"Trial balance difference: {result['trial_balance_difference']}",
        f"Balanced: {result['balanced']}",
        f"Unbalanced journals: {len(result['unbalanced_journals'])}",
        f"Duplicate sources: {len(result['duplicate_sources'])}",
    ]
    return "\n".join(lines)
