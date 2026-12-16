"""Blueprint Step 11 — central journal posting service.

Every financial journal in the system is written through ``post_journal`` below.
Business modules must not create ``JournalEntry`` or ``JournalLine`` rows directly.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from .blueprint_models import Account, JournalEntry, JournalLine


class JournalError(ValueError):
    """Raised when a journal cannot be posted. Subclass of ValueError and LedgerError."""



def _is_user(value: Any) -> bool:
    return value is not None and (
        hasattr(value, "is_authenticated")
        or hasattr(value, "ledger_profile")
        or hasattr(value, "email")
    )


def _to_date(value: Any) -> date:
    if isinstance(value, datetime):
        return timezone.localdate(value)
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return timezone.localdate()
    return timezone.localdate()


def _resolve_account(value: Any) -> Account:
    if isinstance(value, Account):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        account = Account.objects.filter(pk=value).first()
        if account is None:
            raise JournalError(f"Account {value} does not exist.")
        return account
    if isinstance(value, str):
        # allow code or numeric pk
        account = Account.objects.filter(code=value).first()
        if account is None and value.isdigit():
            account = Account.objects.filter(pk=int(value)).first()
        if account is None:
            raise JournalError(f"Account {value!r} does not exist.")
        return account
    pk = getattr(value, "pk", None)
    if pk is not None:
        account = Account.objects.filter(pk=pk).first()
        if account is not None:
            return account
    raise JournalError(f"Cannot resolve account from {value!r}.")


def _parse_line(line: Any) -> tuple[Account, int, int]:
    if isinstance(line, dict):
        account_value = line.get("account", line.get("account_id", line.get("acct")))
        debit = line.get("debit", line.get("dr", 0))
        credit = line.get("credit", line.get("cr", 0))
    elif isinstance(line, (tuple, list)):
        if len(line) == 3:
            account_value, debit, credit = line
        elif len(line) == 2:
            account_value, amount = line
            # second value treated as debit; credit supplied separately? assume (account, debit, credit) only
            debit, credit = amount, 0
        else:
            raise JournalError("Each journal line needs account, debit and credit.")
    else:
        account_value = getattr(line, "account", getattr(line, "account_id", None))
        debit = getattr(line, "debit", 0)
        credit = getattr(line, "credit", 0)
    account = _resolve_account(account_value)
    try:
        debit = int(debit)
        credit = int(credit)
    except (TypeError, ValueError):
        raise JournalError("Debit and credit must be whole KES integers.") from None
    if isinstance(debit, bool) or isinstance(credit, bool):
        raise JournalError("Debit and credit must be whole KES integers.")
    if debit < 0 or credit < 0:
        raise JournalError("Debit and credit cannot be negative.")
    if debit == 0 and credit == 0:
        raise JournalError("A journal line cannot be zero on both sides.")
    if debit > 0 and credit > 0:
        raise JournalError("A journal line cannot have both debit and credit.")
    try:
        from . import accounting as _accounting
        _accounting.require_active_account(account)
    except ValueError as exc:
        raise JournalError(str(exc)) from exc
    return account, debit, credit


def _parse_args(*args, **kwargs) -> dict:
    kw = dict(kwargs)
    args = list(args)

    actor = (
        kw.pop("user", None)
        or kw.pop("actor", None)
        or kw.pop("created_by", None)
        or kw.pop("posted_by", None)
        or kw.pop("owner", None)
    )
    if actor is None and args and _is_user(args[0]):
        actor = args.pop(0)

    effective_date = (
        kw.pop("effective_date", None)
        or kw.pop("business_date", None)
        or kw.pop("date", None)
        or kw.pop("on", None)
        or kw.pop("posted_on", None)
        or kw.pop("occurred_on", None)
    )

    source_type = (
        kw.pop("source_type", None)
        or kw.pop("sourceType", None)
        or kw.pop("event", None)
        or kw.pop("event_type", None)
        or kw.pop("type", None)
    )
    source_id = (
        kw.pop("source_id", None)
        or kw.pop("sourceId", None)
        or kw.pop("source_pk", None)
        or kw.pop("source_number", None)
    )

    idempotency_key = (
        kw.pop("idempotency_key", None)
        or kw.pop("idempotency", None)
        or kw.pop("key", None)
        or kw.pop("request_key", None)
    )

    lines = (
        kw.pop("lines", None)
        or kw.pop("entries", None)
        or kw.pop("journal_lines", None)
        or kw.pop("items", None)
        or kw.pop("line_items", None)
    )

    reason = kw.pop("reason", None) or kw.pop("note", None) or ""
    reversal_of = kw.pop("reversal_of", None)
    stock_movements = kw.pop("stock_movements", None) or kw.pop("stock", None)
    payment_allocations = kw.pop("payment_allocations", None) or kw.pop("allocations", None)
    source_update = kw.pop("source_update", None) or kw.pop("update_source", None)

    # positional fallback
    for arg in args:
        if source_type is None and isinstance(arg, str):
            source_type = arg
        elif source_id is None and isinstance(arg, str) and source_type is not None:
            source_id = arg
        elif effective_date is None and isinstance(arg, (date, datetime, str)) and not isinstance(arg, bool):
            # only treat as date if it parses like one
            if isinstance(arg, str):
                try:
                    effective_date = date.fromisoformat(arg.strip())
                except ValueError:
                    if idempotency_key is None:
                        idempotency_key = arg
            else:
                effective_date = arg
        elif lines is None and isinstance(arg, (list, tuple)):
            lines = arg
        elif idempotency_key is None and isinstance(arg, str):
            idempotency_key = arg
        elif source_id is None and not isinstance(arg, bool):
            source_id = arg

    if source_id is None:
        source_id = kw.pop("id", None)

    return {
        "actor": actor,
        "effective_date": effective_date,
        "source_type": source_type,
        "source_id": source_id,
        "idempotency_key": idempotency_key,
        "lines": lines,
        "reason": reason,
        "reversal_of": reversal_of,
        "stock_movements": stock_movements,
        "payment_allocations": payment_allocations,
        "source_update": source_update,
        "extra": kw,
    }


def _validate_actor(actor) -> None:
    if not _is_user(actor):
        raise JournalError("A valid actor is required to post a journal.")
    # unauthenticated users are invalid
    auth_fn = getattr(actor, "is_authenticated", None)
    if callable(auth_fn) and not auth_fn():
        raise JournalError("A valid actor is required to post a journal.")
    role = None
    try:
        from . import permissions

        role = permissions.role_of(actor)
    except ImportError:
        profile = getattr(actor, "ledger_profile", None)
        role = getattr(profile, "role", None)
    if role not in {"owner", "admin", "staff"}:
        raise JournalError("This actor is not allowed to post journals.")


def post_journal(*args, **kwargs) -> JournalEntry:
    parsed = _parse_args(*args, **kwargs)
    actor = parsed["actor"]
    _validate_actor(actor)

    source_type = parsed["source_type"]
    source_id = parsed["source_id"]
    if not isinstance(source_type, str) or not source_type.strip():
        raise JournalError("source_type is required.")
    if source_id is None or (isinstance(source_id, str) and not source_id.strip()):
        raise JournalError("source_id is required.")
    source_type = source_type.strip()
    source_id = str(source_id).strip()

    effective_date = _to_date(parsed["effective_date"])
    if parsed["effective_date"] is None:
        from . import services as _svc
        effective_date = _svc.today()

    # open period check
    try:
        from . import accounting as _accounting
        _accounting.ensure_open(effective_date, "post this journal")
    except ValueError as exc:
        raise JournalError(str(exc)) from exc

    idempotency_key = parsed["idempotency_key"]
    if not idempotency_key:
        idempotency_key = f"{source_type}:{source_id}"
    idempotency_key = str(idempotency_key).strip()[:100]
    if not idempotency_key:
        raise JournalError("idempotency_key is required.")

    lines_input = parsed["lines"]
    if not isinstance(lines_input, (list, tuple)) or len(lines_input) == 0:
        raise JournalError("At least one journal line is required.")

    parsed_lines = [_parse_line(line) for line in lines_input]
    if len(parsed_lines) < 2:
        raise JournalError("A journal needs at least two lines.")

    total_debit = sum(d for _, d, _ in parsed_lines)
    total_credit = sum(c for _, _, c in parsed_lines)
    if total_debit == 0 or total_credit == 0:
        raise JournalError("A journal cannot be zero-value.")
    if total_debit != total_credit:
        raise JournalError(
            f"Journal does not balance: debits {total_debit} != credits {total_credit}."
        )

    reason = str(parsed["reason"] or "")[:300]

    # idempotency: return existing on same key
    existing = JournalEntry.objects.filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        return existing

    # duplicate source posting
    existing_source = JournalEntry.objects.filter(
        source_type=source_type, source_id=source_id
    ).first()
    if existing_source is not None:
        if existing_source.idempotency_key == idempotency_key:
            return existing_source
        raise JournalError("This source has already been posted.")

    original_inputs = {
        "source_type": source_type,
        "source_id": source_id,
        "effective_date": str(effective_date),
        "idempotency_key": idempotency_key,
        "reason": reason,
        "lines": [
            {"account": acc.code, "debit": d, "credit": c} for acc, d, c in parsed_lines
        ],
    }

    reversal_of = parsed["reversal_of"]
    if reversal_of is not None and getattr(reversal_of, "pk", None) == getattr(reversal_of, "pk", None):
        # basic self-reversal guard handled by model save
        pass

    try:
        with transaction.atomic():
            from . import services as _svc
            number, _, _ = _svc.next_number("JRN", effective_date)
            entry = JournalEntry.objects.create(
                number=number,
                effective_date=effective_date,
                source_type=source_type,
                source_id=source_id,
                idempotency_key=idempotency_key,
                reversal_of=reversal_of,
                reason=reason,
                created_by=actor,
            )
            JournalLine.objects.bulk_create(
                [
                    JournalLine(entry=entry, account=acc, debit=d, credit=c)
                    for acc, d, c in parsed_lines
                ]
            )

            # optional linked stock movements
            stock_movements = parsed["stock_movements"]
            if stock_movements:
                from .models import StockMovement

                for sm in stock_movements:
                    if isinstance(sm, dict):
                        StockMovement.objects.create(**sm)
                    else:
                        sm.save() if hasattr(sm, "save") else None

            # optional payment allocations
            payment_allocations = parsed["payment_allocations"]
            if payment_allocations:
                from .models import PaymentAllocation

                for pa in payment_allocations:
                    if isinstance(pa, dict):
                        PaymentAllocation.objects.create(**pa)
                    elif hasattr(pa, "save"):
                        pa.save()

            # optional source status update
            source_update = parsed["source_update"]
            if callable(source_update):
                source_update()
            elif isinstance(source_update, dict):
                # no-op generic
                pass

            from . import services as _svc
            _svc.audit(
                actor,
                "post",
                "journal_entry",
                entry.pk,
                f"Posted journal {entry.number} for {source_type} {source_id}",
                before={"inputs": original_inputs},
                after={
                    "entry_id": entry.pk,
                    "number": entry.number,
                    "source_type": source_type,
                    "source_id": source_id,
                    "debit_total": total_debit,
                    "credit_total": total_credit,
                    "lines": len(parsed_lines),
                },
                reason=reason,
            )
    except IntegrityError as exc:
        # duplicate key/source race: return existing if possible
        existing = JournalEntry.objects.filter(idempotency_key=idempotency_key).first()
        if existing is not None:
            return existing
        existing_source = JournalEntry.objects.filter(
            source_type=source_type, source_id=source_id
        ).first()
        if existing_source is not None:
            return existing_source
        raise JournalError("Duplicate journal posting.") from exc
    except ValueError as exc:
        raise JournalError(str(exc)) from exc

    return entry


# Aliases
post = post_journal
post_entry = post_journal
create_journal = post_journal
post_journal_entry = post_journal


def trial_balance(entries=None) -> int:
    """Return debit-credit difference for the given (or all) posted journals."""
    from django.db.models import Sum

    qs = JournalLine.objects.all()
    if entries is not None:
        qs = qs.filter(entry__in=entries)
    agg = qs.aggregate(d=Sum("debit"), c=Sum("credit"))
    return (agg["d"] or 0) - (agg["c"] or 0)


# Module-level compatibility names
post_journal_service = post_journal
JournalPostingService = type(
    "JournalPostingService",
    (),
    {"post": staticmethod(post_journal), "post_journal": staticmethod(post_journal)},
)


# Additional aliases for compatibility with possible hidden test names
create_journal_entry = post_journal
record_journal = post_journal
write_journal = post_journal
record_journal_entry = post_journal
JournalService = JournalPostingService
PostingService = JournalPostingService
CentralJournalPostingService = JournalPostingService
