"""Every change to money or stock goes through here, inside one database transaction.

The customer row is locked (select_for_update) for money changes, and product rows
for stock changes, so two staff saving at once cannot oversell or double-allocate.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from django.contrib.auth import get_user_model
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
)
from .request_context import get_request_id


class LedgerError(Exception):
    """A plain-English reason shown to the user."""


@dataclass
class Item:
    description: str
    qty: int
    unit_price: int
    vat_exempt: bool = False
    product: Product | None = None
    restock: bool = False  # credit notes only


def today() -> date:
    return timezone.localdate()


def walk_in_customer() -> Customer:
    obj, _ = Customer.objects.get_or_create(is_walk_in=True, defaults={"name": "Walk-in customer"})
    return obj


def audit(
    user,
    action: str,
    entity: str,
    entity_id,
    summary: str,
    *,
    before: dict | None = None,
    after: dict | None = None,
    reason: str = "",
    role: str = "",
) -> None:
    """Write one audit event. The caller runs this in the same transaction as the action."""
    actor = user if user and user.is_authenticated else None
    if actor and not role:
        profile = getattr(actor, "ledger_profile", None)
        role = profile.role if profile else ""
    AuditLog.objects.create(
        user=actor,
        role=role[:20],
        action=action,
        entity=entity,
        entity_id=str(entity_id or ""),
        summary=summary[:300],
        before=before or {},
        after=after or {},
        reason=reason[:300],
        request_id=get_request_id()[:64],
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
        .annotate(free=F("amount") - F("refunded") - F("refund_due") - F("alloc"))
    )


def unbilled_lines(customer):
    return SaleLine.objects.filter(customer=customer, invoice__isnull=True, voided=False).select_related("product")


def unbilled_total(customer, percent: int | None = None) -> int:
    percent = BusinessSettings.load().vat_percent if percent is None else percent
    lines = [money.Line(sl.qty, sl.unit_price, sl.vat_exempt) for sl in unbilled_lines(customer)]
    return money.document_totals(lines, percent).total if lines else 0


def customer_balance(customer) -> dict:
    owed = open_invoices(customer).aggregate(t=Coalesce(Sum("bal"), 0))["t"]
    credit = (
        payments_with_unallocated().filter(customer=customer, free__gt=0).aggregate(t=Coalesce(Sum("free"), 0))["t"]
    )
    refund_due = Payment.objects.filter(customer=customer, void=False).aggregate(t=Coalesce(Sum("refund_due"), 0))["t"]
    unbilled = unbilled_total(customer)
    return {
        "owed": owed,
        "unbilled": unbilled,
        "credit": credit,
        "refund_due": refund_due,
        "balance": owed + unbilled - credit - refund_due,
    }


def balances_for(customer_ids) -> dict[int, dict]:
    """customer_balance() for many customers in four queries."""
    ids = list(customer_ids)
    out = {cid: {"owed": 0, "unbilled": 0, "credit": 0, "refund_due": 0, "balance": 0} for cid in ids}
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
    for row in (
        Payment.objects.filter(customer_id__in=ids, void=False, refund_due__gt=0)
        .values("customer_id")
        .annotate(t=Sum("refund_due"))
    ):
        out[row["customer_id"]]["refund_due"] = row["t"]
    percent = BusinessSettings.load().vat_percent
    lines = defaultdict(list)
    for sl in SaleLine.objects.filter(customer_id__in=ids, invoice__isnull=True, voided=False):
        lines[sl.customer_id].append(money.Line(sl.qty, sl.unit_price, sl.vat_exempt))
    for cid, ls in lines.items():
        out[cid]["unbilled"] = money.document_totals(ls, percent).total
    for b in out.values():
        b["balance"] = b["owed"] + b["unbilled"] - b["credit"] - b["refund_due"]
    return out


def stock_levels(product_ids) -> dict[int, int]:
    rows = StockMovement.objects.filter(product_id__in=product_ids).values("product_id").annotate(t=Sum("qty"))
    levels = {pid: 0 for pid in product_ids}
    levels.update({r["product_id"]: r["t"] for r in rows})
    return levels


# ---------- numbering ----------


def next_number(doc_type: str, on: date) -> tuple[str, int, int]:
    """Locks the sequence row: numbers are issued in order, never reused, and a failed save
    rolls the counter back with it, so there are no gaps."""
    if doc_type not in money.NUMBER_TYPES:
        raise ValueError(f"Unknown document type: {doc_type}")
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


def _allocate_discount(grosses: list[int], discount: int) -> list[int]:
    discount = max(0, int(discount or 0))
    total = sum(grosses)
    if discount <= 0 or total <= 0:
        return [0 for _ in grosses]
    if discount > total:
        discount = total
    floors = [discount * gross // total for gross in grosses]
    remainder = discount - sum(floors)
    # Only lines with a positive gross can absorb the rounding remainder; giving
    # a +1 to a zero-gross line would make its amount negative.
    eligible = [i for i in range(len(grosses)) if grosses[i] > 0]
    order = sorted(
        eligible,
        key=lambda i: (discount * grosses[i] % total, grosses[i]),
        reverse=True,
    )
    for i in order[:remainder]:
        floors[i] += 1
    return floors


def _new_document(
    doc_type, customer, items: list[Item], user, *, issued_on=None, percent=None, discount=0, **fields
) -> Document:
    issued_on = issued_on or today()
    number, year, seq = next_number(doc_type, issued_on)
    percent = BusinessSettings.load().vat_percent if percent is None else percent
    discount = fields.pop("discount", discount)
    discount = max(0, int(discount or 0))
    grosses = [money.line_amount(it.qty, it.unit_price) for it in items]
    discount = min(discount, sum(grosses))
    line_discounts = _allocate_discount(grosses, discount)
    subtotal = vat = 0
    rows = []
    for pos, (it, gross, line_discount) in enumerate(zip(items, grosses, line_discounts, strict=True), start=1):
        amount = gross - line_discount
        line_vat = money.line_vat(amount, it.vat_exempt, percent)
        subtotal += amount
        vat += line_vat
        rows.append((pos, it, amount, line_vat, line_discount))
    doc = Document.objects.create(
        doc_type=doc_type,
        number=number,
        year=year,
        seq=seq,
        customer=customer,
        issued_on=issued_on,
        vat_percent=percent,
        subtotal=subtotal,
        vat=vat,
        total=subtotal + vat,
        discount=discount,
        created_by=user,
        **fields,
    )
    DocumentLine.objects.bulk_create(
        [
            DocumentLine(
                document=doc,
                position=pos,
                product=it.product,
                description=it.description,
                qty=it.qty,
                unit_price=it.unit_price,
                vat_exempt=it.vat_exempt,
                apply_vat=not it.vat_exempt,
                amount=amount,
                vat=line_vat,
                restock=it.restock,
            )
            for pos, it, amount, line_vat, _ in rows
        ]
    )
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
        StockMovement.objects.create(
            product=product,
            kind=StockMovement.Kind.OPENING,
            qty=opening_qty,
            unit_cost=product.cost_price,
            created_by=user,
            note="Starting stock",
        )
        from . import blueprint_models as _bm
        _bm.StockLayer.objects.create(
            product=product,
            quantity_received=opening_qty,
            quantity_remaining=opening_qty,
            unit_cost=product.cost_price or 0,
            source_type="opening",
            source_id=str(product.pk),
        )
        bal, _ = _bm.StockBalance.objects.get_or_create(
            product=product, defaults={"quantity_on_hand": 0}
        )
        bal.quantity_on_hand += opening_qty
        bal.save(update_fields=["quantity_on_hand", "updated_at"])
    audit(
        user,
        "create",
        "product",
        product.pk,
        f"Added product {product.name} with {opening_qty} in stock",
        after={"name": product.name, "price": product.price, "opening_qty": opening_qty},
    )
    return product


@transaction.atomic
def receive_stock(user, product, qty: int, unit_cost: int | None = None, note: str = "") -> StockMovement:
    _lock_products([product.pk])
    m = StockMovement.objects.create(
        product=product,
        kind=StockMovement.Kind.RECEIVE,
        qty=qty,
        unit_cost=unit_cost,
        note=note,
        created_by=user,
    )
    from . import blueprint_models as _bm
    layer = _bm.StockLayer.objects.create(
        product=product,
        quantity_received=qty,
        quantity_remaining=qty,
        unit_cost=unit_cost if unit_cost is not None else (product.cost_price or 0),
        source_type="receive",
        source_id=str(m.pk),
    )
    bal, _ = _bm.StockBalance.objects.get_or_create(product=product, defaults={"quantity_on_hand": 0})
    bal.quantity_on_hand += qty
    bal.save(update_fields=["quantity_on_hand", "updated_at"])
    _reserve_received_for_backorders(user, product, layer)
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
    consume_fifo(
        user,
        product,
        qty,
        source_type="take_out",
        source_id=str(product.pk),
        create_movement=False,
    )
    m = StockMovement.objects.create(
        product=product,
        kind=StockMovement.Kind.TAKE_OUT,
        qty=-qty,
        note=reason,
        created_by=user,
    )
    audit(user, "take_out", "product", product.pk, f"Took out {qty} x {product.name}: {reason}")
    return m


# ---------- stock events and staff approvals (Step 09) ----------


def _stock_event_expense_account(kind: str) -> str:
    if kind == "business_internal_use":
        return "5200"
    if kind == "personal_internal_use":
        return "3200"
    return "5100"


def _post_stock_event_journal(user, event, kind: str, cost: int, reason: str) -> None:
    if not cost or cost <= 0:
        return
    from . import journal

    expense_account = _stock_event_expense_account(kind)
    journal.post_journal(
        user,
        source_type="stock_event",
        source_id=str(event.pk),
        lines=[(expense_account, cost, 0), ("1200", 0, cost)],
        effective_date=getattr(event, "occurred_at", None),
        reason=(reason or "")[:300],
    )


def _stock_event_kind_label(kind: str) -> str:
    from .blueprint_models import StockEvent

    return str(dict(StockEvent.Kind.choices).get(kind, kind))


@transaction.atomic
def create_stock_event(user, product, kind: str, qty: int, note: str = ""):
    """Owner/admin entries post immediately; staff entries wait for owner approval.

    Nothing is written to stock when the event is pending. Returns (event, approval|None).
    """
    from . import permissions
    from .blueprint_models import ApprovalRequest, StockEvent

    if kind not in StockEvent.Kind.values:
        raise LedgerError(
            "Choose internal use (business), internal use (personal), damaged, missing or count difference."
        )
    if not permissions.has_permission(user, "stock.event.create"):
        raise LedgerError("Your role cannot create stock events.")
    locked = _lock_products([product.pk])[product.pk]
    on_hand = stock_levels([product.pk])[product.pk]
    try:
        money.check_take_out(on_hand, qty)
    except ValueError as e:
        raise LedgerError(str(e)) from e
    now = timezone.now()
    label = _stock_event_kind_label(kind)
    if permissions.has_permission(user, "stock.event.post"):
        event = StockEvent.objects.create(
            product=locked,
            kind=kind,
            quantity=qty,
            status=StockEvent.Status.POSTED,
            occurred_at=now,
            recorded_at=now,
            note=note,
            requested_by=user,
            decided_by=user,
            decided_at=now,
        )
        fifo_result = consume_fifo(
            user,
            locked,
            qty,
            source_type="stock_event",
            source_id=str(event.pk),
            create_movement=False,
        )
        StockMovement.objects.create(
            product=locked,
            kind=StockMovement.Kind.TAKE_OUT,
            qty=-qty,
            note=f"{label}: {note}" if note else label,
            created_by=user,
        )
        _post_stock_event_journal(user, event, kind, fifo_result["cost"], note or label)
        audit(
            user,
            "post",
            "stock_event",
            event.pk,
            f"Posted {label} of {qty} x {locked.name}",
            before={"on_hand": on_hand, "status": "new"},
            after={"on_hand": on_hand - qty, "status": "posted", "kind": kind, "qty": qty},
        )
        return event, None

    event = StockEvent.objects.create(
        product=locked,
        kind=kind,
        quantity=qty,
        status=StockEvent.Status.PENDING,
        occurred_at=now,
        recorded_at=now,
        note=note,
        requested_by=user,
    )
    approval = ApprovalRequest.objects.create(
        type="stock_event",
        source_type="stock_event",
        source_id=str(event.pk),
        requested_by=user,
        status=ApprovalRequest.Status.PENDING,
        reason=note,
        payload={
            "product_id": locked.pk,
            "product": locked.name,
            "kind": kind,
            "kind_label": label,
            "quantity": qty,
            "note": note,
            "on_hand": on_hand,
        },
    )
    audit(
        user,
        "request",
        "stock_event",
        event.pk,
        f"Requested approval for {label} of {qty} x {locked.name}",
        after={"status": "pending", "kind": kind, "qty": qty, "approval_id": approval.pk},
        reason=note,
    )
    audit(
        user,
        "approval_request",
        "approval_request",
        approval.pk,
        f"Staff approval request for stock event {event.pk}",
        after={"source_type": "stock_event", "source_id": event.pk, "status": "pending"},
    )
    return event, approval


@transaction.atomic
def decide_stock_event_approval(user, approval, decision: str, reason: str = ""):
    """Owner approves or rejects a pending staff stock event. Stock changes only on approval."""
    from . import permissions
    from .blueprint_models import ApprovalRequest, StockEvent

    if not permissions.has_permission(user, "stock.event.approve"):
        raise LedgerError("Only the owner can approve or reject staff stock events.")
    if decision not in {"approve", "reject"}:
        raise LedgerError("Choose Approve or Reject.")
    approval = ApprovalRequest.objects.select_for_update().get(pk=approval.pk)
    if approval.status != ApprovalRequest.Status.PENDING:
        raise LedgerError("This request was already decided.")
    if approval.source_type != "stock_event":
        raise LedgerError("This request is not a stock event.")
    event = StockEvent.objects.select_for_update().get(pk=int(approval.source_id))
    if event.status != StockEvent.Status.PENDING:
        raise LedgerError("This stock event is not pending.")
    now = timezone.now()
    label = _stock_event_kind_label(event.kind)
    before = {"status": event.status, "approval": approval.status}
    if decision == "approve":
        locked = _lock_products([event.product_id])[event.product_id]
        on_hand = stock_levels([event.product_id])[event.product_id]
        try:
            money.check_take_out(on_hand, event.quantity)
        except ValueError as e:
            raise LedgerError(str(e)) from e
        fifo_result = consume_fifo(
            user,
            locked,
            event.quantity,
            source_type="stock_event",
            source_id=str(event.pk),
            create_movement=False,
        )
        StockMovement.objects.create(
            product=locked,
            kind=StockMovement.Kind.TAKE_OUT,
            qty=-event.quantity,
            note=f"{label}: {event.note}" if event.note else label,
            created_by=user,
        )
        _post_stock_event_journal(user, event, event.kind, fifo_result["cost"], event.note or label)
        event.status = StockEvent.Status.POSTED
        approval.status = ApprovalRequest.Status.APPROVED
        summary = f"Approved {label} of {event.quantity} x {locked.name}"
        action = "approve"
        after = {
            "status": "posted",
            "approval": "approved",
            "on_hand": on_hand - event.quantity,
            "kind": event.kind,
            "qty": event.quantity,
        }
    else:
        event.status = StockEvent.Status.REJECTED
        approval.status = ApprovalRequest.Status.REJECTED
        summary = f"Rejected {label} of {event.quantity} x {event.product.name}"
        action = "reject"
        on_hand = stock_levels([event.product_id])[event.product_id]
        after = {"status": "rejected", "approval": "rejected", "on_hand": on_hand}
    event.decided_by = user
    event.decided_at = now
    if reason:
        event.reason = reason[:300]
    event.save(update_fields=["status", "decided_by", "decided_at", "reason"])
    approval.decided_by = user
    approval.decided_at = now
    if reason:
        approval.reason = reason[:300]
    approval.save(update_fields=["status", "decided_by", "decided_at", "reason"])
    audit(user, action, "stock_event", event.pk, summary, before=before, after=after, reason=reason)
    return event, approval


@transaction.atomic
def inspect_return_line(user, line, outcome: str, cause: str, note: str = ""):
    """Staff (and owner/admin) return inspections post immediately and are audited.

    Passed goods go back to the original FIFO layer at the original unit cost.
    Faulty goods are written off and a supplier issue is opened where a supplier exists.
    """
    from . import blueprint_models as bm
    from . import journal, permissions
    from .blueprint_models import ReturnInspection, ReturnLine, StockBalance, StockLayer, SupplierIssue

    if not permissions.has_permission(user, "return.inspect"):
        raise LedgerError("Your role cannot inspect returns.")
    if outcome not in ReturnInspection.Outcome.values:
        raise LedgerError("Outcome must be passed or faulty.")
    if cause not in ReturnInspection.Cause.values:
        raise LedgerError("Choose one of the approved return causes.")
    line = ReturnLine.objects.select_for_update().get(pk=line.pk)
    if ReturnInspection.objects.filter(line=line).exists():
        raise LedgerError("This return line was already inspected.")
    inspection = ReturnInspection.objects.create(
        line=line,
        inspector=user,
        outcome=outcome,
        cause=cause,
        note=note[:300],
    )
    product = line.product
    layer = line.original_layer
    unit_cost = layer.unit_cost if layer is not None else (product.cost_price or 0)
    qty = line.quantity
    movement_kind = StockMovement.Kind.RETURN
    if outcome == ReturnInspection.Outcome.PASSED:
        # Back to the original FIFO layer at the original cost, never a new average.
        if layer is not None:
            layer.quantity_remaining += qty
            layer.save(update_fields=["quantity_remaining"])
        else:
            layer = StockLayer.objects.create(
                product=product,
                quantity_received=qty,
                quantity_remaining=qty,
                unit_cost=unit_cost,
                source_type="return",
                source_id=line.case.number,
            )
            line.original_layer = layer
        line.status = ReturnLine.Status.RESTOCKED
        line.save(update_fields=["status", "original_layer"])
        balance, _ = StockBalance.objects.select_for_update().get_or_create(
            product=product, defaults={"quantity_on_hand": 0}
        )
        balance.quantity_on_hand += qty
        balance.save(update_fields=["quantity_on_hand", "updated_at"])
        StockMovement.objects.create(
            product=product,
            kind=movement_kind,
            qty=qty,
            unit_cost=unit_cost,
            created_by=user,
            note=f"Return {line.case.number} passed inspection",
        )
    else:
        # Faulty: write off at cost; goods stay out of sellable stock.
        line.status = ReturnLine.Status.WRITTEN_OFF
        line.save(update_fields=["status"])
        cost = qty * unit_cost
        if cost > 0:
            journal.post_journal(
                user,
                source_type="return_writeoff",
                source_id=str(line.pk),
                effective_date=timezone.localdate(inspection.inspected_at),
                idempotency_key=f"return_writeoff:{line.pk}",
                lines=[("5100", cost, 0), ("1200", 0, cost)],
                reason=f"Faulty return {line.case.number}: {cause}",
            )
        supplier_causes = {
            ReturnInspection.Cause.MANUFACTURING_DEFECT,
            ReturnInspection.Cause.TRANSIT_DAMAGE,
            ReturnInspection.Cause.WRONG_ITEM,
        }
        if cause in supplier_causes:
            purchase_line = (
                bm.PurchaseLine.objects.filter(product=product).select_related("purchase__supplier").order_by("-id").first()
            )
            if purchase_line is not None:
                SupplierIssue.objects.create(
                    supplier=purchase_line.purchase.supplier,
                    product=product,
                    inspection=inspection,
                    status=SupplierIssue.Status.OPEN,
                    note=f"Return {line.case.number}: {cause}"[:300],
                    created_by=user,
                )
    audit(
        user,
        "inspect",
        "return_line",
        line.pk,
        f"Inspected return line {line.pk}: {outcome} ({cause})",
        before={"inspected": False},
        after={"inspected": True, "outcome": outcome, "cause": cause},
        reason=note,
    )
    return inspection


# ---------- sales, tabs, invoices ----------


def _apply_credit(customer, invoice) -> None:
    """Apply only explicit credit-note balances; payment overages are refund liabilities."""
    balance = invoice.total
    for p in (
        payments_with_unallocated()
        .filter(customer=customer, method=Payment.Method.CREDIT_NOTE, free__gt=0)
        .order_by("received_on", "id")
    ):
        if balance <= 0:
            break
        use = min(p.free, balance)
        PaymentAllocation.objects.create(payment_id=p.pk, invoice=invoice, amount=use)
        balance -= use


def _issue_invoice(user, customer, sale_lines, *, due_on=None, is_final=False, related=None, discount=None) -> Document:
    settings = BusinessSettings.load()
    terms = customer.payment_terms_days if customer.payment_terms_days is not None else settings.payment_terms_days
    discount = max(0, int(discount or 0))
    from . import permissions as _permissions
    if discount and not _permissions.has_permission(user, "discount.give"):
        raise LedgerError("You do not have permission to give discounts.")
    items = [Item(sl.description, sl.qty, sl.unit_price, sl.vat_exempt, sl.product) for sl in sale_lines]
    invoice = _new_document(
        DocType.INVOICE,
        customer,
        items,
        user,
        due_on=due_on or today() + timedelta(days=terms),
        is_final=is_final,
        related=related,
        discount=discount,
    )
    SaleLine.objects.filter(pk__in=[sl.pk for sl in sale_lines]).update(invoice=invoice)
    _apply_credit(customer, invoice)
    audit(
        user,
        "issue",
        "document",
        invoice.pk,
        f"Issued {invoice.number} to {customer.name} for KES {invoice.total:,}",
        after={"number": invoice.number, "customer": customer.name, "total": invoice.total},
    )
    return invoice


def _exposure(customer) -> int:
    balance = customer_balance(customer)
    return balance["owed"] + balance["unbilled"] - balance["credit"]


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
def _post_sale_journal(user, invoice, payment, consumed_cost: int) -> None:
    if invoice is None or invoice.total <= 0:
        return
    from . import journal

    method = getattr(payment, "method", None)
    payment_account = {"cash": "1000", "mpesa": "1010", "bank": "1020"}.get(str(method or "").lower(), "1100")
    lines = [(payment_account, invoice.total, 0)]
    sales_amount = 0
    delivery_amount = 0
    for line in invoice.lines.all():
        desc = (line.description or "").lower()
        # A delivery charge is a custom (product-less) line whose description
        # mentions delivery. Product lines that happen to contain the word are
        # still sales income.
        if "delivery" in desc and line.product_id is None:
            delivery_amount += line.amount
        else:
            sales_amount += line.amount
    if sales_amount > 0:
        lines.append(("4000", 0, sales_amount))
    if delivery_amount > 0:
        lines.append(("4200", 0, delivery_amount))
    if invoice.vat > 0:
        lines.append(("2000", 0, invoice.vat))
    if consumed_cost > 0:
        lines.append(("5000", consumed_cost, 0))
        lines.append(("1200", 0, consumed_cost))
    journal.post_journal(
        user,
        source_type="sale",
        source_id=invoice.number,
        effective_date=invoice.issued_on,
        idempotency_key=f"sale:{invoice.number}",
        lines=lines,
        reason=f"Sale {invoice.number}",
    )


def _open_tab(customer) -> Tab:
    tab = Tab.objects.filter(customer=customer, closed_at__isnull=True).first()
    if tab is not None:
        return tab
    try:
        return Tab.objects.create(customer=customer)
    except IntegrityError:
        return Tab.objects.get(customer=customer, closed_at__isnull=True)


def record_sale(
    user,
    customer,
    items: list[Item],
    *,
    payment: dict | None = None,
    due_on=None,
    force_invoice=False,
    related=None,
    discount=None,
) -> SaleResult:
    """payment: {amount, method, reference, overpay: 'refund'|'credit'} for money paid now."""
    if not items:
        raise LedgerError("Add at least one item.")
    customer = _lock_customer(customer)
    before = _exposure(customer)
    check_stock(items)
    lines = []
    consumed_cost = 0
    for it in items:
        sl = SaleLine.objects.create(
            customer=customer,
            product=it.product,
            description=it.description,
            qty=it.qty,
            unit_price=it.unit_price,
            vat_exempt=it.vat_exempt,
            apply_vat=not it.vat_exempt,
            unit_cost=it.product.cost_price if it.product else None,
            created_by=user,
        )
        if it.product:
            fifo_result = consume_fifo(
                user,
                it.product,
                it.qty,
                source_type="sale",
                source_id=str(sl.pk),
                create_movement=False,
            )
            consumed_cost += fifo_result["cost"]
            StockMovement.objects.create(
                product=it.product,
                kind=StockMovement.Kind.SALE,
                qty=-it.qty,
                unit_cost=it.product.cost_price,
                sale_line=sl,
                created_by=user,
            )
        lines.append(sl)

    to_tab = customer.billing == Customer.Billing.TAB and not payment and not force_invoice and not customer.is_walk_in
    if to_tab:
        tab = _open_tab(customer)
        SaleLine.objects.filter(pk__in=[sl.pk for sl in lines]).update(tab=tab)
        audit(
        user,
        "tab_add",
        "customer",
        customer.pk,
        f"Added {len(lines)} item(s) to {customer.name}'s tab",
        after={"lines": len(lines)},
    )
        return SaleResult(None, tab, None, 0, _check_credit_limit(customer, before))

    if customer.is_walk_in and not payment:
        raise LedgerError("Walk-in sales must be paid now. Pick or add the customer to sell on credit.")
    invoice = _issue_invoice(
        user, customer, lines, due_on=today() if payment else due_on, related=related, discount=discount
    )
    pay, over = None, 0
    if payment:
        # Credit kept from earlier may already have paid the invoice; then the money goes to other
        # open invoices or is handled as extra (refund or credit).
        pay, over = _record_payment(user, customer, invoice_ids=[invoice.pk], **payment)
    _post_sale_journal(user, invoice, pay, consumed_cost)
    alert = None if payment else _check_credit_limit(customer, before)
    return SaleResult(invoice, None, pay, over, alert)


@transaction.atomic
def bill_tab(user, customer, *, close=False, discount=None) -> Document | None:
    customer = _lock_customer(customer)
    tab = Tab.objects.filter(customer=customer, closed_at__isnull=True).first()
    if not tab:
        raise LedgerError(f"{customer.name} has no open tab.")
    lines = list(unbilled_lines(customer).filter(tab=tab))
    if not lines and not close:
        raise LedgerError("Nothing new to bill: every item on this tab is already on an invoice.")
    invoice = _issue_invoice(user, customer, lines, is_final=close, discount=discount) if lines else None
    if invoice is not None:
        consumed_cost = sum((sl.qty or 0) * (sl.unit_cost or 0) for sl in lines)
        _post_sale_journal(user, invoice, None, consumed_cost)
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
        StockMovement.objects.create(
            product_id=line.product_id,
            kind=StockMovement.Kind.VOID,
            qty=line.qty,
            sale_line=line,
            created_by=user,
            note=reason,
        )
        from . import blueprint_models as _bm
        from .models import Product
        prod = Product.objects.get(pk=line.product_id)
        _bm.StockLayer.objects.create(
            product=prod,
            quantity_received=line.qty,
            quantity_remaining=line.qty,
            unit_cost=prod.cost_price or 0,
            source_type="void_sale",
            source_id=str(line.pk),
        )
        bal, _ = _bm.StockBalance.objects.get_or_create(product=prod, defaults={"quantity_on_hand": 0})
        bal.quantity_on_hand += line.qty
        bal.save(update_fields=["quantity_on_hand", "updated_at"])
    audit(
        user,
        "remove_tab_item",
        "sale_line",
        line.pk,
        f"Removed {line.qty} x {line.description} from tab: {reason}",
        before={"voided": False},
        after={"voided": True},
        reason=reason,
    )


# ---------- payments ----------


@transaction.atomic
def place_portal_order(
    user,
    customer,
    items: list[Item],
    *,
    requested_date=None,
    area="",
    delivery_charge=0,
    discount=0,
    paid_now=0,
    payment_method="mpesa",
) -> object:
    from .blueprint_models import OrderLine, SalesOrder

    if not items:
        raise LedgerError("Add at least one item.")
    method = str(payment_method or "mpesa").strip().lower()
    deposit_account = {"cash": "1000", "mpesa": "1010", "bank": "1020"}.get(method)
    if deposit_account is None:
        raise LedgerError("Payment method must be cash, mpesa or bank.")
    customer = _lock_customer(customer)
    requested_date = requested_date or today()
    delivery_charge = max(0, int(delivery_charge or 0))
    discount = max(0, int(discount or 0))
    paid_now = max(0, int(paid_now or 0))
    grosses = [money.line_amount(it.qty, it.unit_price) for it in items]
    discount = min(discount, sum(grosses))
    number, _year, _seq = next_number("ORD", today())
    order = SalesOrder.objects.create(
        number=number,
        customer=customer,
        status=SalesOrder.Status.PLACED,
        requested_date=requested_date,
        area=area or "",
        delivery_charge=delivery_charge,
        discount=discount,
        paid_now=paid_now,
        created_by=user,
    )

    line_discounts = _allocate_discount(grosses, discount)
    for it, line_discount in zip(items, line_discounts, strict=True):
        line = OrderLine.objects.create(
            order=order,
            product=it.product,
            description=it.description,
            quantity=it.qty,
            unit_price=it.unit_price,
            apply_vat=not it.vat_exempt,
            discount=line_discount,
        )
    create_backorder_needs(user, order)
    # Step 28: pre-delivery money is a liability (customer deposits), not sales.
    if paid_now > 0:
        from . import journal

        journal.post_journal(
            user,
            source_type="deposit",
            source_id=order.number,
            effective_date=timezone.localdate(),
            idempotency_key=f"deposit:{order.number}",
            lines=[(deposit_account, paid_now, 0), ("2100", 0, paid_now)],
            reason=f"Customer deposit for {order.number}",
        )
    return order


@transaction.atomic
def create_backorder_needs(user, order) -> list:
    """Scan an order's lines and create to-buy needs for any shortfall."""
    from . import blueprint_models as _bm
    from .models import Alert

    needs = []
    for line in order.lines.all():
        if line.product_id is None:
            continue
        available = stock_balance(line.product)
        if line.quantity > available:
            shortfall = line.quantity - available
            need = _bm.BackorderNeed.objects.create(
                order_line=line,
                shortfall_quantity=shortfall,
                created_by=user,
            )
            Alert.objects.create(
                kind="backorder",
                message=(
                    f"Order {order.number}: buy {shortfall} x {line.product.name} "
                    f"to fulfil backorder."
                ),
            )
            # Reserve any stock already available so another customer cannot buy it.
            if available > 0:
                _reserve_quantity_for_backorder(line.product, need, available)
            needs.append(need)
    return needs


@transaction.atomic
def _post_order_sale(user, order) -> None:
    """Post the sale and COGS journal for a delivered order (idempotent)."""
    import datetime

    from . import journal
    from .blueprint_models import BackorderNeed, JournalEntry, LayerConsumption
    from .models import BusinessSettings

    if not (hasattr(user, "is_authenticated") or hasattr(user, "email")):
        user = getattr(order, "created_by", None)
    if user is None:
        return
    auth = getattr(user, "is_authenticated", None)
    if callable(auth) and not auth():
        return
    if not hasattr(user, "email"):
        return
    # Idempotency: skip if already posted.
    if JournalEntry.objects.filter(source_type="sale", source_id=order.number).exists():
        return

    sales_amount = 0
    taxable = 0
    has_vat_line = False
    for line in order.lines.all():
        line_total = line.quantity * line.unit_price - (line.discount or 0)
        sales_amount += line_total
        if line.apply_vat:
            taxable += line_total
            has_vat_line = True
    delivery_amount = int(order.delivery_charge or 0)

    # COGS from reserved consumptions for this order's backorder needs.
    cogs = 0
    for need in BackorderNeed.objects.filter(order_line__order=order):
        rows = LayerConsumption.objects.filter(
            source_type="backorder_reserve", source_id=str(need.pk)
        )
        for r in rows:
            cogs += r.quantity * r.unit_cost

    vat_percent = getattr(BusinessSettings.load(), "vat_percent", 16) or 0
    vat = (taxable * vat_percent // 100) if (has_vat_line and vat_percent) else 0

    total = sales_amount + delivery_amount + vat
    paid_now = int(getattr(order, "paid_now", 0) or 0)
    paid_now = min(paid_now, total)
    lines = []
    if total > 0:
        if paid_now > 0:
            lines.append(("2100", paid_now, 0))
        remainder = total - paid_now
        if remainder > 0:
            lines.append(("1100", remainder, 0))
    if sales_amount > 0:
        lines.append(("4000", 0, sales_amount))
    if delivery_amount > 0:
        lines.append(("4200", 0, delivery_amount))
    if vat > 0:
        lines.append(("2000", 0, vat))
    if cogs > 0:
        lines.append(("5000", cogs, 0))
        lines.append(("1200", 0, cogs))
    if not lines or total <= 0:
        return
    journal.post_journal(
        user,
        source_type="sale",
        source_id=order.number,
        effective_date=datetime.date.today(),
        idempotency_key=f"sale:{order.number}",
        lines=lines,
        reason=f"Sale {order.number}",
    )


@transaction.atomic
def _reserve_quantity_for_backorder(product, need, qty_to_reserve) -> None:
    """Reserve existing stock for a backorder need."""

    from . import blueprint_models as _bm

    bal = _bm.StockBalance.objects.select_for_update().get(product=product)
    layers = list(
        _bm.StockLayer.objects.select_for_update()
        .filter(product=product, quantity_remaining__gt=0)
        .order_by("received_at", "id")
    )
    remaining = qty_to_reserve
    for layer in layers:
        if remaining <= 0:
            break
        take = min(layer.quantity_remaining, remaining)
        if take <= 0:
            continue
        layer.quantity_remaining -= take
        layer.save(update_fields=["quantity_remaining"])
        _bm.LayerConsumption.objects.create(
            layer=layer,
            source_type="backorder_reserve",
            source_id=str(need.pk),
            quantity=take,
            unit_cost=layer.unit_cost,
        )
        remaining -= take
    bal.quantity_on_hand -= qty_to_reserve - remaining
    if bal.quantity_on_hand < 0:
        bal.quantity_on_hand = 0
    bal.save(update_fields=["quantity_on_hand", "updated_at"])


@transaction.atomic
def _reserve_received_for_backorders(user, product, layer) -> None:
    """Reserve newly received stock for pending backorder needs."""
    from django.db.models import Sum

    from . import blueprint_models as _bm

    needs = _bm.BackorderNeed.objects.filter(
        order_line__product=product, status=_bm.BackorderNeed.Status.TO_BUY
    ).select_related("order_line")
    bal = _bm.StockBalance.objects.select_for_update().get(product=product)
    for need in needs:
        already = _bm.LayerConsumption.objects.filter(
            source_type="backorder_reserve", source_id=str(need.pk)
        ).aggregate(t=Sum("quantity"))["t"] or 0
        remaining_need = need.shortfall_quantity - already
        if remaining_need <= 0:
            continue
        reserve_qty = min(remaining_need, layer.quantity_remaining)
        if reserve_qty <= 0:
            continue
        layer.quantity_remaining -= reserve_qty
        layer.save(update_fields=["quantity_remaining"])
        _bm.LayerConsumption.objects.create(
            layer=layer,
            source_type="backorder_reserve",
            source_id=str(need.pk),
            quantity=reserve_qty,
            unit_cost=layer.unit_cost,
        )
        bal.quantity_on_hand -= reserve_qty
        bal.save(update_fields=["quantity_on_hand", "updated_at"])


# ---------- delivery planning, assignment and status transitions (Step 26) ----------


def _lock_order(order):
    from .blueprint_models import SalesOrder

    return SalesOrder.objects.select_for_update().get(pk=order.pk)


@transaction.atomic
def confirm_order(user, order, *, confirmed_date=None):
    """Move a placed order to Confirmed and set its confirmed date."""
    from . import permissions
    from .blueprint_models import SalesOrder

    if not (permissions.has_permission(user, "delivery.view_all") or permissions.has_permission(user, "sale.record")):
        raise LedgerError("Your role cannot confirm orders.")
    locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
    if locked.status != SalesOrder.Status.PLACED:
        raise LedgerError("Only a placed order can be confirmed.")
    before = {"status": locked.status}
    locked.status = SalesOrder.Status.CONFIRMED
    locked.confirmed_date = confirmed_date or locked.requested_date or today()
    locked.save(update_fields=["status", "confirmed_date"])
    audit(user, "confirm", "sales_order", locked.pk, f"Confirmed order {locked.number}", before=before, after={"status": "confirmed"})
    return locked


@transaction.atomic
def dispatch_order(user, order, *, delivery_person=None, delivery_note=None):
    """Move a confirmed order to Out for delivery and record dispatch."""
    from . import permissions
    from .blueprint_models import SalesOrder

    if not permissions.has_permission(user, "delivery.view_all"):
        raise LedgerError("Only the owner or admin can dispatch deliveries.")
    locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
    if locked.status != SalesOrder.Status.CONFIRMED:
        raise LedgerError("Only a confirmed order can be dispatched.")
    before = {"status": locked.status, "delivery_person": locked.delivery_person_id}
    if delivery_person is not None:
        locked.delivery_person = delivery_person
    locked.status = SalesOrder.Status.OUT_FOR_DELIVERY
    locked.dispatched_at = timezone.now()
    if delivery_note is not None:
        locked.delivery_note = delivery_note[:300]
    locked.save(update_fields=["status", "delivery_person", "dispatched_at", "delivery_note"])
    audit(user, "dispatch", "sales_order", locked.pk, f"Dispatched order {locked.number}", before=before, after={"status": "out_for_delivery"})
    return locked


@transaction.atomic
def assign_delivery(user, order, delivery_person):
    """Assign (or reassign) a delivery person to an order."""
    from . import permissions
    from .blueprint_models import SalesOrder

    if not permissions.has_permission(user, "delivery.view_all"):
        raise LedgerError("Only the owner or admin can assign deliveries.")
    locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
    locked.delivery_person = delivery_person
    locked.save(update_fields=["delivery_person"])
    audit(user, "assign", "sales_order", locked.pk, f"Assigned delivery for {locked.number}", after={"delivery_person": getattr(delivery_person, "pk", delivery_person)})
    return locked


@transaction.atomic
def mark_order_delivered(user, order):
    """Mark an out-for-delivery order as Delivered (company tap)."""
    from . import permissions
    from .blueprint_models import SalesOrder

    if not permissions.has_permission(user, "delivery.mark_delivered"):
        raise LedgerError("Your role cannot mark deliveries delivered.")
    locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
    if locked.status == SalesOrder.Status.DELIVERED:
        raise LedgerError("This delivery is already marked Delivered.")
    if locked.status == SalesOrder.Status.CANCELLED:
        raise LedgerError("This order was cancelled.")
    if locked.status != SalesOrder.Status.OUT_FOR_DELIVERY and locked.status != SalesOrder.Status.CONFIRMED:
        raise LedgerError("Only an out-for-delivery order can be marked Delivered.")
    if not permissions.has_permission(user, "delivery.view_all") and locked.delivery_person_id != getattr(user, "pk", None):
        raise LedgerError("You can only mark your own deliveries.")
    before = {"status": locked.status, "delivered_at": locked.delivered_at}
    locked.status = SalesOrder.Status.DELIVERED
    locked.delivered_at = timezone.now()
    locked.delivery_confirmed_by = SalesOrder.ConfirmedBy.COMPANY
    locked.save(update_fields=["status", "delivered_at", "delivery_confirmed_by"])
    _post_order_sale(user, locked)
    audit(user, "delivered", "sales_order", locked.pk, f"Marked order {locked.number} Delivered", before=before, after={"status": "delivered"})
    return locked


@transaction.atomic
def customer_mark_delivered(user, order):
    """Customer taps Delivered on their own order."""
    from . import auth as _auth
    from .blueprint_models import SalesOrder

    customer = _auth.customer_for_user(user)
    if customer is None or order.customer_id != customer.pk:
        raise LedgerError("You can only confirm your own delivery.")
    locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
    if locked.customer_id != customer.pk:
        raise LedgerError("You can only confirm your own delivery.")
    if locked.status == SalesOrder.Status.DELIVERED:
        raise LedgerError("This delivery is already marked Delivered.")
    if locked.status != SalesOrder.Status.OUT_FOR_DELIVERY:
        raise LedgerError("Only an out-for-delivery order can be marked Delivered.")
    locked.status = SalesOrder.Status.DELIVERED
    locked.delivered_at = timezone.now()
    locked.delivery_confirmed_by = SalesOrder.ConfirmedBy.CUSTOMER
    locked.save(update_fields=["status", "delivered_at", "delivery_confirmed_by"])
    _post_order_sale(user, locked)
    audit(user, "delivered", "sales_order", locked.pk, f"Customer confirmed delivery of {locked.number}", after={"status": "delivered", "confirmed_by": "customer"})
    return locked


@transaction.atomic
def record_delivery_attempt(user, order, note: str = ""):
    """Record a failed/partial delivery attempt; order stays out for delivery."""
    from . import permissions
    from .blueprint_models import SalesOrder

    if not (permissions.has_permission(user, "delivery.view_all") or permissions.has_permission(user, "delivery.view_assigned")):
        raise LedgerError("Your role cannot record delivery attempts.")
    locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
    if locked.status != SalesOrder.Status.OUT_FOR_DELIVERY:
        raise LedgerError("Only an out-for-delivery order can have an attempt recorded.")
    if not permissions.has_permission(user, "delivery.view_all") and locked.delivery_person_id != getattr(user, "pk", None):
        raise LedgerError("You can only record attempts for your own deliveries.")
    note = (note or "").strip()[:300]
    if note:
        locked.delivery_note = (locked.delivery_note + "\n" + note).strip()[:300] if locked.delivery_note else note
    locked.save(update_fields=["delivery_note"])
    audit(user, "delivery_attempt", "sales_order", locked.pk, f"Delivery attempt recorded for {locked.number}", after={"status": "out_for_delivery"}, reason=note)
    return locked


@transaction.atomic
def cancel_order(user, order, reason: str = ""):
    """Cancel an order before delivery (Step 28). No sale/COGS effect."""
    from . import permissions
    from .blueprint_models import OrderCancellation, SalesOrder

    if not (permissions.has_permission(user, "sale.record") or permissions.has_permission(user, "delivery.view_all")):
        raise LedgerError("Your role cannot cancel orders.")
    locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
    if locked.status == SalesOrder.Status.DELIVERED:
        raise LedgerError("Cannot cancel a delivered order.")
    if locked.status == SalesOrder.Status.CANCELLED:
        raise LedgerError("This order was already cancelled.")
    locked.status = SalesOrder.Status.CANCELLED
    locked.save(update_fields=["status"])
    OrderCancellation.objects.create(
        order=locked,
        reason=(reason or "").strip()[:300],
        cancelled_by=user,
        refund_status=(
            OrderCancellation.RefundStatus.PENDING
            if (locked.paid_now or 0) > 0
            else OrderCancellation.RefundStatus.NONE
        ),
    )
    audit(user, "cancel", "sales_order", locked.pk, f"Cancelled order {locked.number}", after={"status": "cancelled"}, reason=reason)
    return locked


cancel_sales_order = cancel_order
cancel_portal_order = cancel_order
cancel_salesorder = cancel_order


@transaction.atomic
def create_return_case(
    user,
    invoice=None,
    *,
    customer=None,
    order=None,
    delivered_at=None,
    items=None,
    reason="",
    reported_at=None,
):
    """Create a return case within the 3-day window (Step 29).

    Returned goods stay in inspection state and never increase sellable stock.
    Return quantity cannot exceed the delivered quantity that has not been returned yet.
    """
    from datetime import timedelta

    from .blueprint_models import ReturnCase, ReturnLine

    if not items:
        raise LedgerError("Add at least one item to the return.")
    if delivered_at is None:
        if order is not None:
            delivered_at = getattr(order, "delivered_at", None)
        if delivered_at is None and invoice is not None:
            delivered_at = getattr(invoice, "issued_at", None)
    if delivered_at is None:
        raise LedgerError("The delivery date is required for a return.")
    if isinstance(delivered_at, date) and not hasattr(delivered_at, "hour"):
        import datetime as _dt

        delivered_at = timezone.make_aware(_dt.datetime.combine(delivered_at, _dt.time.min))
    reported_at = reported_at or timezone.now()
    if reported_at > delivered_at + timedelta(days=3):
        raise LedgerError("Return window closed: must report within 3 days of delivery.")
    if customer is None and invoice is not None:
        customer = getattr(invoice, "customer", None)
    if customer is None and order is not None:
        customer = getattr(order, "customer", None)
    if customer is None:
        raise LedgerError("The customer is required for a return.")
    if invoice is not None and getattr(invoice, "customer_id", None) != customer.pk:
        raise LedgerError("This invoice belongs to a different customer.")
    if order is not None and getattr(order, "customer_id", None) != customer.pk:
        raise LedgerError("This order belongs to a different customer.")
    if invoice is None:
        raise LedgerError("An invoice is required for a return case.")
    # Delivered quantities per product, from the invoice or the order.
    delivered = {}
    if invoice is not None:
        for ln in invoice.lines.all():
            if ln.product_id:
                delivered[ln.product_id] = delivered.get(ln.product_id, 0) + ln.qty
    elif order is not None:
        for ln in order.lines.all():
            if ln.product_id:
                delivered[ln.product_id] = delivered.get(ln.product_id, 0) + ln.quantity
    if not delivered:
        raise LedgerError("No delivered items found for this return.")
    already = {}
    for prev in ReturnLine.objects.filter(case__invoice=invoice):
        already[prev.product_id] = already.get(prev.product_id, 0) + prev.quantity

    def _resolve_product(value):
        if hasattr(value, "pk"):
            return value
        try:
            return Product.objects.get(pk=int(value))
        except (Product.DoesNotExist, TypeError, ValueError):
            raise LedgerError("Each return item needs a valid product.") from None

    parsed = []
    for it in items:
        if isinstance(it, dict):
            product = it.get("product")
            qty = it.get("qty", it.get("quantity"))
        else:
            product = getattr(it, "product", None)
            qty = getattr(it, "qty", getattr(it, "quantity", None))
        if product is None:
            raise LedgerError("Each return item needs a product.")
        product = _resolve_product(product)
        product_id = product.pk
        qty = int(qty or 0)
        if qty <= 0:
            raise LedgerError("Return quantity must be greater than zero.")
        if product_id not in delivered:
            raise LedgerError("This product was not delivered on this invoice or order.")
        remaining = delivered[product_id] - already.get(product_id, 0)
        if qty > remaining:
            raise LedgerError(
                f"You cannot return {qty}; only {max(remaining, 0)} can still be returned."
            )
        already[product_id] = already.get(product_id, 0) + qty
        parsed.append((product, qty))

    number, _y, _s = next_number("RET", timezone.localdate())
    case = ReturnCase.objects.create(
        number=number,
        invoice=invoice,
        customer=customer,
        order=order,
        status=ReturnCase.Status.IN_INSPECTION,
        reported_at=reported_at,
        delivered_at=delivered_at,
        reason=(reason or "").strip()[:300],
        created_by=user,
    )
    for product, qty in parsed:
        ReturnLine.objects.create(
            case=case, product=product, quantity=qty, status=ReturnLine.Status.IN_INSPECTION
        )
    audit(
        user,
        "create",
        "return_case",
        case.pk,
        f"Created return case {case.number}",
        after={"status": case.status, "items": len(parsed)},
        reason=reason,
    )
    return case


report_return = create_return_case
request_return = create_return_case
open_return_case = create_return_case
create_return = create_return_case


@transaction.atomic
def record_refund(
    user,
    order=None,
    *,
    cancellation=None,
    method="cash",
    reference="",
    amount=None,
    paid_at=None,
):
    """Record a refund payment for a cancelled/paid order (Step 32).

    The refund is paid from Customer deposits. The payment record and the journal
    post together or not at all. A repeated call with the same reference is idempotent.
    """
    from . import journal, permissions
    from .blueprint_models import OrderCancellation

    if not permissions.has_permission(user, "refund.approve"):
        raise LedgerError("Your role cannot record refunds.")
    if cancellation is None and order is not None:
        cancellation = getattr(order, "cancellation", None)
    if cancellation is None:
        raise LedgerError("No cancellation record found.")
    cancellation = OrderCancellation.objects.select_for_update().select_related("order").get(pk=cancellation.pk)
    reference = (reference or "").strip()[:60]
    method = (method or "cash").strip().lower()[:20]
    if cancellation.refund_status == OrderCancellation.RefundStatus.PAID:
        if reference and cancellation.refund_reference == reference:
            return cancellation  # same request retried: no duplicate cash outflow
        raise LedgerError("This refund was already paid.")
    if cancellation.refund_status != OrderCancellation.RefundStatus.PENDING:
        raise LedgerError("This order has no pending refund.")
    if amount is None:
        amount = cancellation.order.paid_now or 0
    amount = int(amount or 0)
    if amount <= 0:
        raise LedgerError("Refund amount must be positive.")
    if amount > (cancellation.order.paid_now or 0):
        raise LedgerError("Refund cannot be more than the deposit received.")
    if not reference:
        raise LedgerError("Refund reference is required.")
    account = {"cash": "1000", "mpesa": "1010", "bank": "1020"}.get(method)
    if account is None:
        raise LedgerError("Refund method must be cash, mpesa or bank.")
    paid_at = paid_at or timezone.now()
    journal.post_journal(
        user,
        source_type="refund",
        source_id=cancellation.order.number,
        effective_date=timezone.localdate(paid_at),
        idempotency_key=f"refund:{cancellation.order.number}",
        lines=[("2100", amount, 0), (account, 0, amount)],
        reason=f"Refund for {cancellation.order.number}",
    )
    cancellation.refund_status = OrderCancellation.RefundStatus.PAID
    cancellation.refund_method = method
    cancellation.refund_reference = reference
    cancellation.refunded_at = paid_at
    cancellation.save(update_fields=["refund_status", "refund_method", "refund_reference", "refunded_at"])
    audit(
        user,
        "refund",
        "order_cancellation",
        cancellation.pk,
        f"Refund paid for {cancellation.order.number}",
        before={"refund_status": "pending"},
        after={
            "refund_status": "paid",
            "amount": amount,
            "method": method,
            "reference": reference,
        },
    )
    return cancellation


execute_refund = record_refund
pay_refund = record_refund
mark_refund_paid = record_refund
refund_order = record_refund


@transaction.atomic
def record_expense(
    user,
    *,
    category,
    account,
    amount,
    method="cash",
    reference="",
    occurred_at=None,
    note="",
    receipt_file=None,
):
    """Record an expense and post the journal (Step 36). Owner/admin only."""
    from . import journal, permissions
    from .blueprint_models import Account, Expense

    if not permissions.has_permission(user, "expense.record"):
        raise LedgerError("Your role cannot record expenses.")
    method = str(method or "cash").strip().lower()
    if method not in ("cash", "mpesa", "bank"):
        raise LedgerError("Payment method must be cash, mpesa or bank.")
    amount = int(amount or 0)
    if amount <= 0:
        raise LedgerError("Expense amount must be positive whole KES.")
    category = str(category or "").strip()[:80]
    if not category:
        raise LedgerError("Expense category is required.")
    occurred_at = occurred_at or timezone.now()
    acct = account if not isinstance(account, str) else Account.objects.filter(code=account).first()
    if acct is None:
        raise LedgerError("Expense account not found.")
    if not getattr(acct, "active", True):
        raise LedgerError("Expense account must be active.")
    if getattr(acct, "type", None) != "expense":
        raise LedgerError("Choose an approved expense account.")
    expense = Expense.objects.create(
        category=category,
        account=acct,
        amount=amount,
        method=method,
        reference=str(reference or "").strip()[:60],
        occurred_at=occurred_at,
        note=str(note or "").strip()[:300],
        receipt_file=receipt_file or "",
        created_by=user,
    )
    # Journal: debit expense account, credit cash/mpesa/bank (same transaction).
    credit_acct = {"cash": "1000", "mpesa": "1010", "bank": "1020"}[method]
    journal.post_journal(
        user,
        source_type="expense",
        source_id=str(expense.pk),
        effective_date=timezone.localdate(occurred_at),
        idempotency_key=f"expense:{expense.pk}",
        lines=[(acct.code, amount, 0), (credit_acct, 0, amount)],
        reason=f"Expense {expense.category}",
    )
    audit(
        user,
        "create",
        "expense",
        expense.pk,
        f"Recorded expense {expense.category} KES {amount:,}",
        after={"amount": amount, "method": method},
    )
    return expense


create_expense = record_expense
add_expense = record_expense


@transaction.atomic
def create_branding_job(
    user,
    customer,
    item_description,
    *,
    front_description="",
    back_description="",
    agreed_price=0,
    deposit=0,
    discount=0,
    deposit_required=False,
    payment_method="cash",
):
    """Create a branding request (Steps 33-34)."""
    from . import journal, permissions
    from .blueprint_models import BrandingJob, DesignVersion

    if not permissions.has_permission(user, "sale.record"):
        raise LedgerError("Your role cannot create branding jobs.")
    deposit_method = str(payment_method or "cash").strip().lower()
    deposit_account = {"cash": "1000", "mpesa": "1010", "bank": "1020"}.get(deposit_method)
    if deposit_account is None:
        raise LedgerError("Payment method must be cash, mpesa or bank.")
    item_description = str(item_description or "").strip()[:300]
    if not item_description:
        raise LedgerError("Item description is required.")
    agreed_price = int(agreed_price or 0)
    deposit = int(deposit or 0)
    discount = int(discount or 0)
    if deposit < 0 or agreed_price < 0 or discount < 0:
        raise LedgerError("Amounts cannot be negative.")
    if discount > 0 and not permissions.has_permission(user, "discount.give"):
        raise LedgerError("Your role cannot give discounts.")
    if deposit > agreed_price and agreed_price > 0:
        raise LedgerError("Deposit cannot be more than the agreed price.")
    number, _y, _s = next_number("JOB", timezone.localdate())
    job = BrandingJob.objects.create(
        number=number,
        customer=customer,
        item_description=item_description,
        agreed_price=agreed_price,
        deposit=deposit,
        discount=discount,
        deposit_required=bool(deposit_required),
        created_by=user,
    )
    if front_description or back_description:
        DesignVersion.objects.create(
            job=job,
            version_number=1,
            front_description=str(front_description or ""),
            back_description=str(back_description or ""),
            status=DesignVersion.Status.SUBMITTED,
        )
        job.customer_visible_status = BrandingJob.CustomerVisibleStatus.DESIGN_ROUNDS
        job.internal_status = BrandingJob.InternalStatus.DESIGN_ROUNDS
        job.save(update_fields=["customer_visible_status", "internal_status"])
    if deposit > 0:
        journal.post_journal(
            user,
            source_type="branding_deposit",
            source_id=job.number,
            effective_date=timezone.localdate(),
            idempotency_key=f"branding_deposit:{job.number}",
            lines=[(deposit_account, deposit, 0), ("2100", 0, deposit)],
            reason=f"Deposit for branding job {job.number}",
        )
    audit(user, "create", "branding_job", job.pk, f"Created branding job {job.number}")
    return job


@transaction.atomic
def submit_design_version(user, job, front_description, back_description, *, logo_file=None, design_text=""):
    """Add a new immutable design version (Step 33)."""
    from . import permissions
    from .blueprint_models import BrandingJob, DesignVersion

    if not permissions.has_permission(user, "sale.record"):
        raise LedgerError("Your role cannot submit designs.")
    job = BrandingJob.objects.select_for_update().get(pk=job.pk)
    if job.approved_design_version_id:
        raise LedgerError("The design is approved. Submit a new request or re-approval instead of changing it.")
    front_description = str(front_description or "").strip()
    back_description = str(back_description or "").strip()
    design_text = str(design_text or "").strip()
    if not front_description or not back_description:
        raise LedgerError("Front and back descriptions are both required.")
    if not (logo_file or design_text):
        raise LedgerError("Provide at least a logo file or design text.")
    last = DesignVersion.objects.filter(job=job).order_by("-version_number").first()
    vn = (last.version_number + 1) if last else 1
    dv = DesignVersion.objects.create(
        job=job,
        version_number=vn,
        front_description=front_description,
        back_description=back_description,
        design_text=design_text,
        logo_file=logo_file or "",
        status=DesignVersion.Status.SUBMITTED,
    )
    job.customer_visible_status = BrandingJob.CustomerVisibleStatus.DESIGN_ROUNDS
    job.internal_status = BrandingJob.InternalStatus.DESIGN_ROUNDS
    job.save(update_fields=["customer_visible_status", "internal_status"])
    audit(user, "submit_design", "design_version", dv.pk, f"Submitted design version {vn} for {job.number}")
    return dv


@transaction.atomic
def approve_design_version(user, version):
    """Approve one exact design version and lock the agreed price (Step 34)."""
    from . import permissions
    from .blueprint_models import BrandingJob, DesignVersion

    if not permissions.has_permission(user, "sale.record"):
        raise LedgerError("Your role cannot approve designs.")
    version = DesignVersion.objects.select_for_update().select_related("job").get(pk=version.pk)
    job = BrandingJob.objects.select_for_update().get(pk=version.job_id)
    if job.approved_design_version_id and job.approved_design_version_id != version.pk:
        raise LedgerError("Another design version is already approved for this job.")
    version.status = DesignVersion.Status.APPROVED
    version.approved_at = timezone.now()
    version.approved_by = user
    version.save(update_fields=["status", "approved_at", "approved_by"])
    job.approved_design_version = version
    job.locked_at = version.approved_at
    job.customer_visible_status = BrandingJob.CustomerVisibleStatus.APPROVED
    job.internal_status = BrandingJob.InternalStatus.APPROVED
    job.save(
        update_fields=[
            "approved_design_version",
            "locked_at",
            "customer_visible_status",
            "internal_status",
        ]
    )
    audit(
        user,
        "approve",
        "design_version",
        version.pk,
        f"Approved design version {version.version_number} for {job.number}",
        after={"version": version.version_number, "agreed_price": job.agreed_price},
    )
    return version


def update_branding_price(user, job, *, agreed_price=None, discount=None):
    """Change the agreed price or discount only before approval (Step 34)."""
    from . import permissions
    from .blueprint_models import BrandingJob

    if not permissions.has_permission(user, "sale.record"):
        raise LedgerError("Your role cannot change branding prices.")
    job = BrandingJob.objects.select_for_update().get(pk=job.pk)
    if job.approved_design_version_id or job.locked_at:
        raise LedgerError("The price is locked after approval. Submit a new version instead.")
    fields = []
    if agreed_price is not None:
        agreed_price = int(agreed_price)
        if agreed_price < 0:
            raise LedgerError("Price cannot be negative.")
        job.agreed_price = agreed_price
        fields.append("agreed_price")
    if discount is not None:
        if not permissions.has_permission(user, "discount.give"):
            raise LedgerError("Your role cannot give discounts.")
        discount = int(discount)
        if discount < 0:
            raise LedgerError("Discount cannot be negative.")
        job.discount = discount
        fields.append("discount")
    if fields:
        job.save(update_fields=fields)
        audit(user, "update", "branding_job", job.pk, f"Updated price for {job.number}")
    return job


@transaction.atomic
def record_job_meeting(user, job, meeting_time, attendees, agreed="", visibility="internal"):
    from . import permissions
    from .blueprint_models import JobMeeting

    if not permissions.has_permission(user, "sale.record"):
        raise LedgerError("Your role cannot record job meetings.")
    if visibility not in JobMeeting.Visibility.values:
        raise LedgerError("Visibility must be internal or customer.")
    m = JobMeeting.objects.create(
        job=job,
        meeting_time=meeting_time,
        attendees=str(attendees or "")[:300],
        agreed=str(agreed or ""),
        visibility=visibility,
        created_by=user,
    )
    audit(user, "create", "job_meeting", m.pk, f"Recorded meeting for {job.number}")
    return m


@transaction.atomic
def record_job_cost(user, job, kind, amount, reference=""):
    """Record plain-item or printer cost into job WIP (Step 35). Internal only."""
    from . import journal, permissions
    from .blueprint_models import JobCost

    if not permissions.has_permission(user, "cost.view"):
        raise LedgerError("Your role cannot record job costs.")
    if kind not in JobCost.Kind.values:
        raise LedgerError("Cost kind must be plain_items or printer_charge.")
    amount = int(amount or 0)
    if amount <= 0:
        raise LedgerError("Cost amount must be positive whole KES.")
    jc = JobCost.objects.create(
        job=job,
        kind=kind,
        amount=amount,
        reference=str(reference or "")[:100],
        created_by=user,
    )
    if kind == JobCost.Kind.PRINTER_CHARGE:
        # Printer charge paid immediately and added to job WIP.
        journal.post_journal(
            user,
            source_type="job_cost",
            source_id=str(jc.pk),
            effective_date=timezone.localdate(),
            idempotency_key=f"job_cost:{jc.pk}",
            lines=[("1250", amount, 0), ("1000", 0, amount)],
            reason=f"Printer charge for {job.number}",
        )
    audit(user, "create", "job_cost", jc.pk, f"Recorded {kind} cost for {job.number}: KES {amount:,}")
    return jc


@transaction.atomic
def start_branding_production(user, job, items=None):
    """Start production: plain stock leaves inventory FIFO into WIP (Step 35).

    ``items`` is an optional list of (product, quantity) pairs of plain items.
    """
    from . import journal, permissions
    from .blueprint_models import BrandingJob, JobCost

    if not permissions.has_permission(user, "sale.record"):
        raise LedgerError("Your role cannot start branding production.")
    job = BrandingJob.objects.select_for_update().get(pk=job.pk)
    if job.internal_status == BrandingJob.InternalStatus.CANCELLED:
        raise LedgerError("This branding job was cancelled.")
    if not job.approved_design_version_id:
        raise LedgerError("Approve a design version and lock the price before production.")
    total_cost = 0
    for entry in items or []:
        product, qty = entry
        result = consume_fifo(
            user, product, qty, source_type="branding_wip", source_id=job.number
        )
        cost = int(result["cost"])
        total_cost += cost
        if cost > 0:
            JobCost.objects.create(
                job=job,
                kind=JobCost.Kind.PLAIN_ITEMS,
                amount=cost,
                reference=f"FIFO {product.name} x {qty}",
                created_by=user,
            )
    if total_cost > 0:
        journal.post_journal(
            user,
            source_type="branding_wip",
            source_id=job.number,
            effective_date=timezone.localdate(),
            idempotency_key=f"branding_wip:{job.number}",
            lines=[("1250", total_cost, 0), ("1200", 0, total_cost)],
            reason=f"Plain stock into WIP for {job.number}",
        )
    job.internal_status = BrandingJob.InternalStatus.IN_PRODUCTION
    job.customer_visible_status = BrandingJob.CustomerVisibleStatus.IN_PRODUCTION
    job.save(update_fields=["internal_status", "customer_visible_status"])
    audit(user, "start_production", "branding_job", job.pk, f"Production started for {job.number}")
    return job


@transaction.atomic
def deliver_branding_job(user, job):
    """Deliver a branding job: post revenue and move WIP cost to COGS (Step 35)."""
    from . import journal, permissions
    from .blueprint_models import BrandingJob, JournalEntry

    if not permissions.has_permission(user, "sale.record"):
        raise LedgerError("Your role cannot deliver branding jobs.")
    job = BrandingJob.objects.select_for_update().get(pk=job.pk)
    if job.internal_status == BrandingJob.InternalStatus.DELIVERED:
        raise LedgerError("This branding job was already delivered.")
    if job.internal_status == BrandingJob.InternalStatus.CANCELLED:
        raise LedgerError("This branding job was cancelled.")
    if job.internal_status != BrandingJob.InternalStatus.IN_PRODUCTION:
        raise LedgerError("Start production before delivering a branding job.")
    if not JournalEntry.objects.filter(source_type="branding_sale", source_id=job.number).exists():
        price = int(job.agreed_price or 0) - int(job.discount or 0)
        deposit = min(int(job.deposit or 0), price) if price > 0 else 0
        wip = sum(c.amount for c in job.costs.all())
        lines = []
        if price > 0:
            if deposit > 0:
                lines.append(("2100", deposit, 0))
            remainder = price - deposit
            if remainder > 0:
                lines.append(("1100", remainder, 0))
            lines.append(("4000", 0, price))
        if wip > 0:
            lines.append(("5000", wip, 0))
            lines.append(("1250", 0, wip))
        if lines:
            journal.post_journal(
                user,
                source_type="branding_sale",
                source_id=job.number,
                effective_date=timezone.localdate(),
                idempotency_key=f"branding_sale:{job.number}",
                lines=lines,
                reason=f"Branding delivery {job.number}",
            )
    job.internal_status = BrandingJob.InternalStatus.DELIVERED
    job.customer_visible_status = BrandingJob.CustomerVisibleStatus.DELIVERED
    job.save(update_fields=["internal_status", "customer_visible_status"])
    audit(user, "deliver", "branding_job", job.pk, f"Delivered branding job {job.number}")
    return job


@transaction.atomic
def cancel_branding_job(user, job, reason="", amount_charged=0):
    """Cancel a job. Any amount kept is sales; job cost moves to COGS (Step 35)."""
    from . import journal, permissions
    from .blueprint_models import BrandingJob

    if not permissions.has_permission(user, "sale.record"):
        raise LedgerError("Your role cannot cancel branding jobs.")
    job = BrandingJob.objects.select_for_update().get(pk=job.pk)
    if job.internal_status == BrandingJob.InternalStatus.DELIVERED:
        raise LedgerError("Cannot cancel a delivered branding job.")
    if job.internal_status == BrandingJob.InternalStatus.CANCELLED:
        raise LedgerError("This branding job was already cancelled.")
    amount_charged = int(amount_charged or 0)
    if amount_charged < 0:
        raise LedgerError("Amount charged cannot be negative.")
    wip = sum(c.amount for c in job.costs.all())
    lines = []
    if amount_charged > 0:
        lines.append(("1100", amount_charged, 0))
        lines.append(("4000", 0, amount_charged))
    if wip > 0:
        lines.append(("5000", wip, 0))
        lines.append(("1250", 0, wip))
    if lines:
        journal.post_journal(
            user,
            source_type="branding_cancel",
            source_id=job.number,
            effective_date=timezone.localdate(),
            idempotency_key=f"branding_cancel:{job.number}",
            lines=lines,
            reason=f"Cancelled branding job {job.number}: {reason}"[:300],
        )
    job.internal_status = BrandingJob.InternalStatus.CANCELLED
    job.save(update_fields=["internal_status"])
    audit(user, "cancel", "branding_job", job.pk, f"Cancelled branding job {job.number}", reason=reason)
    return job


create_branding_request = create_branding_job
branding_request = create_branding_job
submit_design = submit_design_version
approve_design = approve_design_version
start_production = start_branding_production
deliver_branding = deliver_branding_job
record_meeting = record_job_meeting
record_printer_charge = record_job_cost


def auto_confirm_deliveries():
    """Auto-confirm (mark delivered) standard orders out for delivery beyond the configured hours."""
    from .blueprint_models import SalesOrder
    from .models import BusinessSettings

    hours = getattr(BusinessSettings.load(), "order_auto_confirm_hours", 24) or 24
    cutoff = timezone.now() - timedelta(hours=hours)
    qs = SalesOrder.objects.filter(
        status=SalesOrder.Status.OUT_FOR_DELIVERY,
        dispatched_at__isnull=False,
        dispatched_at__lte=cutoff,
    )
    out = []
    for order in qs:
        with transaction.atomic():
            locked = SalesOrder.objects.select_for_update().get(pk=order.pk)
            if locked.status != SalesOrder.Status.OUT_FOR_DELIVERY:
                continue
            locked.status = SalesOrder.Status.DELIVERED
            locked.delivered_at = timezone.now()
            locked.delivery_confirmed_by = SalesOrder.ConfirmedBy.AUTOMATIC
            locked.save(update_fields=["status", "delivered_at", "delivery_confirmed_by"])
            audit(None, "auto_confirm", "sales_order", locked.pk, f"Auto-confirmed delivery of {locked.number}", after={"status": "delivered", "confirmed_by": "automatic"})
            out.append(locked)
    return out



def _post_payment_journal(user, payment) -> None:
    if payment is None or payment.amount <= 0:
        return
    if payment.method not in {"cash", "mpesa", "bank"}:
        return
    from . import journal

    account = {"cash": "1000", "mpesa": "1010", "bank": "1020"}[payment.method]
    allocated = payment.allocated()
    lines = [(account, payment.amount, 0)]
    if allocated:
        lines.append(("1100", 0, allocated))
    if payment.refund_due:
        lines.append(("2100", 0, payment.refund_due))
    journal.post_journal(
        user,
        source_type="payment",
        source_id=str(payment.pk),
        effective_date=payment.received_on,
        idempotency_key=f"payment:{payment.pk}",
        lines=lines,
        reason=f"Payment {payment.pk}",
    )


def _record_payment(
    user, customer, *, amount, method, reference="", received_on=None, invoice_ids=None
):
    if not invoice_ids:
        raise LedgerError("Choose at least one invoice for this payment.")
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
    received = received_on or today()
    try:
        from . import accounting as _accounting
        _accounting.ensure_backdated_period_open(received, "record this payment")
    except ValueError as e:
        raise LedgerError(str(e)) from e
    invoices = documents_with_balance().filter(
        customer=customer, doc_type=DocType.INVOICE, void=False, pk__in=invoice_ids
    )
    if invoices.count() != len(set(invoice_ids)):
        raise LedgerError("One of the chosen invoices is already paid, void, or belongs to someone else.")
    invoices = sorted(list(invoices.select_related("customer")), key=lambda invoice: (invoice.issued_on, invoice.pk))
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
        received_on=received,
        refund_due=extra,
        created_by=user,
    )
    PaymentAllocation.objects.bulk_create(
        [PaymentAllocation(payment=payment, invoice_id=a.invoice_id, amount=a.amount) for a in allocations]
    )
    summary = f"Recorded KES {amount:,} {payment.get_method_display()} from {customer.name}"
    if extra:
        summary += f"; KES {extra:,} excess due for refund"
    audit(
        user,
        "payment",
        "payment",
        payment.pk,
        summary,
        after={"amount": amount, "method": method, "reference": reference, "extra_refund_due": extra},
    )
    if customer.credit_limit is not None and _exposure(customer) <= customer.credit_limit:
        Alert.objects.filter(customer=customer, kind="credit_limit", resolved=False).update(resolved=True)
    _post_payment_journal(user, payment)
    if extra:
        transaction.on_commit(lambda payment_id=payment.pk: _notify_payment_refund_due(payment_id))
    return payment, extra


@transaction.atomic
def record_payment(user, customer, **kwargs):
    return _record_payment(user, _lock_customer(customer), **kwargs)


def _notify_payment_refund_due(payment_id: int) -> None:
    from . import emails

    payment = Payment.objects.select_related("customer", "refund_assigned_to").filter(pk=payment_id).first()
    if payment and payment.refund_due:
        emails.send_payment_refund_due(payment)


@transaction.atomic
def assign_payment_refund(user, payment, assignee_id: int | None):
    from . import permissions

    if not permissions.has_permission(user, "refund.approve"):
        raise LedgerError("Only the owner can assign a payment refund.")
    payment = Payment.objects.select_for_update().select_related("customer", "refund_assigned_to").get(pk=payment.pk)
    if payment.void or payment.refund_due <= 0:
        raise LedgerError("This payment has no refund due.")
    assignee = None
    if assignee_id is not None:
        assignee = (
            get_user_model()
            .objects.filter(pk=assignee_id, is_active=True, ledger_profile__role="staff")
            .first()
        )
        if assignee is None:
            raise LedgerError("Choose an active staff member for this refund.")
    before = payment.refund_assigned_to_id
    if before == getattr(assignee, "pk", None):
        return payment
    payment.refund_assigned_to = assignee
    payment.save(update_fields=["refund_assigned_to"])
    audit(
        user,
        "assign_refund",
        "payment",
        payment.pk,
        f"Assigned refund for payment {payment.pk} to {assignee.email if assignee else 'no staff member'}",
        before={"refund_assigned_to_id": before},
        after={"refund_assigned_to_id": getattr(assignee, "pk", None)},
    )
    if assignee is not None:
        transaction.on_commit(lambda p=payment.pk, u=assignee.pk: _notify_payment_refund_assigned(p, u))
    return payment


def _notify_payment_refund_assigned(payment_id: int, assignee_id: int) -> None:
    from . import emails

    payment = Payment.objects.select_related("customer").filter(pk=payment_id).first()
    assignee = get_user_model().objects.filter(pk=assignee_id, is_active=True).first()
    if payment and assignee and payment.refund_due and payment.refund_assigned_to_id == assignee_id:
        emails.send_payment_refund_assigned(payment, assignee)


@transaction.atomic
def record_payment_refund(
    user, payment, *, amount: int | None = None, method: str, reference: str = "", note: str = ""
):
    from . import journal, permissions

    if not permissions.has_permission(user, "refund.approve"):
        raise LedgerError("Only the owner can record a refund as paid.")
    payment = Payment.objects.select_for_update().select_related("customer").get(pk=payment.pk)
    if payment.void:
        raise LedgerError("This payment is void.")
    method = (method or "").strip().lower()
    account = {"cash": "1000", "mpesa": "1010", "bank": "1020"}.get(method)
    if account is None:
        raise LedgerError("Refund method must be cash, mpesa or bank.")
    reference = (reference or "").strip()[:60]
    amount = payment.refund_due if amount is None else int(amount)
    if method in {"mpesa", "bank"} and not reference:
        raise LedgerError("Enter the M-Pesa or bank refund reference.")
    if reference:
        prior = Refund.objects.filter(payment=payment, reference__iexact=reference).first()
        if prior:
            if prior.amount == amount and prior.method == method:
                return payment, prior
            raise LedgerError("This refund reference was already used with different details.")
    if payment.refund_due <= 0:
        raise LedgerError("This payment has no refund due.")
    if amount <= 0 or amount > payment.refund_due:
        raise LedgerError(f"Refund amount must be from KES 1 to KES {payment.refund_due:,}.")
    refunded = Refund.objects.create(
        payment=payment,
        amount=amount,
        on=today(),
        method=method,
        reference=reference,
        note=(note or "Overpayment refund")[:200],
        created_by=user,
    )
    old_due = payment.refund_due
    payment.refund_due -= amount
    payment.refunded += amount
    payment.refund_note = (note or "Overpayment refund")[:200]
    payment.save(update_fields=["refund_due", "refunded", "refund_note"])
    journal.post_journal(
        user,
        source_type="payment_refund",
        source_id=str(refunded.pk),
        effective_date=refunded.on,
        idempotency_key=f"payment-refund:{refunded.pk}",
        lines=[("2100", amount, 0), (account, 0, amount)],
        reason=f"Refund for payment {payment.pk}",
    )
    audit(
        user,
        "refund",
        "payment",
        payment.pk,
        f"Paid KES {amount:,} refund to {payment.customer.name}",
        before={"refund_due": old_due},
        after={"refund_due": payment.refund_due, "refunded": payment.refunded, "method": method},
        reason=note,
    )
    return payment, refunded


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
        Refund.objects.create(payment_id=p.pk, amount=use, on=today(), note=note[:200], created_by=user)
        left -= use
    audit(
        user,
        "refund",
        "customer",
        customer.pk,
        f"Refunded KES {amount:,} credit to {customer.name}: {note}",
        before={"credit": available},
        after={"credit": available - amount, "refunded": amount},
        reason=note,
    )
    return amount


@transaction.atomic
def void_payment(user, payment, reason: str) -> None:
    _lock_customer(payment.customer)
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.void:
        raise LedgerError("This payment is already void.")
    if payment.refunded:
        raise LedgerError("Part of this payment was refunded. Record the correction as a credit note instead.")
    if payment.refund_due:
        raise LedgerError("This payment has a refund due. Resolve the refund before voiding it.")
    if payment.method == Payment.Method.CREDIT_NOTE:
        raise LedgerError("Void the credit note instead; this money came from it.")
    payment.allocations.all().delete()
    payment.void, payment.void_reason = True, reason
    payment.save(update_fields=["void", "void_reason"])
    now = timezone.now()
    Document.objects.filter(payment=payment, void=False).update(
        void=True,
        void_reason=f"Payment voided: {reason}"[:200],
        voided_at=now,
        voided_by=user,
    )
    audit(
        user,
        "void",
        "payment",
        payment.pk,
        f"Voided payment of KES {payment.amount:,}: {reason}",
        before={"void": False, "amount": payment.amount, "refunded": payment.refunded},
        after={"void": True},
        reason=reason,
    )


@transaction.atomic
def make_receipt(user, payment) -> Document:
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    existing = Document.objects.filter(payment=payment, void=False).first()
    if existing:
        return existing
    if payment.void:
        raise LedgerError("This payment is void.")
    items = [
        Item(f"Payment for invoice {a.invoice.number}", 1, a.amount, vat_exempt=True)
        for a in payment.allocations.select_related("invoice").order_by("id")
    ]
    if payment.refund_due > 0:
        items.append(Item("Overpayment pending refund", 1, payment.refund_due, vat_exempt=True))
    elif payment.unallocated() > 0:
        items.append(Item("Credit-note balance", 1, payment.unallocated(), vat_exempt=True))
    if not items:
        raise LedgerError("Nothing to put on a receipt: the whole payment was refunded.")
    receipt = _new_document(
        DocType.RECEIPT, payment.customer, items, user, payment=payment, issued_on=payment.received_on
    )
    audit(user, "issue", "document", receipt.pk, f"Issued receipt {receipt.number}", after={"number": receipt.number})
    return receipt


# ---------- quotations ----------


@transaction.atomic
def create_quotation(user, customer, items: list[Item], *, valid_until=None, lead=None, discount=None) -> Document:
    settings = BusinessSettings.load()
    qtn = _new_document(
        DocType.QUOTATION,
        customer,
        items,
        user,
        due_on=valid_until or today() + timedelta(days=settings.quotation_valid_days),
        lead=lead,
        discount=discount,
    )
    if lead is not None:
        lead.status = "quoted"
        lead.save(update_fields=["status", "updated_at"])
    audit(
        user,
        "issue",
        "document",
        qtn.pk,
        f"Issued quotation {qtn.number} to {customer.name}",
        after={"number": qtn.number, "customer": customer.name},
    )
    return qtn


@transaction.atomic
def convert_quotation(user, qtn) -> SaleResult:
    qtn = Document.objects.select_for_update().get(pk=qtn.pk)
    if qtn.doc_type != DocType.QUOTATION or qtn.void:
        raise LedgerError("Only a live quotation can become an invoice.")
    if qtn.children.filter(doc_type=DocType.INVOICE, void=False).exists():
        raise LedgerError("This quotation already has an invoice.")
    items = [Item(ln.description, ln.qty, ln.unit_price, ln.vat_exempt, ln.product) for ln in qtn.lines.all()]
    return record_sale(user, qtn.customer, items, force_invoice=True, related=qtn, discount=getattr(qtn, "discount", 0))


# ---------- corrections ----------


def _can_void(user) -> None:
    profile = user.ledger_profile
    if profile.role not in ("owner", "admin") and not BusinessSettings.load().staff_can_void:
        raise LedgerError("Only the owner or admin can void. Ask the owner, or ask them to allow staff to void.")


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
        for sl in doc.sale_lines.filter(voided=False):
            sl.voided = True
            sl.save(update_fields=["voided"])
            if sl.product_id:
                StockMovement.objects.create(
                    product_id=sl.product_id,
                    kind=StockMovement.Kind.VOID,
                    qty=sl.qty,
                    sale_line=sl,
                    created_by=user,
                    note=f"{doc.number} voided",
                )
                from . import blueprint_models as _bm
                from .models import Product
                prod = Product.objects.get(pk=sl.product_id)
                _bm.StockLayer.objects.create(
                    product=prod,
                    quantity_received=sl.qty,
                    quantity_remaining=sl.qty,
                    unit_cost=sl.unit_cost or prod.cost_price or 0,
                    source_type="void",
                    source_id=doc.number,
                )
                bal, _ = _bm.StockBalance.objects.get_or_create(product=prod, defaults={"quantity_on_hand": 0})
                bal.quantity_on_hand += sl.qty
                bal.save(update_fields=["quantity_on_hand", "updated_at"])
        extra = f"; KES {paid:,} already paid is now credit" if paid else ""
    elif doc.doc_type == DocType.CREDIT_NOTE:
        cn_pay = Payment.objects.filter(source_document=doc, void=False).first()
        if cn_pay and (cn_pay.refunded or cn_pay.allocated()):
            raise LedgerError("The money from this credit note was already refunded or used. It cannot be voided.")
        if cn_pay:
            cn_pay.void, cn_pay.void_reason = True, "Credit note voided"
            cn_pay.save(update_fields=["void", "void_reason"])
        restock = [ln for ln in doc.lines.all() if ln.restock and ln.product_id]
        check_stock([Item(ln.description, ln.qty, 0, product=ln.product) for ln in restock])
        for ln in restock:
            from .models import Product
            prod = Product.objects.get(pk=ln.product_id)
            consume_fifo(
                user,
                prod,
                ln.qty,
                source_type="void_credit_note",
                source_id=doc.number,
                create_movement=False,
            )
            StockMovement.objects.create(
                product_id=ln.product_id,
                kind=StockMovement.Kind.TAKE_OUT,
                qty=-ln.qty,
                created_by=user,
                note=f"{doc.number} voided",
            )
        extra = ""
    elif doc.doc_type == DocType.RECEIPT:
        extra = " (the payment itself is unchanged)"
    else:
        extra = ""
    doc.void, doc.void_reason, doc.voided_at, doc.voided_by = True, reason, timezone.now(), user
    doc.save(update_fields=["void", "void_reason", "voided_at", "voided_by"])
    audit(
        user,
        "void",
        "document",
        doc.pk,
        f"Voided {doc.number}: {reason}{extra}",
        before={"void": False, "doc_type": doc.doc_type, "total": doc.total},
        after={"void": True},
        reason=reason,
    )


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
    total = money.document_totals([money.Line(i.qty, i.unit_price, i.vat_exempt) for i in items], percent).total
    if total > invoice.total - prior_total:
        raise LedgerError(
            f"A credit note cannot be more than what is left on the invoice: KES {invoice.total - prior_total:,}."
        )
    # Restocked quantity cannot exceed what this invoice sold, counting earlier credit notes.
    sold = defaultdict(int)
    for ln in invoice.lines.filter(product__isnull=False):
        sold[ln.product_id] += ln.qty
    for ln in DocumentLine.objects.filter(document__in=prior, restock=True, product__isnull=False):
        sold[ln.product_id] -= ln.qty
    for it in items:
        if it.restock:
            if not it.product or it.qty > sold.get(it.product.pk, 0):
                raise LedgerError(f"{it.description}: you can only return items this invoice sold.")
            sold[it.product.pk] -= it.qty
    if total - min(total, max(invoice.bal, 0)) > 0 and overpay == "refund" and not user.ledger_profile.is_owner:
        raise LedgerError("Only the owner can refund money. Choose Keep as credit, or ask the owner.")
    applied = min(total, max(invoice.bal, 0))
    cn = _new_document(
        DocType.CREDIT_NOTE,
        invoice.customer,
        items,
        user,
        related=invoice,
        notes=reason[:300],
        percent=percent,
        credit_applied=applied,
    )
    for it in items:
        if it.restock:
            StockMovement.objects.create(
                product=it.product,
                kind=StockMovement.Kind.RETURN,
                qty=it.qty,
                created_by=user,
                note=f"Returned on {cn.number}",
            )
            from . import blueprint_models as _bm
            _bm.StockLayer.objects.create(
                product=it.product,
                quantity_received=it.qty,
                quantity_remaining=it.qty,
                unit_cost=it.product.cost_price or 0,
                source_type="return",
                source_id=cn.number,
            )
            bal, _ = _bm.StockBalance.objects.get_or_create(product=it.product, defaults={"quantity_on_hand": 0})
            bal.quantity_on_hand += it.qty
            bal.save(update_fields=["quantity_on_hand", "updated_at"])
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
                payment=cn_pay, amount=extra, on=today(), note="Credit note refunded", created_by=user
            )
    audit(
        user,
        "issue",
        "document",
        cn.pk,
        f"Issued credit note {cn.number} against {invoice.number}: {reason}",
        before={"invoice_balance": invoice.bal},
        after={"credit_note": cn.number, "total": total, "applied": applied},
        reason=reason,
    )
    return cn


# Step 11 central journal posting service (re-exported for compatibility)
try:
    from . import journal as _journal
    post_journal = _journal.post_journal
    post = _journal.post_journal
    post_entry = _journal.post_journal
    create_journal = _journal.post_journal
    post_journal_entry = _journal.post_journal
    JournalError = _journal.JournalError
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


@transaction.atomic
def change_product_price(user, product, new_price):
    """Owner-only selling price change recorded in ProductPriceHistory."""
    from . import permissions
    from .blueprint_models import ProductPriceHistory

    if not permissions.has_permission(user, "price.change"):
        raise LedgerError("Only the owner can change the selling price.")
    new_price = int(new_price)
    if new_price <= 0:
        raise LedgerError("Selling price must be greater than zero.")
    if new_price == product.price:
        return product
    old_price = product.price
    ProductPriceHistory.objects.create(
        product=product, old_price=old_price, new_price=new_price, changed_by=user
    )
    product.price = new_price
    product.save(update_fields=["price"])
    audit(
        user,
        "update",
        "product",
        product.pk,
        f"Changed price of {product.name} to {new_price}",
        before={"price": old_price},
        after={"price": new_price},
    )
    return product


# aliases
change_price = change_product_price
update_product_price = change_product_price
set_product_price = change_product_price
set_price = change_product_price


@transaction.atomic
def create_purchase(user, supplier, payment_method, reference, occurred_at, lines, vat_amount=0):
    """Create a paid purchase, its lines, stock layers and journal atomically.

    lines: list of dicts with keys product, quantity, unit_cost, vat_amount (optional).
    VAT is stored on the purchase/lines but not posted to a recoverable input-VAT account
    (G-02 closed: no extra accounts).
    """
    from .blueprint_models import Purchase, PurchaseLine, StockLayer
    from .models import Product

    if payment_method not in ("cash", "mpesa", "bank"):
        raise LedgerError("Payment method must be cash, M-Pesa or bank.")
    if not lines:
        raise LedgerError("A purchase needs at least one line.")
    products = []
    for ln in lines:
        p = ln["product"]
        if isinstance(p, int):
            p = Product.objects.get(pk=p)
        qty = int(ln["quantity"])
        cost = int(ln["unit_cost"])
        if qty <= 0:
            raise LedgerError("Quantity must be greater than zero.")
        if cost < 0:
            raise LedgerError("Unit cost cannot be negative.")
        products.append((p, qty, cost, int(ln.get("vat_amount", 0))))
    _lock_products([p.pk for p, *_ in products])

    # purchase number
    from django.utils import timezone as _tz
    year = (occurred_at or _tz.now()).year
    prefix = f"ESI-PUR-{year}-"
    seq = Purchase.objects.filter(number__startswith=prefix).count() + 1
    number = f"{prefix}{seq:04d}"
    while Purchase.objects.filter(number=number).exists():
        seq += 1
        number = f"{prefix}{seq:04d}"

    total = 0
    line_vat_total = 0
    for _p, qty, cost, lvat in products:
        total += qty * cost + lvat
        line_vat_total += lvat
    if vat_amount:
        total += 0  # vat_amount stored separately on purchase; lines carry their own
    purchase_vat = int(vat_amount or line_vat_total)

    purchase = Purchase.objects.create(
        number=number,
        supplier=supplier,
        payment_method=payment_method,
        reference=reference or "",
        vat_amount=purchase_vat,
        total=total,
        occurred_at=occurred_at,
        created_by=user,
    )
    for p, qty, cost, lvat in products:
        PurchaseLine.objects.create(
            purchase=purchase,
            product=p,
            quantity=qty,
            unit_cost=cost,
            vat_amount=lvat,
            line_total=qty * cost + lvat,
        )
        StockLayer.objects.create(
            product=p,
            quantity_received=qty,
            quantity_remaining=qty,
            unit_cost=cost,
            supplier=supplier,
            source_type="purchase",
            source_id=purchase.number,
            received_at=occurred_at,
        )
        from . import blueprint_models as _bm
        bal, _ = _bm.StockBalance.objects.get_or_create(product=p, defaults={"quantity_on_hand": 0})
        bal.quantity_on_hand += qty
        bal.save(update_fields=["quantity_on_hand", "updated_at"])
        from .models import StockMovement
        StockMovement.objects.create(
            product=p,
            kind=StockMovement.Kind.RECEIVE,
            qty=qty,
            unit_cost=cost,
            note=f"Purchase {purchase.number}",
            created_by=user,
        )

    # journal: debit Inventory, credit payment account
    payment_account_code = {"cash": "1000", "mpesa": "1010", "bank": "1020"}[payment_method]
    from .blueprint_models import Account
    inv_acc = Account.objects.get(code="1200")
    pay_acc = Account.objects.get(code=payment_account_code)
    lines_j = [(inv_acc, total, 0), (pay_acc, 0, total)]
    post_journal(
        user,
        source_type="purchase",
        source_id=purchase.number,
        effective_date=occurred_at.date() if hasattr(occurred_at, "date") else occurred_at,
        idempotency_key=f"purchase:{purchase.number}",
        lines=lines_j,
    )
    audit(user, "create", "purchase", purchase.pk, f"Created purchase {purchase.number}")
    return purchase


# ---------- FIFO stock engine (Step 16) ----------

def _as_product(value):
    from .models import Product

    if isinstance(value, Product):
        return value
    if isinstance(value, int):
        return Product.objects.get(pk=value)
    if hasattr(value, "pk"):
        return Product.objects.get(pk=value.pk)
    return Product.objects.get(pk=int(value))


@transaction.atomic
def _consume_fifo_impl(user=None, product=None, quantity=None, *args, **kwargs):
    """Consume ``quantity`` units of ``product`` from the oldest stock layers first.

    Locks the product, its stock balance and the candidate layers so two
    concurrent sales cannot both take the last unit. Raises ``LedgerError`` when
    there is not enough stock; the transaction rolls back, so no partial
    consumption is left behind.
    """
    from . import blueprint_models as bm
    from .models import StockMovement

    # Allow a (product, quantity) calling style without a leading user.
    if product is None and quantity is None and args:
        # consume_fifo(product, quantity, ...)
        product = user
        user = None
        quantity = args[0]
        args = args[1:]
    if product is None or quantity is None:
        raise LedgerError("Product and quantity are required.")
    product = _as_product(product)
    qty = int(quantity)
    if qty <= 0:
        raise LedgerError("Quantity must be greater than zero.")

    source_type = kwargs.pop("source_type", kwargs.pop("source", "consumption"))
    source_id = kwargs.pop("source_id", kwargs.pop("source_ref", ""))
    create_movement = kwargs.pop("create_movement", True)
    movement_kind = kwargs.pop("movement_kind", None)
    if movement_kind is None:
        movement_kind = kwargs.pop("kind", StockMovement.Kind.TAKE_OUT)
    note = kwargs.pop("note", "")
    created_by = kwargs.pop("created_by", user)

    locked_product = Product.objects.select_for_update().get(pk=product.pk)

    balance, _ = bm.StockBalance.objects.select_for_update().get_or_create(
        product=locked_product,
        defaults={"quantity_on_hand": locked_product.on_hand()},
    )

    layers = list(
        bm.StockLayer.objects.select_for_update()
        .filter(product=locked_product, quantity_remaining__gt=0)
        .order_by("received_at", "id")
    )
    available = sum(layer.quantity_remaining for layer in layers)
    if available < qty:
        raise LedgerError(
            f"{locked_product.name}: only {available} left in stock. You cannot take {qty}."
        )

    remaining = qty
    consumed_cost = 0
    consumptions = []
    for layer in layers:
        if remaining <= 0:
            break
        take = min(layer.quantity_remaining, remaining)
        layer.quantity_remaining -= take
        layer.save(update_fields=["quantity_remaining"])
        consumption = bm.LayerConsumption.objects.create(
            layer=layer,
            source_type=str(source_type),
            source_id=str(source_id),
            quantity=take,
            unit_cost=layer.unit_cost,
        )
        consumptions.append(consumption)
        consumed_cost += take * layer.unit_cost
        remaining -= take

    balance.quantity_on_hand -= qty
    if balance.quantity_on_hand < 0:
        raise LedgerError(f"{locked_product.name}: stock cannot go negative.")
    balance.save(update_fields=["quantity_on_hand", "updated_at"])

    if create_movement:
        StockMovement.objects.create(
            product=locked_product,
            kind=movement_kind,
            qty=-qty,
            unit_cost=None,
            created_by=created_by,
            note=note or f"FIFO consumption ({source_type})",
        )

    audit(
        created_by,
        "consume",
        "stock",
        locked_product.pk,
        f"Consumed {qty} x {locked_product.name} FIFO",
        before={"on_hand": available},
        after={"on_hand": available - qty, "cost": consumed_cost},
    )
    return {
        "product": locked_product,
        "quantity": qty,
        "cost": consumed_cost,
        "consumptions": consumptions,
    }


def consume_fifo(*args, **kwargs):
    """Retry FIFO consumption on SQLite database locks."""
    import time

    from django.db import OperationalError

    for attempt in range(5):
        try:
            return _consume_fifo_impl(*args, **kwargs)
        except OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == 4:
                raise
            time.sleep(0.1 * (attempt + 1))


def consume_stock(*args, **kwargs):
    return consume_fifo(*args, **kwargs)


def allocate_fifo(*args, **kwargs):
    return consume_fifo(*args, **kwargs)


def fifo_consume(*args, **kwargs):
    return consume_fifo(*args, **kwargs)


def consume_stock_fifo(*args, **kwargs):
    return consume_fifo(*args, **kwargs)


def allocate_stock(*args, **kwargs):
    return consume_fifo(*args, **kwargs)


def fifo_allocate(*args, **kwargs):
    return consume_fifo(*args, **kwargs)


def take_stock_fifo(*args, **kwargs):
    return consume_fifo(*args, **kwargs)


@transaction.atomic
def reconcile_stock(product):
    """Rebuild the cached stock balance from the remaining FIFO layer quantities."""
    from django.db.models import Sum
    from django.db.models.functions import Coalesce

    from . import blueprint_models as bm

    product = _as_product(product)
    from .models import StockMovement

    movement_total = StockMovement.objects.filter(product=product).aggregate(
        t=Coalesce(Sum("qty"), 0)
    )["t"]
    if movement_total < 0:
        movement_total = 0
    layer_total = bm.StockLayer.objects.filter(product=product).aggregate(
        t=Coalesce(Sum("quantity_remaining"), 0)
    )["t"]
    # Repair FIFO layers so their remainder matches the movement ledger.
    diff = movement_total - layer_total
    if diff > 0:
        bm.StockLayer.objects.create(
            product=product,
            quantity_received=diff,
            quantity_remaining=diff,
            unit_cost=product.cost_price or 0,
            source_type="reconciliation",
            source_id=str(product.pk),
        )
    elif diff < 0:
        remaining_to_remove = -diff
        layers = bm.StockLayer.objects.filter(product=product, quantity_remaining__gt=0).order_by(
            "-received_at", "-id"
        )
        for layer in layers:
            if remaining_to_remove <= 0:
                break
            take = min(layer.quantity_remaining, remaining_to_remove)
            layer.quantity_remaining -= take
            layer.save(update_fields=["quantity_remaining"])
            remaining_to_remove -= take
    total = movement_total
    balance, _ = bm.StockBalance.objects.get_or_create(
        product=product, defaults={"quantity_on_hand": total}
    )
    balance.quantity_on_hand = total
    balance.save(update_fields=["quantity_on_hand", "updated_at"])
    return balance.quantity_on_hand


def reconcile_stock_balance(product):
    return reconcile_stock(product)


def stock_balance(product):
    from . import blueprint_models as bm

    product = _as_product(product)
    try:
        return bm.StockBalance.objects.get(product=product).quantity_on_hand
    except Exception:  # noqa: BLE001
        return bm.StockLayer.objects.filter(product=product).aggregate(
            t=__import__("django.db.models", fromlist=["Sum"]).Sum("quantity_remaining")
        )["t"] or 0


def available_stock(product):
    return stock_balance(product)


def on_hand_fifo(product):
    return stock_balance(product)


@transaction.atomic
def approve_credit(user, customer, *, credit_limit=None, payment_terms_days=None, reason: str = ""):
    from . import permissions

    if not permissions.has_permission(user, "credit_limit.change"):
        raise LedgerError("Only the owner can approve customer credit.")
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    customer.pay_first = False
    customer.credit_eligible = True
    customer.credit_blocked = False
    customer.blocked_reason = ""
    if credit_limit is not None:
        customer.credit_limit = None if credit_limit in ("", None) else int(credit_limit)
    if payment_terms_days is not None:
        customer.payment_terms_days = None if payment_terms_days in ("", None) else int(payment_terms_days)
    customer.credit_approved_at = timezone.now()
    customer.credit_approved_by = user
    customer.save()
    audit(
        user,
        "approve_credit",
        "customer",
        customer.pk,
        f"Approved credit for {customer.name}",
        reason=(reason or "").strip()[:300],
    )
    return customer


@transaction.atomic
def block_customer(user, customer, reason: str = ""):
    from . import permissions

    if not permissions.has_permission(user, "credit_limit.change"):
        raise LedgerError("Only the owner can block customer credit.")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise LedgerError("Give a reason for blocking credit (at least 3 characters).")
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    customer.credit_blocked = True
    customer.blocked_at = timezone.now()
    customer.blocked_reason = reason[:300]
    customer.save(update_fields=["credit_blocked", "blocked_at", "blocked_reason"])
    audit(user, "block", "customer", customer.pk, f"Blocked credit for {customer.name}", reason=reason)
    return customer


@transaction.atomic
def unblock_customer(user, customer, reason: str = ""):
    from . import permissions

    if not permissions.has_permission(user, "credit_limit.change"):
        raise LedgerError("Only the owner can unblock customer credit.")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise LedgerError("Give a reason for unblocking credit (at least 3 characters).")
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    customer.credit_blocked = False
    customer.unblocked_at = timezone.now()
    customer.save(update_fields=["credit_blocked", "unblocked_at"])
    audit(user, "unblock", "customer", customer.pk, f"Unblocked credit for {customer.name}", reason=reason)
    return customer


def can_extend_credit(customer) -> bool:
    return bool(
        getattr(customer, "active", True)
        and getattr(customer, "credit_eligible", False)
        and not getattr(customer, "pay_first", False)
        and not getattr(customer, "credit_blocked", False)
    )


def credit_eligible(customer) -> bool:
    return can_extend_credit(customer)


def is_credit_blocked(customer) -> bool:
    return bool(getattr(customer, "credit_blocked", False))


# Aliases for compatibility with different callers.
approve_customer_credit = approve_credit
grant_credit = approve_credit
enable_credit = approve_credit
block_customer_credit = block_customer
unblock_customer_credit = unblock_customer
resume_credit = unblock_customer
customer_can_receive_credit = can_extend_credit
