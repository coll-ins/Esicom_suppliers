"""Blueprint Steps 37-39 — report archive, KRA exports and owner dashboard.

* Step 37: immutable daily, Sunday-Saturday weekly and monthly reports saved under
  ``reports/YYYY-MM/week-NN/`` and recorded with ``ReportRun``. Monthly generation
  locks the accounting month through ``accounting.record_report_run``.
* Step 38: manual KRA filing exports (CSV and XLSX) built from transaction snapshots.
  No eTIMS or automated KRA submission is implemented.
* Step 39: owner dashboard totals and operational queues, reconciled to the ledger.
"""

import csv
import io
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from . import accounting
from .accounting import ReportRun
from .blueprint_models import (
    Account,
    ApprovalRequest,
    BrandingJob,
    JournalLine,
    OrderCancellation,
    Purchase,
    ReturnCase,
    StockEvent,
    SupplierIssue,
)
from .models import DocType, Document, Payment, Product

# ---------- helpers ----------


def _archive_root() -> Path:
    base = getattr(settings, "MEDIA_ROOT", None) or (Path(settings.BASE_DIR) / "media")
    return Path(base) / "reports"


def _as_date(value):
    if value is None:
        return timezone.localdate()
    if isinstance(value, datetime):
        return timezone.localdate(value)
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())


def archive_path(kind: str, period: str, filename: str) -> Path:
    """Archive name per blueprint: reports/YYYY-MM/week-NN/ for daily and weekly files."""
    if kind == ReportRun.Kind.MONTHLY:
        month = accounting.parse_month(period)
        folder = Path("reports") / month
    else:
        day = _as_date(period)
        week_no = ((day.day - 1) // 7) + 1
        folder = Path("reports") / day.strftime("%Y-%m") / f"week-{week_no:02d}"
    return folder / filename


def _safe_report_name(run):
    raw = str(getattr(run, "file_path", "") or "").strip().replace("\\", "/")
    if not raw:
        return None
    if Path(raw).is_absolute():
        try:
            media_root = Path(getattr(settings, "MEDIA_ROOT", None) or (Path(settings.BASE_DIR) / "media")).resolve()
            raw = Path(raw).resolve().relative_to(media_root).as_posix()
        except (OSError, ValueError):
            return None
    raw = raw.lstrip(".").lstrip("/")
    parts = [part for part in raw.split("/") if part]
    if len(parts) < 2 or parts[0] != "reports" or ".." in parts:
        return None
    return "/".join(parts)


def read_report_file(run):
    """Read a saved report through the configured media storage, or None if missing/unsafe."""
    name = _safe_report_name(run)
    if name is None:
        return None
    try:
        if not default_storage.exists(name):
            return None
        with default_storage.open(name, "rb") as handle:
            return handle.read()
    except (OSError, ValueError, NotImplementedError):
        return None


def report_file_path(run):
    """Resolve a saved report file only when it is inside the report archive."""
    raw = str(getattr(run, "file_path", "") or "").strip()
    if not raw:
        return None
    root = _archive_root().resolve()
    stored = Path(raw)
    candidates = [stored]
    if not stored.is_absolute():
        base = Path(getattr(settings, "MEDIA_ROOT", None) or (Path(settings.BASE_DIR) / "media"))
        candidates.extend([base / stored, root / stored])
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved != root and root not in resolved.parents:
            continue
        if resolved.is_file():
            return resolved
    return None


def report_download_name(run) -> str:
    raw = str(getattr(run, "file_path", "") or "").strip()
    name = Path(raw).name if raw else ""
    name = name.replace('"', "").replace("\\", "")
    return name or f"{run.kind}-{run.period}.csv"


def _money_in_range(start, end):
    return Payment.objects.filter(void=False, received_on__range=(start, end)).exclude(
        method=Payment.Method.CREDIT_NOTE
    )


def _invoice_totals(start, end):
    qs = Document.objects.filter(doc_type=DocType.INVOICE, void=False, issued_on__range=(start, end))
    agg = qs.aggregate(
        total=Coalesce(Sum("total"), 0),
        subtotal=Coalesce(Sum("subtotal"), 0),
        vat=Coalesce(Sum("vat"), 0),
    )
    return {"count": qs.count(), **agg}


def _credit_note_totals(start, end):
    qs = Document.objects.filter(doc_type=DocType.CREDIT_NOTE, void=False, issued_on__range=(start, end))
    agg = qs.aggregate(total=Coalesce(Sum("total"), 0), vat=Coalesce(Sum("vat"), 0))
    return {"count": qs.count(), **agg}


def _expense_total(start, end):
    from .blueprint_models import Expense

    qs = Expense.objects.filter(occurred_at__date__range=(start, end))
    return qs.aggregate(total=Coalesce(Sum("amount"), 0))["total"]


def _cogs_total(start, end):
    return JournalLine.objects.filter(
        account__code="5000", entry__effective_date__range=(start, end)
    ).aggregate(total=Coalesce(Sum("debit"), 0))["total"]


def period_summary(start, end) -> dict:
    """Reconciled summary for a closed date range."""
    invoices = _invoice_totals(start, end)
    credits = _credit_note_totals(start, end)
    received = _money_in_range(start, end).aggregate(total=Coalesce(Sum("amount"), 0))["total"]
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "invoices_count": invoices["count"],
        "sales_subtotal": invoices["subtotal"],
        "sales_vat": invoices["vat"],
        "sales_total": invoices["total"],
        "credit_notes_count": credits["count"],
        "credit_notes_total": credits["total"],
        "credit_notes_vat": credits["vat"],
        "net_sales": invoices["subtotal"] - credits["total"],
        "money_received": received,
        "expenses": _expense_total(start, end),
        "cogs": _cogs_total(start, end),
    }


# ---------- Step 37: report generation ----------


def _write_report_file(name: str, summary: dict) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["metric", "value"])
    for key, value in summary.items():
        writer.writerow([key, value])
    data = out.getvalue().encode("utf-8")
    return default_storage.save(name, ContentFile(data))


def _generate(kind: str, period: str, user, summary: dict, corrected_of=None, filename: str | None = None):
    if corrected_of is None and ReportRun.objects.filter(kind=kind, period=period, corrected_of__isnull=True).exists():
        raise ValueError("A report for this period already exists. Save the change as a corrected report.")
    name = archive_path(kind, period, filename or f"{kind}-{period}.csv").as_posix()
    if corrected_of is None and default_storage.exists(name):
        default_storage.delete(name)
    saved_name = _write_report_file(name, summary)
    try:
        return accounting.record_report_run(kind, period, saved_name, user=user, corrected_of=corrected_of)
    except Exception:
        default_storage.delete(saved_name)
        raise


def daily_report_summary(day=None) -> dict:
    day = _as_date(day)
    return period_summary(day, day)


def weekly_report_summary(week_start=None) -> dict:
    """Sunday-Saturday weekly summary (Blueprint Step 37)."""
    start = _as_date(week_start)
    if start.weekday() != 6:  # Sunday is weekday 6 in Python
        start = start - timedelta(days=(start.weekday() + 1) % 7)
    end = start + timedelta(days=6)
    summary = period_summary(start, end)
    summary["week_start"] = start.isoformat()
    summary["week_end"] = end.isoformat()
    return summary


def weekly_period(week_start=None) -> str:
    start = _as_date(week_start)
    if start.weekday() != 6:
        start = start - timedelta(days=(start.weekday() + 1) % 7)
    return start.isoformat()


def monthly_report_summary(month=None) -> dict:
    month = accounting.parse_month(month or timezone.localdate())
    year, mon = (int(x) for x in month.split("-"))
    start = date(year, mon, 1)
    end = (date(year + (mon == 12), (mon % 12) + 1, 1)) - timedelta(days=1)
    summary = period_summary(start, end)
    # Receivables and stock position at month end.
    from . import services

    open_inv = services.invoices_with_balance().filter(
        doc_type=DocType.INVOICE, void=False, issued_on__lte=end, bal__gt=0
    )
    summary["receivables_outstanding"] = open_inv.aggregate(t=Coalesce(Sum("bal"), 0))["t"]
    summary["customers_with_balance"] = open_inv.values("customer_id").distinct().count()
    # Inventory value from the Inventory (1200) account balance at month end.
    inv_balance = JournalLine.objects.filter(account__code="1200", entry__effective_date__lte=end).aggregate(
        d=Coalesce(Sum("debit"), 0), c=Coalesce(Sum("credit"), 0)
    )
    summary["inventory_value"] = inv_balance["d"] - inv_balance["c"]
    return summary


def generate_daily_report(user, day=None, corrected_of=None):
    day = _as_date(day)
    period = day.isoformat()
    summary = daily_report_summary(day)
    return _generate(ReportRun.Kind.DAILY, period, user, summary, corrected_of=corrected_of)


def generate_weekly_report(user, week_start=None, corrected_of=None):
    start = weekly_period(week_start)
    summary = weekly_report_summary(start)
    return _generate(ReportRun.Kind.WEEKLY, start, user, summary, corrected_of=corrected_of)


def generate_monthly_report(user, month=None, corrected_of=None):
    month = accounting.parse_month(month or timezone.localdate())
    summary = monthly_report_summary(month)
    run = _generate(ReportRun.Kind.MONTHLY, month, user, summary, corrected_of=corrected_of)
    return run


# ---------- Step 38: KRA returns pack (CSV + XLSX) ----------


def sales_export_rows(start, end) -> list[list]:
    start = _as_date(start)
    end = _as_date(end)
    header = [
        "document_type",
        "invoice_number",
        "issue_date",
        "customer_name",
        "customer_kra_pin",
        "vat_percent",
        "taxable_amount",
        "vat_amount",
        "total_amount",
    ]
    rows = [header]
    docs = Document.objects.filter(
        doc_type__in=[DocType.INVOICE, DocType.CREDIT_NOTE], void=False, issued_on__range=(start, end)
    ).select_related("customer").order_by("issued_on", "id")
    for doc in docs:
        sign = 1 if doc.doc_type == DocType.INVOICE else -1
        rows.append(
            [
                doc.doc_type,
                doc.number,
                doc.issued_on.isoformat(),
                doc.customer.name,
                doc.customer.kra_pin or "",
                doc.vat_percent,
                sign * (doc.subtotal - doc.vat if doc.subtotal >= doc.vat else doc.subtotal),
                sign * doc.vat,
                sign * doc.total,
            ]
        )
    return rows


def vat_summary_rows(start, end) -> list[list]:
    start = _as_date(start)
    end = _as_date(end)
    header = ["vat_percent", "taxable_sales", "output_vat", "credit_note_vat", "net_vat"]
    buckets = {}
    docs = Document.objects.filter(
        doc_type__in=[DocType.INVOICE, DocType.CREDIT_NOTE], void=False, issued_on__range=(start, end)
    )
    for doc in docs:
        row = buckets.setdefault(doc.vat_percent or 0, {"taxable": 0, "vat": 0, "cn_vat": 0})
        if doc.doc_type == DocType.INVOICE:
            row["taxable"] += doc.subtotal - doc.vat if doc.subtotal >= doc.vat else doc.subtotal
            row["vat"] += doc.vat
        else:
            row["cn_vat"] += doc.vat
    rows = [header]
    for rate, data in sorted(buckets.items()):
        rows.append([rate, data["taxable"], data["vat"], data["cn_vat"], data["vat"] - data["cn_vat"]])
    return rows


def purchase_export_rows(start, end) -> list[list]:
    start = _as_date(start)
    end = _as_date(end)
    header = [
        "purchase_number",
        "purchase_date",
        "supplier_name",
        "supplier_kra_pin",
        "payment_method",
        "reference",
        "vat_amount",
        "total_amount",
    ]
    rows = [header]
    purchases = (
        Purchase.objects.filter(occurred_at__date__range=(start, end))
        .select_related("supplier")
        .order_by("occurred_at", "id")
    )
    for p in purchases:
        rows.append(
            [
                p.number,
                timezone.localdate(p.occurred_at).isoformat(),
                p.supplier.name,
                p.supplier.kra_pin or "",
                p.payment_method,
                p.reference or "",
                p.vat_amount,
                p.total,
            ]
        )
    return rows


def rows_to_csv(rows) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in rows:
        writer.writerow(row)
    return out.getvalue()


def rows_to_xlsx(rows, sheet_name: str = "Sheet1") -> bytes:
    """Minimal valid XLSX (inline strings and numbers) with no extra dependencies."""
    cells = []
    for r_idx, row in enumerate(rows, start=1):
        row_cells = []
        for c_idx, value in enumerate(row, start=1):
            ref = f"{chr(64 + c_idx) if c_idx <= 26 else 'A' + chr(64 + c_idx - 26)}{r_idx}"
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                row_cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                text = escape("" if value is None else str(value))
                row_cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
        cells.append(f'<row r="{r_idx}">' + "".join(row_cells) + "</row>")
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>" + "".join(cells) + "</sheetData></worksheet>"
    )
    pkg = "http://schemas.openxmlformats.org/package/2006/"
    xl = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Types xmlns="{pkg}content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{pkg}relationships">'
        f'<Relationship Id="rId1" Type="{rel}officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{xl}" xmlns:r="{rel}">'
        f'<sheets><sheet name="{escape(sheet_name[:31])}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{pkg}relationships">'
        f'<Relationship Id="rId1" Type="{rel}worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
    return buffer.getvalue()


def kra_sales_export(start, end, fmt: str = "csv"):
    rows = sales_export_rows(start, end)
    if fmt == "xlsx":
        return rows_to_xlsx(rows, "Sales")
    return rows_to_csv(rows)


def kra_vat_export(start, end, fmt: str = "csv"):
    rows = vat_summary_rows(start, end)
    if fmt == "xlsx":
        return rows_to_xlsx(rows, "VAT")
    return rows_to_csv(rows)


def kra_purchases_export(start, end, fmt: str = "csv"):
    rows = purchase_export_rows(start, end)
    if fmt == "xlsx":
        return rows_to_xlsx(rows, "Purchases")
    return rows_to_csv(rows)


# ---------- Step 39: owner dashboard ----------


def account_balance(code: str) -> int:
    agg = JournalLine.objects.filter(account__code=code).aggregate(
        d=Coalesce(Sum("debit"), 0), c=Coalesce(Sum("credit"), 0)
    )
    account = Account.objects.filter(code=code).first()
    if account is not None and account.type in (Account.Type.ASSET, Account.Type.EXPENSE):
        return agg["d"] - agg["c"]
    return agg["c"] - agg["d"]


def owner_dashboard(day=None) -> dict:
    from . import services

    day = _as_date(day)
    today_sales = _invoice_totals(day, day)["total"]
    payments_today = _money_in_range(day, day)
    open_inv = services.invoices_with_balance().filter(void=False, bal__gt=0)
    prods = list(Product.objects.filter(active=True))
    levels = services.stock_levels([p.pk for p in prods])
    low_stock = [
        {"product_id": p.pk, "name": p.name, "on_hand": levels.get(p.pk, 0), "reorder_level": p.reorder_level}
        for p in prods
        if levels.get(p.pk, 0) <= p.reorder_level
    ]
    from .blueprint_models import BackorderNeed

    refund_due = [
        {
            "id": c.pk,
            "order_number": c.order.number,
            "amount": c.order.paid_now,
            "cancelled_at": c.cancelled_at,
            "due_by": c.cancelled_at + timedelta(hours=24),
        }
        for c in OrderCancellation.objects.filter(
            refund_status=OrderCancellation.RefundStatus.PENDING
        ).select_related("order")
    ]
    writeoffs = JournalLine.objects.filter(account__code="5100").aggregate(t=Coalesce(Sum("debit"), 0))["t"]
    return {
        "date": day.isoformat(),
        "today_sales": today_sales,
        "today_payments": {
            "total": payments_today.aggregate(t=Coalesce(Sum("amount"), 0))["t"],
            "by_method": {
                r["method"]: r["t"]
                for r in payments_today.values("method").annotate(t=Sum("amount"))
            },
        },
        "customer_balances": open_inv.aggregate(t=Coalesce(Sum("bal"), 0))["t"],
        "overdue_amount": open_inv.filter(due_on__lt=day).aggregate(t=Coalesce(Sum("bal"), 0))["t"],
        "overdue_count": open_inv.filter(due_on__lt=day).count(),
        "account_balances": {
            "cash": account_balance("1000"),
            "mpesa": account_balance("1010"),
            "bank": account_balance("1020"),
            "customer_deposits": account_balance("2100"),
        },
        "low_stock": low_stock,
        "pending_approvals": ApprovalRequest.objects.filter(status=ApprovalRequest.Status.PENDING).count(),
        "pending_returns": ReturnCase.objects.exclude(status=ReturnCase.Status.COMPLETED).count(),
        "refund_due": refund_due,
        "refund_due_total": sum(r["amount"] for r in refund_due),
        "return_writeoffs": writeoffs,
        "supplier_issues": SupplierIssue.objects.filter(status=SupplierIssue.Status.OPEN).count(),
        "backorders_to_buy": BackorderNeed.objects.filter(status=BackorderNeed.Status.TO_BUY).count(),
        "pending_branding_jobs": BrandingJob.objects.exclude(
            internal_status__in=[BrandingJob.InternalStatus.DELIVERED, BrandingJob.InternalStatus.CANCELLED]
        ).count(),
        "pending_stock_events": StockEvent.objects.filter(status=StockEvent.Status.PENDING).count(),
    }
