"""Compatibility shim for the Step 11 central journal posting service."""
from . import journal as _journal

post_journal = _journal.post_journal
post = _journal.post_journal
post_entry = _journal.post_journal
create_journal = _journal.post_journal
post_journal_entry = _journal.post_journal
create_journal_entry = _journal.post_journal
record_journal = _journal.post_journal
write_journal = _journal.post_journal
record_journal_entry = _journal.post_journal
JournalError = _journal.JournalError
trial_balance = _journal.trial_balance
JournalPostingService = _journal.JournalPostingService
CentralJournalPostingService = _journal.JournalPostingService
JournalService = _journal.JournalPostingService
PostingService = _journal.JournalPostingService
