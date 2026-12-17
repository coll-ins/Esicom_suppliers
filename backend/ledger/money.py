"""Money rules for the ledger. All amounts are whole Kenyan shillings (int)."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

VAT_PERCENT = 16


def line_amount(qty: int, unit_price: int) -> int:
    if qty < 1:
        raise ValueError("Quantity must be at least 1.")
    if unit_price < 0:
        raise ValueError("Unit price cannot be negative.")
    return qty * unit_price


def line_vat(
    amount: int, tax_treatment: str, percent: int = VAT_PERCENT, *, price_includes_vat: bool = False
) -> int:
    """VAT for one line amount; inclusive prices use the tax fraction percent/(100+percent)."""
    if tax_treatment != "standard_rated":
        return 0
    denominator = 100 + percent if price_includes_vat else 100
    return int((Decimal(amount) * percent / denominator).quantize(Decimal(1), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class Line:
    qty: int
    unit_price: int
    tax_treatment: str = "standard_rated"
    tax_rate: int | None = None
    apply_vat: bool = False
    price_includes_vat: bool = True


@dataclass(frozen=True)
class Totals:
    subtotal: int  # excluding VAT
    vat: int
    total: int  # what the customer pays
    show_vat_row: bool  # documents show a VAT row only when a line is VAT-able


def document_totals(lines: list[Line], percent: int = VAT_PERCENT) -> Totals:
    subtotal = vat = 0
    for line in lines:
        entered_amount = line_amount(line.qty, line.unit_price)
        rate = line.tax_rate if line.tax_rate is not None else percent
        tax = (
            line_vat(entered_amount, line.tax_treatment, rate, price_includes_vat=line.price_includes_vat)
            if line.apply_vat
            else 0
        )
        amount = entered_amount - tax if line.apply_vat and line.price_includes_vat else entered_amount
        subtotal += amount
        vat += tax
    return Totals(
        subtotal,
        vat,
        subtotal + vat,
        any(line.apply_vat and line.tax_treatment == "standard_rated" for line in lines),
    )


@dataclass(frozen=True)
class Allocation:
    invoice_id: int
    amount: int


def allocate_payment(amount: int, open_invoices: list[tuple[int, int]], allow_partial: bool):
    """Apply a payment to open invoices, oldest first.

    open_invoices: [(invoice_id, balance_due)] or [(invoice_id, balance_due, allow_partial)]
    oldest first; a third item overrides allow_partial for that invoice.
    Returns (allocations, overpayment). Overpayment is what is left after every
    open invoice is paid; the caller refunds it or keeps it as credit.
    Without partial payments, each invoice must be paid in full.
    """
    if amount <= 0:
        raise ValueError("Payment must be more than 0 KES.")
    allocations: list[Allocation] = []
    remaining = amount
    for entry in open_invoices:
        invoice_id, balance = entry[0], entry[1]
        partial_ok = entry[2] if len(entry) > 2 else allow_partial
        if remaining == 0:
            break
        if balance <= 0:
            continue
        if remaining >= balance:
            allocations.append(Allocation(invoice_id, balance))
            remaining -= balance
        elif partial_ok:
            allocations.append(Allocation(invoice_id, remaining))
            remaining = 0
        else:
            raise ValueError(
                f"KES {remaining:,} is not enough to clear the balance of KES {balance:,}. "
                "Partial payments are off for this customer."
            )
    return allocations, remaining


def format_number(doc_type: str, year: int, seq: int) -> str:
    """ESI-INV-2026-0001. doc_type: INV, RCP, QTN or CN."""
    if doc_type not in {"INV", "RCP", "QTN", "CN"}:
        raise ValueError(f"Unknown document type: {doc_type}")
    if seq < 1:
        raise ValueError("Sequence starts at 1.")
    return f"ESI-{doc_type}-{year}-{seq:04d}"


def stock_on_hand(movement_qtys: list[int]) -> int:
    """Stock = sum of signed movements. Ins are positive, takes out are negative."""
    return sum(movement_qtys)


def check_take_out(on_hand: int, qty: int) -> None:
    if qty < 1:
        raise ValueError("Quantity must be at least 1.")
    if qty > on_hand:
        raise ValueError(f"Only {on_hand} left in stock. You cannot sell {qty}.")


@dataclass(frozen=True)
class BuyItem:
    target: int
    order_qty: int
    used_history: bool


def buy_suggestion(reorder_level: int, on_hand: int, sold_last_3_months: int) -> BuyItem | None:
    """Target = reorder level + average monthly sales. None when stock is above reorder level."""
    if on_hand > reorder_level:
        return None
    avg_monthly = -(-sold_last_3_months // 3)  # round up so we never under-order
    target = reorder_level + avg_monthly
    return BuyItem(target=target, order_qty=max(target - on_hand, 0), used_history=sold_last_3_months > 0)
