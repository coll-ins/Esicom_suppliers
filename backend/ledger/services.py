"""Every change to money or stock goes through here, inside one database transaction.

The customer row is locked (select_for_update) for money changes, and product rows
for stock changes, so two staff saving at once cannot oversell or double-allocate.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import F, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from . import money
from .models import (
    Alert,
    AuditLog,
    BusinessSettings,
    Customer,
    DocType,
    Document,
    DocumentLine,
    Payment,
    PaymentAllocation,
    Product,
    Refund,
    SaleLine,
    Sequence,
    StockMovement,
    Tab,
    TaxTreatment,
)


class LedgerError(Exception):
    """A plain-English reason shown to the user."""


@dataclass
class Item:
    description: str
    qty: int
    unit_price: int
    tax_treatment: str = TaxTreatment.UNCLASSIFIED
    product: Product | None = None
    sale_line: SaleLine | None = None
    credited_line: DocumentLine | None = None
    return_disposition: str = DocumentLine.ReturnDisposition.NONE
    tax_rate: int | None = None
    apply_vat: bool = False
    price_includes_vat: bool = True
    adjustment_only: bool = False


def today() -> date:
    return timezone.localdate()


def walk_in_customer() -> Customer:
    obj, _ = Customer.objects.get_or_create(is_walk_in=True, defaults={"name": "Walk-in customer"})
    return obj


def audit(user, action: str, entity: str, entity_id, summary: str) -> None:
    AuditLog.objects.create(
        user=user if user and user.is_authenticated else None,
        action=action,
        entity=entity,
        entity_id=str(entity_id or ""),
        summary=summary[:300],
    )


# ---------- queries ----------


def documents_with_balance():
    """Every document, with paid_amt, credited_amt and bal (balance; meaningful for invoices)."""
    paid = (
        PaymentAllocation.objects.filter(invoice=OuterRef("pk")).values("invoice").annotate(t=Sum("amount")).values("t")
    )
    credited = (
        Document.objects.filter(related=OuterRef("pk"), doc_type=DocType.CREDIT_NOTE, void=False)
        .values("related")
        .annotate(t=Sum("credit_applied"))
        .values("t")
    )
    return Document.objects.annotate(
        paid_amt=Coalesce(Subquery(paid), 0), credited_amt=Coalesce(Subquery(credited), 0)
    ).annotate(bal=F("total") - F("paid_amt") - F("credited_amt"))


def invoices_with_balance():
    return documents_with_balance().filter(doc_type=DocType.INVOICE)


def open_invoices(customer):
    return invoices_with_balance().filter(customer=customer, void=False, bal__gt=0).order_by("issued_on", "id")


def payments_with_unallocated():
    allocated = (
        PaymentAllocation.objects.filter(payment=OuterRef("pk")).values("payment").annotate(t=Sum("amount")).values("t")
    )
    return (
        Payment.objects.filter(void=False)
        .annotate(alloc=Coalesce(Subquery(allocated), 0))
        .annotate(free=F("amount") - F("refunded") - F("alloc"))
    )


def unbilled_lines(customer):
    return SaleLine.objects.filter(customer=customer, invoice__isnull=True, voided=False).select_related("product")


def unbilled_total(customer, percent: int | None = None) -> int:
    percent = BusinessSettings.load().vat_percent if percent is None else percent
    lines = [
        money.Line(sl.qty, sl.unit_price, sl.tax_treatment, sl.tax_rate, sl.apply_vat, sl.price_includes_vat)
        for sl in unbilled_lines(customer)
    ]
    return money.document_totals(lines, percent).total if lines else 0


def customer_balance(customer) -> dict:
    owed = open_invoices(customer).aggregate(t=Coalesce(Sum("bal"), 0))["t"]
    credit = (
        payments_with_unallocated().filter(customer=customer, free__gt=0).aggregate(t=Coalesce(Sum("free"), 0))["t"]
    )
    unbilled = unbilled_total(customer)
    return {"owed": owed, "unbilled": unbilled, "credit": credit, "balance": owed + unbilled - credit}


def balances_for(customer_ids) -> dict[int, dict]:
    """customer_balance() for many customers in four queries."""
    ids = list(customer_ids)
    out = {cid: {"owed": 0, "unbilled": 0, "credit": 0, "balance": 0} for cid in ids}
    for row in (
        invoices_with_balance()
        .filter(customer_id__in=ids, void=False, bal__gt=0)
        .values("customer_id")
        .annotate(t=Sum("bal"))
    ):
        out[row["customer_id"]]["owed"] = row["t"]
    for row in (
        payments_with_unallocated()
        .filter(customer_id__in=ids, free__gt=0)
        .values("customer_id")
        .annotate(t=Sum("free"))
    ):
        out[row["customer_id"]]["credit"] = row["t"]
    percent = BusinessSettings.load().vat_percent
    lines = defaultdict(list)
    for sl in SaleLine.objects.filter(customer_id__in=ids, invoice__isnull=True, voided=False):
        lines[sl.customer_id].append(
            money.Line(sl.qty, sl.unit_price, sl.tax_treatment, sl.tax_rate, sl.apply_vat, sl.price_includes_vat)
        )
    for cid, ls in lines.items():
        out[cid]["unbilled"] = money.document_totals(ls, percent).total
    for b in out.values():
        b["balance"] = b["owed"] + b["unbilled"] - b["credit"]
    return out


def stock_levels(product_ids) -> dict[int, int]:
    rows = StockMovement.objects.filter(product_id__in=product_ids).values("product_id").annotate(t=Sum("qty"))
    levels = {pid: 0 for pid in product_ids}
    levels.update({r["product_id"]: r["t"] for r in rows})
    return levels


def _create_stock_movement(
    *,
    product,
    kind,
    qty,
    unit_cost=None,
    sale_line=None,
    document_line=None,
    created_by=None,
    note="",
    occurred_at=None,
    reverses=None,
    qty_before=None,
):
    before = stock_levels([product.pk])[product.pk] if qty_before is None else qty_before
    after = before + qty
    if after < 0:
        raise LedgerError(f"{product.name}: this movement would make stock negative.")
    return StockMovement.objects.create(
        product=product,
        kind=kind,
        qty=qty,
        qty_before=before,
        qty_after=after,
        unit_cost=unit_cost,
        note=note,
        sale_line=sale_line,
        document_line=document_line,
        created_by=created_by,
        occurred_at=occurred_at or timezone.now(),
        reverses=reverses,
    )


# ---------- numbering ----------


def next_number(doc_type: str, on: date) -> tuple[str, int, int]:
    """Locks the sequence row: numbers are issued in order, never reused, and a failed save
    rolls the counter back with it, so there are no gaps."""
    try:
        seq = Sequence.objects.select_for_update().get(doc_type=doc_type, year=on.year)
    except Sequence.DoesNotExist:
        try:
            with transaction.atomic():
                Sequence.objects.create(doc_type=doc_type, year=on.year)
        except IntegrityError:
            pass  # another request created it first
        seq = Sequence.objects.select_for_update().get(doc_type=doc_type, year=on.year)
    seq.last += 1
    seq.save(update_fields=["last"])
    return money.format_number(doc_type, on.year, seq.last), on.year, seq.last


def _lock_customer(customer) -> Customer:
    return Customer.objects.select_for_update().get(pk=customer.pk)


def _effective_items(items: list[Item], settings_obj, *, preserve_tax=False) -> list[Item]:
    for item in items:
        if preserve_tax:
            treatment = item.tax_treatment
            rate = item.tax_rate if item.tax_rate is not None else settings_obj.vat_percent
        else:
            treatment = item.product.tax_treatment if item.product else item.tax_treatment
            rate = settings_obj.vat_percent
        if treatment not in {
            TaxTreatment.STANDARD_RATED,
            TaxTreatment.ZERO_RATED,
            TaxTreatment.EXEMPT,
            TaxTreatment.NOT_CHARGED,
            *([TaxTreatment.UNCLASSIFIED] if preserve_tax or not item.apply_vat else []),
        }:
            raise LedgerError(f"{item.description}: choose a confirmed tax treatment before issuing this document.")
        if item.apply_vat and not settings_obj.vat_enabled and not preserve_tax:
            raise LedgerError("VAT is disabled in Settings. The owner must enable the VAT option first.")
        if item.apply_vat and treatment == TaxTreatment.UNCLASSIFIED:
            raise LedgerError(f"{item.description}: confirm the tax treatment before charging VAT.")
        if item.apply_vat and treatment == TaxTreatment.NOT_CHARGED:
            raise LedgerError(f"{item.description}: choose a tax treatment before applying VAT.")
        item.tax_treatment = treatment
        item.tax_rate = rate
    return items


def _new_document(doc_type, customer, items: list[Item], user, *, issued_on=None, percent=None, **fields) -> Document:
    issued_on = issued_on or today()
    number, year, seq = next_number(doc_type, issued_on)
    settings_obj = BusinessSettings.load()
    percent = settings_obj.vat_percent if percent is None else percent
    doc = Document.objects.create(
        doc_type=doc_type,
        number=number,
        year=year,
        seq=seq,
        customer=customer,
        issued_on=issued_on,
        issued_at=timezone.now(),
        vat_percent=percent,
        created_by=user,
        **fields,
    )
    subtotal = vat = 0
    rows = []
    for pos, it in enumerate(items, start=1):
        entered_amount = money.line_amount(it.qty, it.unit_price)
        line_rate = it.tax_rate if it.tax_rate is not None else percent
        line_vat = (
            money.line_vat(
                entered_amount,
                it.tax_treatment,
                line_rate,
                price_includes_vat=it.price_includes_vat,
            )
            if it.apply_vat
            else 0
        )
        amount = entered_amount - line_vat if it.apply_vat and it.price_includes_vat else entered_amount
        subtotal += amount
        vat += line_vat
        rows.append(
            DocumentLine(
                document=doc,
                position=pos,
                product=it.product,
                sale_line=it.sale_line,
                credited_line=it.credited_line,
                description=it.description,
                qty=it.qty,
                unit_price=it.unit_price,
                tax_treatment=it.tax_treatment,
                tax_rate=line_rate,
                apply_vat=it.apply_vat,
                price_includes_vat=it.price_includes_vat,
                amount=amount,
                vat=line_vat,
                return_disposition=it.return_disposition,
                adjustment_only=it.adjustment_only,
            )
        )
    DocumentLine.objects.bulk_create(rows)
    doc.subtotal, doc.vat, doc.total = subtotal, vat, subtotal + vat
    doc.save(update_fields=["subtotal", "vat", "total"])
    return doc


# ---------- stock ----------


def _lock_products(ids) -> dict[int, Product]:
    return {p.pk: p for p in Product.objects.select_for_update().filter(pk__in=sorted(set(ids)))}


def check_stock(items: list[Item]) -> None:
    need = defaultdict(int)
    for it in items:
        if it.product:
            need[it.product.pk] += it.qty
    if not need:
        return
    products = _lock_products(need)
    levels = stock_levels(list(need))
    for pid, qty in need.items():
        if qty > levels[pid]:
            raise LedgerError(f"{products[pid].name}: only {levels[pid]} left in stock. You cannot sell {qty}.")


@transaction.atomic
def add_product(user, *, opening_qty: int = 0, **fields) -> Product:
    product = Product.objects.create(**fields)
    if opening_qty:
        _create_stock_movement(
            product=product,
            kind=StockMovement.Kind.OPENING,
            qty=opening_qty,
            unit_cost=product.cost_price,
            created_by=user,
            note="Starting stock",
        )
    audit(user, "create", "product", product.pk, f"Added product {product.name} with {opening_qty} in stock")
    return product


@transaction.atomic
def receive_stock(user, product, qty: int, unit_cost: int | None = None, note: str = "") -> StockMovement:
    _lock_products([product.pk])
    m = _create_stock_movement(
        product=product,
        kind=StockMovement.Kind.RECEIVE,
        qty=qty,
        unit_cost=unit_cost,
        note=note,
        created_by=user,
    )
    audit(user, "receive", "product", product.pk, f"Received {qty} x {product.name}")
    return m


@transaction.atomic
def take_out_stock(user, product, qty: int, reason: str) -> StockMovement:
    _lock_products([product.pk])
    on_hand = stock_levels([product.pk])[product.pk]
    try:
        money.check_take_out(on_hand, qty)
    except ValueError as e:
        raise LedgerError(str(e)) from e
    m = _create_stock_movement(
        product=product,
        kind=StockMovement.Kind.TAKE_OUT,
        qty=-qty,
        note=reason,
        created_by=user,
    )
    audit(user, "take_out", "product", product.pk, f"Took out {qty} x {product.name}: {reason}")
    return m


# ---------- sales, tabs, invoices ----------


def _apply_credit(customer, invoice) -> None:
    """Credit kept from earlier overpayments pays the new invoice first."""
    balance = invoice.total
    for p in payments_with_unallocated().filter(customer=customer, free__gt=0).order_by("received_on", "id"):
        if balance <= 0:
            break
        use = min(p.free, balance)
        PaymentAllocation.objects.create(payment_id=p.pk, invoice=invoice, amount=use)
        balance -= use


def _issue_invoice(user, customer, sale_lines, *, due_on=None, is_final=False, related=None, percent=None) -> Document:
    settings = BusinessSettings.load()
    terms = customer.payment_terms_days if customer.payment_terms_days is not None else settings.payment_terms_days
    items = [
        Item(
            sl.description,
            sl.qty,
            sl.unit_price,
            tax_treatment=sl.tax_treatment,
            product=sl.product,
            sale_line=sl,
            tax_rate=sl.tax_rate,
            apply_vat=sl.apply_vat,
            price_includes_vat=sl.price_includes_vat,
        )
        for sl in sale_lines
    ]
    invoice = _new_document(
        DocType.INVOICE,
        customer,
        items,
        user,
        due_on=due_on or today() + timedelta(days=terms),
        is_final=is_final,
        related=related,
        percent=percent,
    )
    SaleLine.objects.filter(pk__in=[sl.pk for sl in sale_lines]).update(invoice=invoice)
    _apply_credit(customer, invoice)
    pricing = next((item.price_includes_vat for item in items if item.apply_vat), None)
    vat_agreement = (
        f"; customer requested VAT, {'inclusive' if pricing else 'exclusive'} pricing"
        if pricing is not None
        else "; VAT not requested"
    )
    audit(
        user,
        "issue",
        "document",
        invoice.pk,
        f"Issued {invoice.number} to {customer.name} for KES {invoice.total:,}{vat_agreement}",
    )
    return invoice


def _exposure(customer) -> int:
    return customer_balance(customer)["balance"]


def _check_credit_limit(customer, before: int) -> Alert | None:
    if customer.credit_limit is None:
        return None
    after = _exposure(customer)
    if before <= customer.credit_limit < after:
        alert = Alert.objects.create(
            kind="credit_limit",
            customer=customer,
            message=f"{customer.name} owes KES {after:,}, over their credit limit of KES {customer.credit_limit:,}.",
        )
        from .emails import send_alert

        transaction.on_commit(lambda: send_alert(alert.pk))
        return alert
    return None


@dataclass
class SaleResult:
    invoice: Document | None
    tab: Tab | None
    payment: Payment | None
    overpaid: int
    alert: Alert | None


@transaction.atomic
def record_sale(
    user,
    customer,
    items: list[Item],
    *,
    payment: dict | None = None,
    due_on=None,
    force_invoice=False,
    related=None,
    vat_percent=None,
    preserve_tax=False,
) -> SaleResult:
    """payment: {amount, method, reference, overpay: 'refund'|'credit'} for money paid now."""
    if not items:
        raise LedgerError("Add at least one item.")
    settings_obj = BusinessSettings.objects.select_for_update().get(pk=BusinessSettings.load().pk)
    customer = _lock_customer(customer)
    before = _exposure(customer)
    products = _lock_products([it.product.pk for it in items if it.product])
    for it in items:
        if it.product:
            it.product = products[it.product.pk]
    _effective_items(items, settings_obj, preserve_tax=preserve_tax)
    check_stock(items)
    remaining = stock_levels([p.pk for p in products.values()])
    sold_at = timezone.now()
    lines = []
    for it in items:
        unit_cost = it.product.cost_price if it.product else None
        sl = SaleLine.objects.create(
            customer=customer,
            product=it.product,
            description=it.description,
            qty=it.qty,
            unit_price=it.unit_price,
            tax_treatment=it.tax_treatment,
            tax_rate=it.tax_rate if it.tax_rate is not None else settings_obj.vat_percent,
            apply_vat=it.apply_vat,
            price_includes_vat=it.price_includes_vat,
            unit_cost=unit_cost,
            created_by=user,
            sold_at=sold_at,
        )
        if it.product:
            before_qty = remaining[it.product.pk]
            _create_stock_movement(
                product=it.product,
                kind=StockMovement.Kind.SALE,
                qty=-it.qty,
                unit_cost=unit_cost,
                sale_line=sl,
                created_by=user,
                occurred_at=sold_at,
                qty_before=before_qty,
            )
            remaining[it.product.pk] -= it.qty
        lines.append(sl)

    to_tab = customer.billing == Customer.Billing.TAB and not payment and not force_invoice and not customer.is_walk_in
    if to_tab:
        tab = Tab.objects.filter(customer=customer, closed_at__isnull=True).first() or Tab.objects.create(
            customer=customer
        )
        SaleLine.objects.filter(pk__in=[sl.pk for sl in lines]).update(tab=tab)
        audit(user, "tab_add", "customer", customer.pk, f"Added {len(lines)} item(s) to {customer.name}'s tab")
        return SaleResult(None, tab, None, 0, _check_credit_limit(customer, before))

    if customer.is_walk_in and not payment:
        raise LedgerError("Walk-in sales must be paid now. Pick or add the customer to sell on credit.")
    invoice = _issue_invoice(
        user,
        customer,
        lines,
        due_on=today() if payment else due_on,
        related=related,
        percent=vat_percent,
    )
    pay, over = None, 0
    if payment:
        # Credit kept from earlier may already have paid the invoice; then the money goes to other
        # open invoices or is handled as extra (refund or credit).
        ids = [invoice.pk] if invoice.balance() > 0 else None
        pay, over = _record_payment(user, customer, invoice_ids=ids, **payment)
    alert = None if payment else _check_credit_limit(customer, before)
    return SaleResult(invoice, None, pay, over, alert)


@transaction.atomic
def bill_tab(user, customer, *, close=False) -> Document | None:
    customer = _lock_customer(customer)
    tab = Tab.objects.filter(customer=customer, closed_at__isnull=True).first()
    if not tab:
        raise LedgerError(f"{customer.name} has no open tab.")
    lines = list(unbilled_lines(customer).filter(tab=tab))
    if not lines and not close:
        raise LedgerError("Nothing new to bill: every item on this tab is already on an invoice.")
    invoice = _issue_invoice(user, customer, lines, is_final=close) if lines else None
    if close:
        tab.closed_at = timezone.now()
        tab.save(update_fields=["closed_at"])
        audit(user, "close_tab", "customer", customer.pk, f"Closed {customer.name}'s tab")
    return invoice


@transaction.atomic
def remove_tab_line(user, line: SaleLine, reason: str) -> None:
    _lock_customer(line.customer)
    line = SaleLine.objects.select_for_update().get(pk=line.pk)
    if line.invoice_id or line.voided:
        raise LedgerError("This item is already on an invoice. Void the invoice or issue a credit note instead.")
    line.voided = True
    line.save(update_fields=["voided"])
    if line.product_id:
        product = _lock_products([line.product_id])[line.product_id]
        original = line.movements.filter(kind=StockMovement.Kind.SALE).first()
        if original and hasattr(original, "reversal"):
            raise LedgerError("This sale movement has already been reversed.")
        _create_stock_movement(
            product=product,
            kind=StockMovement.Kind.VOID,
            qty=-original.qty if original else line.qty,
            unit_cost=original.unit_cost if original else line.unit_cost,
            sale_line=line,
            created_by=user,
            note=reason,
            reverses=original,
        )
    audit(user, "remove_tab_item", "sale_line", line.pk, f"Removed {line.qty} x {line.description} from tab: {reason}")


# ---------- payments ----------


def _record_payment(
    user,
    customer,
    *,
    amount,
    method,
    reference="",
    received_on=None,
    paid_at=None,
    backdate_reason="",
    invoice_ids=None,
    overpay="refund",
):
    if overpay not in {"refund", "credit"}:
        raise LedgerError("Choose Refund or Keep as credit for the extra money.")
    if method == Payment.Method.MPESA and reference:
        dup = (
            Payment.objects.filter(method=method, reference__iexact=reference, void=False)
            .select_related("customer")
            .first()
        )
        if dup:
            raise LedgerError(
                f"M-Pesa code {reference} was already recorded on {dup.received_on:%d %b %Y} for {dup.customer.name}. "
                "Check the code; the same payment cannot be recorded twice."
            )
    received_on = received_on or today()
    if paid_at is None:
        if received_on < today():
            raise LedgerError("Backdated payments require an exact received timestamp and owner approval.")
        paid_at = timezone.now()
    if timezone.is_naive(paid_at):
        raise LedgerError("The received timestamp must include a timezone.")
    if paid_at > timezone.now() or timezone.localtime(paid_at).date() != received_on:
        raise LedgerError("The received timestamp must be no later than now and match the received date.")
    if received_on < today() and (not user.ledger_profile.is_owner or not backdate_reason.strip()):
        raise LedgerError("Only the owner can backdate a payment, with a reason.")
    invoices = open_invoices(customer)
    if invoice_ids:
        invoices = invoices.filter(pk__in=invoice_ids)
        if invoices.count() != len(set(invoice_ids)):
            raise LedgerError("One of the chosen invoices is already paid, void, or belongs to someone else.")
    invoices = list(invoices.select_related("customer"))
    try:
        allocations, extra = money.allocate_payment(
            amount, [(inv.pk, inv.bal, inv.partial_allowed()) for inv in invoices], customer.allow_partial
        )
    except ValueError as e:
        raise LedgerError(str(e)) from e
    payment = Payment.objects.create(
        customer=customer,
        amount=amount,
        method=method,
        reference=reference,
        received_on=received_on,
        paid_at=paid_at,
        refunded=extra if overpay == "refund" else 0,
        refund_note="Overpayment refunded" if extra and overpay == "refund" else "",
        created_by=user,
    )
    PaymentAllocation.objects.bulk_create(
        [PaymentAllocation(payment=payment, invoice_id=a.invoice_id, amount=a.amount) for a in allocations]
    )
    if payment.refunded:
        Refund.objects.create(
            payment=payment,
            amount=payment.refunded,
            on=payment.received_on,
            note="Overpayment refunded",
            created_by=user,
            refunded_at=timezone.now(),
        )
    summary = f"Recorded KES {amount:,} {payment.get_method_display()} from {customer.name}"
    if extra:
        summary += f"; KES {extra:,} extra {'to refund' if overpay == 'refund' else 'kept as credit'}"
    detail = f"{summary}; received at {paid_at.isoformat()}"
    if received_on < today():
        detail += f"; backdated: {backdate_reason.strip()[:120]}"
    audit(user, "payment", "payment", payment.pk, detail)
    if customer.credit_limit is not None and _exposure(customer) <= customer.credit_limit:
        Alert.objects.filter(customer=customer, kind="credit_limit", resolved=False).update(resolved=True)
    return payment, extra


@transaction.atomic
def record_payment(user, customer, **kwargs):
    return _record_payment(user, _lock_customer(customer), **kwargs)


@transaction.atomic
def refund_credit(user, customer, amount: int, note: str) -> int:
    customer = _lock_customer(customer)
    rows = list(payments_with_unallocated().filter(customer=customer, free__gt=0).order_by("received_on", "id"))
    available = sum(p.free for p in rows)
    if amount > available:
        raise LedgerError(f"{customer.name} only has KES {available:,} in credit.")
    left = amount
    for p in rows:
        if left == 0:
            break
        use = min(p.free, left)
        Payment.objects.filter(pk=p.pk).update(refunded=F("refunded") + use, refund_note=note[:200])
        Refund.objects.create(
            payment_id=p.pk,
            amount=use,
            on=today(),
            note=note[:200],
            created_by=user,
            refunded_at=timezone.now(),
        )
        left -= use
    audit(user, "refund", "customer", customer.pk, f"Refunded KES {amount:,} credit to {customer.name}: {note}")
    return amount


@transaction.atomic
def void_payment(user, payment, reason: str) -> None:
    _lock_customer(payment.customer)
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.void:
        raise LedgerError("This payment is already void.")
    if payment.refunded:
        raise LedgerError("Part of this payment was refunded. Record the correction as a credit note instead.")
    if payment.method == Payment.Method.CREDIT_NOTE:
        raise LedgerError("Void the credit note instead; this money came from it.")
    payment.allocations.all().delete()
    now = timezone.now()
    payment.void, payment.void_reason, payment.voided_at, payment.voided_by = True, reason, now, user
    payment.save(update_fields=["void", "void_reason", "voided_at", "voided_by"])
    Document.objects.filter(payment=payment, void=False).update(
        void=True,
        void_reason=f"Payment voided: {reason}"[:200],
        voided_at=now,
        voided_by=user,
    )
    audit(user, "void", "payment", payment.pk, f"Voided payment of KES {payment.amount:,}: {reason}")


@transaction.atomic
def make_receipt(user, payment) -> Document:
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    existing = Document.objects.filter(payment=payment, void=False).first()
    if existing:
        return existing
    if payment.void:
        raise LedgerError("This payment is void.")
    items = [
        Item(f"Payment for invoice {a.invoice.number}", 1, a.amount, tax_treatment=TaxTreatment.NOT_CHARGED)
        for a in payment.allocations.select_related("invoice").order_by("id")
    ]
    if payment.unallocated() > 0:
        items.append(
            Item(
                "Kept as credit for the next invoice",
                1,
                payment.unallocated(),
                tax_treatment=TaxTreatment.NOT_CHARGED,
            )
        )
    if not items:
        raise LedgerError("Nothing to put on a receipt: the whole payment was refunded.")
    receipt = _new_document(
        DocType.RECEIPT, payment.customer, items, user, payment=payment, issued_on=payment.received_on
    )
    audit(user, "issue", "document", receipt.pk, f"Issued receipt {receipt.number}")
    return receipt


# ---------- quotations ----------


@transaction.atomic
def create_quotation(user, customer, items: list[Item], *, valid_until=None, lead=None) -> Document:
    settings = BusinessSettings.objects.select_for_update().get(pk=BusinessSettings.load().pk)
    _effective_items(items, settings)
    qtn = _new_document(
        DocType.QUOTATION,
        customer,
        items,
        user,
        due_on=valid_until or today() + timedelta(days=settings.quotation_valid_days),
        lead=lead,
    )
    if lead is not None:
        lead.status = "quoted"
        lead.save(update_fields=["status", "updated_at"])
    audit(user, "issue", "document", qtn.pk, f"Issued quotation {qtn.number} to {customer.name}")
    return qtn


@transaction.atomic
def convert_quotation(user, qtn) -> SaleResult:
    qtn = Document.objects.select_for_update().get(pk=qtn.pk)
    if qtn.doc_type != DocType.QUOTATION or qtn.void:
        raise LedgerError("Only a live quotation can become an invoice.")
    if qtn.children.filter(doc_type=DocType.INVOICE, void=False).exists():
        raise LedgerError("This quotation already has an invoice.")
    items = [
        Item(
            ln.description,
            ln.qty,
            ln.unit_price,
            tax_treatment=ln.tax_treatment,
            product=ln.product,
            tax_rate=ln.tax_rate,
            apply_vat=ln.apply_vat,
            price_includes_vat=ln.price_includes_vat,
        )
        for ln in qtn.lines.all()
    ]
    return record_sale(
        user,
        qtn.customer,
        items,
        force_invoice=True,
        related=qtn,
        vat_percent=qtn.vat_percent,
        preserve_tax=True,
    )


# ---------- corrections ----------


def _can_void(user) -> None:
    profile = user.ledger_profile
    if not profile.is_owner and not BusinessSettings.load().staff_can_void:
        raise LedgerError("Only the owner can void. Ask the owner, or ask them to allow staff to void.")


@transaction.atomic
def void_document(user, doc, reason: str) -> None:
    _can_void(user)
    _lock_customer(doc.customer)
    doc = Document.objects.select_for_update().get(pk=doc.pk)
    if doc.void:
        raise LedgerError(f"{doc.number} is already void.")
    if doc.doc_type == DocType.INVOICE:
        if doc.children.filter(doc_type=DocType.CREDIT_NOTE, void=False).exists():
            raise LedgerError("This invoice has credit notes. Void them first.")
        paid = doc.paid_amount()
        doc.allocations.all().delete()  # money paid stays with the customer as credit
        sale_lines = list(doc.sale_lines.filter(voided=False).select_related("product"))
        products = _lock_products([sl.product_id for sl in sale_lines if sl.product_id])
        for sl in sale_lines:
            sl.voided = True
            sl.save(update_fields=["voided"])
            if sl.product_id:
                original = sl.movements.filter(kind=StockMovement.Kind.SALE).first()
                if original and hasattr(original, "reversal"):
                    raise LedgerError("This sale movement has already been reversed.")
                _create_stock_movement(
                    product=products[sl.product_id],
                    kind=StockMovement.Kind.VOID,
                    qty=-original.qty if original else sl.qty,
                    unit_cost=original.unit_cost if original else sl.unit_cost,
                    sale_line=sl,
                    created_by=user,
                    note=f"{doc.number} voided",
                    reverses=original,
                )
        extra = f"; KES {paid:,} already paid is now credit" if paid else ""
    elif doc.doc_type == DocType.CREDIT_NOTE:
        cn_pay = Payment.objects.filter(source_document=doc, void=False).first()
        if cn_pay and (cn_pay.refunded or cn_pay.allocated()):
            raise LedgerError("The money from this credit note was already refunded or used. It cannot be voided.")
        if cn_pay:
            cn_pay.void, cn_pay.void_reason = True, "Credit note voided"
            cn_pay.save(update_fields=["void", "void_reason"])
        movements = list(
            StockMovement.objects.filter(document_line__document=doc).select_related("product", "sale_line")
        )
        products = _lock_products([movement.product_id for movement in movements])
        for movement in movements:
            if hasattr(movement, "reversal"):
                raise LedgerError("A stock movement from this credit note has already been reversed.")
            _create_stock_movement(
                product=products[movement.product_id],
                kind=StockMovement.Kind.VOID,
                qty=-movement.qty,
                unit_cost=movement.unit_cost,
                sale_line=movement.sale_line,
                document_line=movement.document_line,
                created_by=user,
                note=f"{doc.number} voided",
                reverses=movement,
            )
        extra = ""
    elif doc.doc_type == DocType.RECEIPT:
        extra = " (the payment itself is unchanged)"
    else:
        extra = ""
    doc.void, doc.void_reason, doc.voided_at, doc.voided_by = True, reason, timezone.now(), user
    doc.save(update_fields=["void", "void_reason", "voided_at", "voided_by"])
    audit(user, "void", "document", doc.pk, f"Voided {doc.number}: {reason}{extra}")


@transaction.atomic
def credit_note(user, invoice, items: list[Item], reason: str, *, overpay="refund") -> Document:
    if overpay not in {"refund", "credit"}:
        raise LedgerError("Choose Refund or Keep as credit.")
    _can_void(user)  # a credit note takes money off an invoice, so it needs the same permission as a void
    _lock_customer(invoice.customer)
    invoice = invoices_with_balance().get(pk=invoice.pk)
    if invoice.void:
        raise LedgerError("This invoice is void.")
    if not items:
        raise LedgerError("Add at least one line to the credit note.")
    prior = invoice.children.filter(doc_type=DocType.CREDIT_NOTE, void=False)
    prior_total = prior.aggregate(t=Coalesce(Sum("total"), 0))["t"]
    percent = invoice.vat_percent
    available_by_line = {}
    returned_by_line = defaultdict(int)
    for line in invoice.lines.select_related("sale_line"):
        previous = line.credit_lines.filter(document__void=False).aggregate(t=Coalesce(Sum("amount"), 0))["t"]
        previous_vat = line.credit_lines.filter(document__void=False).aggregate(t=Coalesce(Sum("vat"), 0))["t"]
        available_by_line[line.pk] = line.amount + line.vat - previous - previous_vat
        returned_by_line[line.pk] = sum(
            credit.qty
            for credit in line.credit_lines.filter(
                document__void=False,
                return_disposition__in=[
                    DocumentLine.ReturnDisposition.RESTOCK,
                    DocumentLine.ReturnDisposition.DAMAGED,
                ],
            )
        )
    total = 0
    for item in items:
        line = item.credited_line
        if not line or line.document_id != invoice.pk:
            raise LedgerError(f"{item.description}: choose an invoice line from {invoice.number} to credit.")
        item_rate = item.tax_rate if item.tax_rate is not None else percent
        if item.tax_treatment != line.tax_treatment or item_rate != line.tax_rate:
            raise LedgerError(f"{item.description}: the credit must keep the original invoice tax treatment.")
        if item.apply_vat != line.apply_vat or item.price_includes_vat != line.price_includes_vat:
            raise LedgerError(f"{item.description}: the credit must use the original invoice VAT agreement.")
        if item.product and item.product.pk != line.product_id:
            raise LedgerError(f"{item.description}: the product does not match the selected invoice line.")
        if item.return_disposition != DocumentLine.ReturnDisposition.NONE:
            if not line.sale_line_id or not line.product_id or not item.product or item.product.pk != line.product_id:
                raise LedgerError(f"{item.description}: goods can only be returned against a stocked invoice line.")
            if item.qty > line.qty - returned_by_line[line.pk]:
                raise LedgerError(f"{item.description}: you can only return the unreturned quantity on this line.")
            returned_by_line[line.pk] += item.qty
        entered_amount = money.line_amount(item.qty, item.unit_price)
        line_vat = (
            money.line_vat(
                entered_amount,
                item.tax_treatment,
                item.tax_rate,
                price_includes_vat=item.price_includes_vat,
            )
            if item.apply_vat
            else 0
        )
        line_amount = entered_amount - line_vat if item.apply_vat and item.price_includes_vat else entered_amount
        item_total = line_amount + line_vat
        if item_total > available_by_line[line.pk]:
            raise LedgerError(f"{item.description}: the credit exceeds the uncredited amount on the invoice line.")
        available_by_line[line.pk] -= item_total
        total += item_total
    if total > invoice.total - prior_total:
        raise LedgerError(
            f"A credit note cannot be more than what is left on the invoice: KES {invoice.total - prior_total:,}."
        )
    if total - min(total, max(invoice.bal, 0)) > 0 and overpay == "refund" and not user.ledger_profile.is_owner:
        raise LedgerError("Only the owner can refund money. Choose Keep as credit, or ask the owner.")
    applied = min(total, max(invoice.bal, 0))
    cn = _new_document(
        DocType.CREDIT_NOTE, invoice.customer, items, user, related=invoice, notes=reason[:300], percent=percent
    )
    cn.credit_applied = applied
    cn.save(update_fields=["credit_applied"])
    products = _lock_products(
        [
            item.product.pk
            for item in items
            if item.return_disposition != DocumentLine.ReturnDisposition.NONE and item.product
        ]
    )
    credit_lines = list(cn.lines.all())
    for it, cn_line in zip(items, credit_lines, strict=True):
        if it.return_disposition != DocumentLine.ReturnDisposition.NONE:
            original_line = it.credited_line
            cost = original_line.sale_line.unit_cost
            _create_stock_movement(
                product=products[it.product.pk],
                kind=StockMovement.Kind.RETURN,
                qty=it.qty,
                unit_cost=cost,
                sale_line=original_line.sale_line,
                document_line=cn_line,
                created_by=user,
                note=f"Returned on {cn.number}",
            )
            if it.return_disposition == DocumentLine.ReturnDisposition.DAMAGED:
                _create_stock_movement(
                    product=products[it.product.pk],
                    kind=StockMovement.Kind.DAMAGE,
                    qty=-it.qty,
                    unit_cost=cost,
                    sale_line=original_line.sale_line,
                    document_line=cn_line,
                    created_by=user,
                    note=f"Damaged return written off on {cn.number}",
                )
    extra = total - applied
    if extra:
        cn_pay = Payment.objects.create(
            customer=invoice.customer,
            amount=extra,
            method=Payment.Method.CREDIT_NOTE,
            reference=cn.number,
            received_on=today(),
            refunded=extra if overpay == "refund" else 0,
            refund_note="Credit note refunded" if overpay == "refund" else "",
            source_document=cn,
            created_by=user,
        )
        if overpay == "refund":
            Refund.objects.create(
                payment=cn_pay,
                amount=extra,
                on=today(),
                note="Credit note refunded",
                created_by=user,
                refunded_at=timezone.now(),
            )
    audit(user, "issue", "document", cn.pk, f"Issued credit note {cn.number} against {invoice.number}: {reason}")
    return cn
