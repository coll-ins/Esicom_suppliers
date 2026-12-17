"""Step 48 — owner-approved opening balances.

The owner enters the cut-off figures, previews the opening journal, approves
those exact figures, and then posts once. Stock is posted as one FIFO layer per
product; everything else goes through one journal entry against 3100 Opening
balance equity. Pre-go-live activity is never imported here.
"""

import hashlib
import json
from datetime import date, datetime, time

from django.db import transaction
from django.utils import timezone

from . import accounting, journal, permissions
from .blueprint_models import Account, OpeningBalance, StockBalance, StockLayer
from .models import Customer, Product, StockMovement
from .services import audit
from .validators import clean_text, whole_kes, whole_qty

OPENING_EQUITY_CODE = "3100"
STOCK_ACCOUNT_CODE = "1200"
RECEIVABLES_ACCOUNT_CODE = "1100"
DEFAULT_CUT_OFF = date(2027, 1, 1)

CASH_ACCOUNTS = {"cash": "1000", "mpesa": "1010", "bank": "1020"}
CASH_LABELS = {"cash": "Cash", "mpesa": "M-Pesa", "bank": "Bank"}


def empty_figures() -> dict:
    return {
        "stock": [],
        "cash": 0,
        "mpesa": 0,
        "bank": 0,
        "receivables": [],
        "other_assets": [],
        "liabilities": [],
    }


def parse_cut_off(raw) -> date:
    text = str(raw or "").strip()
    if not text:
        return DEFAULT_CUT_OFF
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError("Cut-off date must look like 2027-01-01.") from None


def _int(raw, field, *, minimum=0, maximum=100_000_000):
    return whole_kes(raw, field, minimum=minimum, maximum=maximum)


def clean_figures(raw) -> dict:
    """Validate a worksheet and return only normalised, non-zero lines."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("Send opening balance figures as a JSON object.")
    figures = empty_figures()

    seen_products = set()
    for index, row in enumerate(raw.get("stock") or []):
        if not isinstance(row, dict):
            raise ValueError(f"Stock row {index + 1} is not valid.")
        if not any(
            str(row.get(key) if row.get(key) is not None else "").strip()
            for key in ("product_id", "quantity", "unit_cost")
        ):
            continue
        product_id = _int(row.get("product_id"), f"Stock row {index + 1} product", minimum=1, maximum=10**9)
        if product_id in seen_products:
            raise ValueError("A product appears more than once in opening stock.")
        product = Product.objects.filter(pk=product_id).first()
        if product is None:
            raise ValueError(f"Stock row {index + 1}: choose a valid product.")
        quantity = whole_qty(row.get("quantity", row.get("qty", 0)), f"{product.name} quantity", minimum=0)
        unit_cost = _int(row.get("unit_cost", 0), f"{product.name} unit cost", minimum=0)
        if quantity == 0:
            if unit_cost:
                raise ValueError(f"{product.name}: enter a quantity for the unit cost.")
            continue
        seen_products.add(product_id)
        figures["stock"].append(
            {"product_id": product.pk, "name": product.name, "quantity": quantity, "unit_cost": unit_cost}
        )

    for key in ("cash", "mpesa", "bank"):
        figures[key] = _int(raw.get(key, 0), CASH_LABELS[key], minimum=0)

    seen_customers = set()
    for index, row in enumerate(raw.get("receivables") or []):
        if not isinstance(row, dict):
            raise ValueError(f"Receivables row {index + 1} is not valid.")
        if not any(str(row.get(key) if row.get(key) is not None else "").strip() for key in ("customer_id", "amount")):
            continue
        amount = _int(row.get("amount", 0), f"Receivables row {index + 1} amount", minimum=0)
        if amount == 0:
            continue
        customer_id = _int(row.get("customer_id"), f"Receivables row {index + 1} customer", minimum=1, maximum=10**9)
        if customer_id in seen_customers:
            raise ValueError("A customer appears more than once in opening receivables.")
        customer = Customer.objects.filter(pk=customer_id, is_walk_in=False).first()
        if customer is None:
            raise ValueError(f"Receivables row {index + 1}: choose a valid customer.")
        seen_customers.add(customer_id)
        figures["receivables"].append(
            {"customer_id": customer.pk, "name": customer.name, "amount": amount}
        )

    for group, account_type in (("other_assets", Account.Type.ASSET), ("liabilities", Account.Type.LIABILITY)):
        label = "Other assets" if group == "other_assets" else "Liabilities"
        for index, row in enumerate(raw.get(group) or []):
            if not isinstance(row, dict):
                raise ValueError(f"{label} row {index + 1} is not valid.")
            if not any(
                str(row.get(key) if row.get(key) is not None else "").strip()
                for key in ("account_code", "description", "amount")
            ):
                continue
            amount = _int(row.get("amount", 0), f"{label} row {index + 1} amount", minimum=0)
            if amount == 0:
                continue
            code = clean_text(row.get("account_code", ""), f"{label} row {index + 1} account", min_len=1, max_len=10)
            account = Account.objects.filter(code=code, active=True, type=account_type).first()
            if account is None:
                raise ValueError(f"{label} row {index + 1}: choose an active {account_type} account.")
            description = clean_text(
                row.get("description", ""), f"{label} row {index + 1} description", max_len=120
            )
            figures[group].append(
                {
                    "account_code": account.code,
                    "account_name": account.name,
                    "description": description,
                    "amount": amount,
                }
            )

    return figures


def figures_digest(figures: dict) -> str:
    payload = json.dumps(figures, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_preview(figures: dict) -> dict:
    """Compute totals and the exact journal lines that will be posted."""
    stock_total = 0
    stock_detail = []
    for row in figures["stock"]:
        value = row["quantity"] * row["unit_cost"]
        stock_total += value
        stock_detail.append({**row, "value": value})

    receivables_total = sum(row["amount"] for row in figures["receivables"])
    other_asset_by_account = {}
    for row in figures["other_assets"]:
        entry = other_asset_by_account.setdefault(
            row["account_code"], {"account_code": row["account_code"], "account_name": row["account_name"], "amount": 0}
        )
        entry["amount"] += row["amount"]
    liability_by_account = {}
    for row in figures["liabilities"]:
        entry = liability_by_account.setdefault(
            row["account_code"], {"account_code": row["account_code"], "account_name": row["account_name"], "amount": 0}
        )
        entry["amount"] += row["amount"]

    lines = []

    def add_line(code, debit=0, credit=0):
        if debit or credit:
            account = Account.objects.get(code=code)
            lines.append(
                {
                    "account_code": code,
                    "account_name": account.name,
                    "debit": debit,
                    "credit": credit,
                }
            )

    add_line(STOCK_ACCOUNT_CODE, debit=stock_total)
    for key in ("cash", "mpesa", "bank"):
        add_line(CASH_ACCOUNTS[key], debit=figures[key])
    add_line(RECEIVABLES_ACCOUNT_CODE, debit=receivables_total)
    for item in sorted(other_asset_by_account.values(), key=lambda x: x["account_code"]):
        add_line(item["account_code"], debit=item["amount"])
    for item in sorted(liability_by_account.values(), key=lambda x: x["account_code"]):
        add_line(item["account_code"], credit=item["amount"])

    assets_total = stock_total + figures["cash"] + figures["mpesa"] + figures["bank"] + receivables_total
    assets_total += sum(item["amount"] for item in other_asset_by_account.values())
    liabilities_total = sum(item["amount"] for item in liability_by_account.values())
    equity_amount = assets_total - liabilities_total
    if equity_amount > 0:
        add_line(OPENING_EQUITY_CODE, credit=equity_amount)
    elif equity_amount < 0:
        add_line(OPENING_EQUITY_CODE, debit=-equity_amount)

    debits = sum(line["debit"] for line in lines)
    credits = sum(line["credit"] for line in lines)
    return {
        "figures": figures,
        "digest": figures_digest(figures),
        "stock_value": stock_total,
        "stock_detail": stock_detail,
        "receivables_total": receivables_total,
        "cash_total": figures["cash"] + figures["mpesa"] + figures["bank"],
        "assets_total": assets_total,
        "liabilities_total": liabilities_total,
        "equity_amount": equity_amount,
        "debit_total": debits,
        "credit_total": credits,
        "balanced": debits == credits,
        "has_values": assets_total > 0 or liabilities_total > 0,
        "lines": lines,
    }


def latest() -> OpeningBalance | None:
    return OpeningBalance.objects.select_related("journal_entry", "approved_by", "created_by").order_by("-id").first()


def _require_owner(user) -> None:
    if permissions.role_of(user) != "owner":
        raise ValueError("Only the owner can approve or post opening balances.")


@transaction.atomic
def save_draft(user, data: dict) -> OpeningBalance:
    figures = clean_figures(data.get("figures"))
    cut_off = parse_cut_off(data.get("cut_off_date"))
    if OpeningBalance.objects.filter(status=OpeningBalance.Status.POSTED).exists():
        raise ValueError("Opening balances are already posted and cannot be changed.")
    current = latest()
    before = None
    if current is not None:
        before = {
            "cut_off_date": current.cut_off_date.isoformat(),
            "status": current.status,
            "digest": figures_digest(clean_figures(current.figures)),
        }
        current.cut_off_date = cut_off
        current.figures = figures
        current.status = OpeningBalance.Status.DRAFT
        current.approved_by = None
        current.approved_at = None
        current.approved_name = ""
        current.approved_digest = ""
        current.save()
        obj = current
    else:
        obj = OpeningBalance.objects.create(cut_off_date=cut_off, figures=figures, created_by=user)
    audit(
        user,
        "save",
        "opening_balance",
        obj.pk,
        f"Saved opening balance draft for {cut_off.isoformat()}",
        before=before,
        after={"cut_off_date": cut_off.isoformat(), "status": obj.status, "digest": figures_digest(figures)},
    )
    return obj


@transaction.atomic
def approve(user, approved_name, digest=None) -> OpeningBalance:
    _require_owner(user)
    obj = latest()
    if obj is None:
        raise ValueError("Enter and save opening balance figures first.")
    if obj.status == OpeningBalance.Status.POSTED:
        raise ValueError("Opening balances are already posted.")
    if obj.status == OpeningBalance.Status.APPROVED:
        raise ValueError("Opening balances are already approved. Post them, or save a change to reopen the draft.")
    obj = OpeningBalance.objects.select_for_update().get(pk=obj.pk)
    figures = clean_figures(obj.figures)
    preview = build_preview(figures)
    if not preview["has_values"]:
        raise ValueError("Enter at least one opening balance figure before approving.")
    current_digest = preview["digest"]
    if digest is not None and str(digest).strip() not in ("", current_digest):
        raise ValueError("The figures changed after this page was loaded. Check the preview and approve again.")
    name = clean_text(approved_name, "Approved by", min_len=2, max_len=150)
    obj.figures = figures
    obj.status = OpeningBalance.Status.APPROVED
    obj.approved_by = user
    obj.approved_at = timezone.now()
    obj.approved_name = name
    obj.approved_digest = current_digest
    obj.save()
    audit(
        user,
        "approve",
        "opening_balance",
        obj.pk,
        f"Approved opening balances for {obj.cut_off_date.isoformat()}",
        after={
            "cut_off_date": obj.cut_off_date.isoformat(),
            "digest": current_digest,
            "approved_name": name,
            "assets_total": preview["assets_total"],
            "liabilities_total": preview["liabilities_total"],
            "equity_amount": preview["equity_amount"],
        },
    )
    return obj


def _cut_off_datetime(day: date):
    naive = datetime.combine(day, time.min)
    return timezone.make_aware(naive, timezone.get_current_timezone())


@transaction.atomic
def post(user, digest=None) -> OpeningBalance:
    _require_owner(user)
    obj = latest()
    if obj is None:
        raise ValueError("Enter opening balance figures first.")
    # Do not select_related("journal_entry") here: it is nullable, and PostgreSQL rejects
    # FOR UPDATE on the nullable side of an outer join.
    obj = OpeningBalance.objects.select_for_update().get(pk=obj.pk)
    if obj.status == OpeningBalance.Status.POSTED:
        raise ValueError("Opening balances are already posted.")
    if obj.status != OpeningBalance.Status.APPROVED:
        raise ValueError("The owner must approve the exact figures before posting.")
    figures = clean_figures(obj.figures)
    current_digest = figures_digest(figures)
    if current_digest != obj.approved_digest:
        raise ValueError("The figures changed after approval. Save the draft and approve again.")
    if digest is not None and str(digest).strip() not in ("", current_digest):
        raise ValueError("These are not the approved figures. Reload the page and check the preview.")
    preview = build_preview(figures)
    if not preview["has_values"]:
        raise ValueError("Enter at least one opening balance figure before posting.")
    if accounting.is_locked(obj.cut_off_date):
        raise ValueError(f"The period for {obj.cut_off_date:%Y-%m} is locked. Reopen it with a reason before posting.")

    product_rows = []
    for row in figures["stock"]:
        product = Product.objects.select_for_update().get(pk=row["product_id"])
        has_history = (
            StockMovement.objects.filter(product=product).exists()
            or StockLayer.objects.filter(product=product).exists()
        )
        if has_history:
            raise ValueError(
                f"{product.name} already has stock records. "
                "Opening balances can add stock only to a product with no stock history."
            )
        product_rows.append((product, row["quantity"], row["unit_cost"]))

    journal_lines = []
    for line in preview["lines"]:
        account = Account.objects.get(code=line["account_code"])
        journal_lines.append((account, line["debit"], line["credit"]))
    entry = journal.post_journal(
        user,
        source_type="opening_balance",
        source_id=str(obj.pk),
        effective_date=obj.cut_off_date,
        idempotency_key=f"opening_balance:{obj.pk}",
        lines=journal_lines,
        reason=f"Owner-approved opening balances at {obj.cut_off_date.isoformat()}",
    )

    when = _cut_off_datetime(obj.cut_off_date)
    for product, quantity, unit_cost in product_rows:
        StockMovement.objects.create(
            product=product,
            kind=StockMovement.Kind.OPENING,
            qty=quantity,
            unit_cost=unit_cost,
            note="Opening balance",
            created_by=user,
            occurred_at=when,
        )
        StockLayer.objects.create(
            product=product,
            quantity_received=quantity,
            quantity_remaining=quantity,
            unit_cost=unit_cost,
            source_type="opening",
            source_id=str(product.pk),
            received_at=when,
        )
        balance, _ = StockBalance.objects.get_or_create(product=product, defaults={"quantity_on_hand": 0})
        balance.quantity_on_hand += quantity
        balance.save(update_fields=["quantity_on_hand", "updated_at"])
        product.cost_price = unit_cost
        product.save(update_fields=["cost_price"])

    obj.status = OpeningBalance.Status.POSTED
    obj.posted_at = timezone.now()
    obj.journal_entry = entry
    obj.save()
    audit(
        user,
        "post",
        "opening_balance",
        obj.pk,
        f"Posted opening balances and journal {entry.number}",
        after={
            "cut_off_date": obj.cut_off_date.isoformat(),
            "digest": current_digest,
            "journal_id": entry.pk,
            "journal_number": entry.number,
            "assets_total": preview["assets_total"],
            "liabilities_total": preview["liabilities_total"],
            "equity_amount": preview["equity_amount"],
            "stock_lines": len(product_rows),
        },
    )
    return obj


def worksheet_json(obj: OpeningBalance | None = None) -> dict:
    obj = obj if obj is not None else latest()
    if obj is None:
        figures = empty_figures()
        record = {
            "id": None,
            "cut_off_date": DEFAULT_CUT_OFF.isoformat(),
            "status": OpeningBalance.Status.DRAFT,
            "figures": figures,
            "approved_name": "",
            "approved_at": None,
            "posted_at": None,
            "journal_number": "",
        }
    else:
        figures = clean_figures(obj.figures)
        record = {
            "id": obj.pk,
            "cut_off_date": obj.cut_off_date.isoformat(),
            "status": obj.status,
            "figures": figures,
            "approved_name": obj.approved_name,
            "approved_at": obj.approved_at,
            "posted_at": obj.posted_at,
            "journal_number": obj.journal_entry.number if obj.journal_entry_id else "",
        }
    preview = build_preview(figures)
    return {
        "record": record,
        "preview": preview,
        "options": {
            "products": [
                {
                    "id": p.pk,
                    "name": p.name,
                    "on_hand": p.on_hand(),
                    "cost_price": p.cost_price,
                }
                for p in Product.objects.filter(active=True).order_by("name")[:500]
            ],
            "customers": [
                {"id": c.pk, "name": c.name}
                for c in Customer.objects.filter(active=True, is_walk_in=False).order_by("name")[:500]
            ],
            "asset_accounts": [
                {"code": a.code, "name": a.name}
                for a in Account.objects.filter(active=True, type=Account.Type.ASSET).exclude(
                    code__in=[*CASH_ACCOUNTS.values(), STOCK_ACCOUNT_CODE, RECEIVABLES_ACCOUNT_CODE]
                )
            ],
            "liability_accounts": [
                {"code": a.code, "name": a.name}
                for a in Account.objects.filter(active=True, type=Account.Type.LIABILITY)
            ],
        },
    }
