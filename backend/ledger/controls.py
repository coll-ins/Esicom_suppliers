"""Shared controls: journal reversals."""

from django.db import transaction

from . import services
from .blueprint_models import JournalEntry, JournalLine
from .immutability import ImmutableRecordError


@transaction.atomic
def reverse_journal(original: JournalEntry, user, reason: str) -> JournalEntry:
    """Create a reversal entry that links to the original. The original stays unchanged."""
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValueError("Give a reason for the reversal (at least 3 characters).")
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
