"""Blueprint Version 3 data-model tables (Appendix D.2).

These tables are additive. Existing tables stay in place (models.py) and keep
their data. Money is whole KES integers; quantities are whole numbers (G-11);
timestamps are stored in UTC.
"""

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .immutability import ImmutableRecordError, ProtectedModel

USER = settings.AUTH_USER_MODEL


# ---------- settings, roles, approvals ----------


class SystemSetting(models.Model):
    key = models.CharField(max_length=80, unique=True)
    value = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    updated_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key"]


class Role(models.Model):
    name = models.CharField(max_length=40, unique=True)
    label = models.CharField(max_length=80)
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.label


class Permission(models.Model):
    codename = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["codename"]


class UserRole(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="ledger_roles")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="user_roles")
    assigned_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "role"], name="one_user_role_pair")]


class ApprovalRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    type = models.CharField(max_length=60)
    source_type = models.CharField(max_length=60)
    source_id = models.CharField(max_length=60)
    requested_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["source_type", "source_id"])]


class ProductPriceHistory(models.Model):
    product = models.ForeignKey("ledger.Product", on_delete=models.PROTECT, related_name="price_history")
    old_price = models.PositiveIntegerField()
    new_price = models.PositiveIntegerField()
    changed_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at", "-id"]


# ---------- suppliers, purchasing, FIFO ----------


class Supplier(models.Model):
    name = models.CharField(max_length=160)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    kra_pin = models.CharField(max_length=20, blank=True)
    notes = models.TextField(blank=True)
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["name"], name="unique_supplier_name")]


class Purchase(ProtectedModel):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        MPESA = "mpesa", "M-Pesa"
        BANK = "bank", "Bank"

    number = models.CharField(max_length=30, unique=True)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchases")
    payment_method = models.CharField(max_length=10, choices=Method.choices)
    reference = models.CharField(max_length=60, blank=True)
    vat_amount = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField(default=0)
    occurred_at = models.DateTimeField()
    recorded_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]


class PurchaseLine(ProtectedModel):
    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey("ledger.Product", on_delete=models.PROTECT, related_name="purchase_lines")
    quantity = models.PositiveIntegerField()
    unit_cost = models.PositiveIntegerField()
    vat_amount = models.PositiveIntegerField(default=0)
    line_total = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="purchase_line_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_cost__gte=0), name="purchase_line_cost_nonnegative"),
        ]


class StockLayer(ProtectedModel):
    ALLOWED_UPDATE_FIELDS = frozenset({"quantity_remaining"})

    product = models.ForeignKey("ledger.Product", on_delete=models.PROTECT, related_name="stock_layers")
    quantity_received = models.PositiveIntegerField()
    quantity_remaining = models.PositiveIntegerField()
    unit_cost = models.PositiveIntegerField()
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    source_type = models.CharField(max_length=40)
    source_id = models.CharField(max_length=60, blank=True)
    received_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["received_at", "id"]
        indexes = [
            models.Index(fields=["product", "received_at"]),
            models.Index(fields=["product", "quantity_remaining"]),
            models.Index(fields=["source_type", "source_id"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(quantity_received__gt=0), name="stock_layer_received_positive"),
            models.CheckConstraint(condition=Q(quantity_remaining__gte=0), name="stock_layer_remaining_nonnegative"),
            models.CheckConstraint(
                condition=Q(quantity_remaining__lte=models.F("quantity_received")),
                name="stock_layer_remaining_not_above_received",
            ),
        ]


class StockBalance(models.Model):
    product = models.OneToOneField("ledger.Product", on_delete=models.PROTECT, related_name="stock_balance")
    quantity_on_hand = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity_on_hand__gte=0), name="stock_balance_nonnegative"),
        ]
        indexes = [models.Index(fields=["updated_at"])]


class LayerConsumption(ProtectedModel):
    layer = models.ForeignKey(StockLayer, on_delete=models.PROTECT, related_name="consumptions")
    source_type = models.CharField(max_length=40)
    source_id = models.CharField(max_length=60)
    quantity = models.PositiveIntegerField()
    unit_cost = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["source_type", "source_id"]),
            models.Index(fields=["layer"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="layer_consumption_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_cost__gte=0), name="layer_consumption_cost_nonnegative"),
        ]


class StockEvent(ProtectedModel):
    ALLOWED_UPDATE_FIELDS = frozenset({"status", "decided_by", "decided_at", "reason"})

    class Kind(models.TextChoices):
        BUSINESS_USE = "business_internal_use", "Internal use (business)"
        PERSONAL_USE = "personal_internal_use", "Internal use (personal)"
        DAMAGED = "damaged", "Damaged"
        MISSING = "missing", "Missing"
        COUNT_DIFFERENCE = "count_difference", "Count difference"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        POSTED = "posted", "Posted"
        REJECTED = "rejected", "Rejected"

    product = models.ForeignKey("ledger.Product", on_delete=models.PROTECT, related_name="stock_events")
    kind = models.CharField(max_length=24, choices=Kind.choices)
    quantity = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    occurred_at = models.DateTimeField()
    recorded_at = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=300, blank=True)
    requested_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decided_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="stock_event_quantity_positive"),
        ]


# ---------- returns, inspections, supplier issues ----------


class ReturnCase(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_INSPECTION = "in_inspection", "In inspection"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    number = models.CharField(max_length=30, unique=True)
    invoice = models.ForeignKey("ledger.Document", on_delete=models.PROTECT, related_name="return_cases")
    customer = models.ForeignKey("ledger.Customer", on_delete=models.PROTECT, related_name="return_cases")
    order = models.ForeignKey(
        "ledger.SalesOrder", null=True, blank=True, on_delete=models.PROTECT, related_name="return_cases"
    )
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.OPEN)
    reported_at = models.DateTimeField(default=timezone.now)
    delivered_at = models.DateTimeField()
    reason = models.CharField(max_length=300)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reported_at", "-id"]


class ReturnLine(models.Model):
    class Status(models.TextChoices):
        IN_INSPECTION = "in_inspection", "In inspection"
        RESTOCKED = "restocked", "Restocked"
        WRITTEN_OFF = "written_off", "Written off"

    case = models.ForeignKey(ReturnCase, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey("ledger.Product", on_delete=models.PROTECT, related_name="return_lines")
    quantity = models.PositiveIntegerField()
    original_layer = models.ForeignKey(StockLayer, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.IN_INSPECTION)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="return_line_quantity_positive"),
        ]


class ReturnInspection(models.Model):
    class Outcome(models.TextChoices):
        PASSED = "passed", "Passed"
        FAULTY = "faulty", "Faulty"

    class Cause(models.TextChoices):
        COMPANY_FAULT = "company_fault", "Company fault"
        TRANSIT_DAMAGE = "transit_damage", "Transit damage"
        MANUFACTURING_DEFECT = "manufacturing_defect", "Manufacturing defect"
        WRONG_ITEM = "wrong_item", "Wrong item"
        CUSTOMER_DAMAGE = "customer_damage", "Customer damage"
        OTHER = "other", "Other"

    line = models.OneToOneField(ReturnLine, on_delete=models.PROTECT, related_name="inspection")
    inspector = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    outcome = models.CharField(max_length=10, choices=Outcome.choices)
    cause = models.CharField(max_length=24, choices=Cause.choices)
    note = models.CharField(max_length=300, blank=True)
    inspected_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-inspected_at", "-id"]


class SupplierIssue(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        RESOLVED = "resolved", "Resolved"

    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="issues")
    product = models.ForeignKey("ledger.Product", on_delete=models.PROTECT, related_name="supplier_issues")
    inspection = models.ForeignKey(
        ReturnInspection, null=True, blank=True, on_delete=models.PROTECT, related_name="supplier_issues"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


# ---------- accounting ----------


class Account(models.Model):
    class Type(models.TextChoices):
        ASSET = "asset", "Asset"
        LIABILITY = "liability", "Liability"
        EQUITY = "equity", "Equity"
        INCOME = "income", "Income"
        CONTRA_INCOME = "contra_income", "Contra-income"
        EXPENSE = "expense", "Expense"

    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=120)
    type = models.CharField(max_length=14, choices=Type.choices)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class JournalEntry(ProtectedModel):
    number = models.CharField(max_length=30, unique=True)
    effective_date = models.DateField()
    posted_at = models.DateTimeField(default=timezone.now)
    source_type = models.CharField(max_length=40)
    source_id = models.CharField(max_length=60)
    idempotency_key = models.CharField(max_length=100, unique=True)
    reversal_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversals")
    reason = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-posted_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["source_type", "source_id"], name="one_journal_per_source"),
            models.UniqueConstraint(
                fields=["reversal_of"], condition=Q(reversal_of__isnull=False), name="one_reversal_per_journal"
            ),
        ]

    def save(self, *args, **kwargs):
        if self.reversal_of_id and self.reversal_of_id == self.pk:
            raise ImmutableRecordError("A journal entry cannot reverse itself.")
        return super().save(*args, **kwargs)


class JournalLine(ProtectedModel):
    entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="journal_lines")
    debit = models.PositiveIntegerField(default=0)
    credit = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(debit__gt=0, credit=0) | Q(credit__gt=0, debit=0),
                name="journal_line_one_side_positive",
            ),
        ]

    def save(self, *args, **kwargs):
        if self._state.adding and self.account_id and not self.account.active:
            raise ValueError("Postings can use only an active account.")
        return super().save(*args, **kwargs)


class AccountingPeriod(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        LOCKED = "locked", "Locked"

    month = models.CharField(max_length=7, unique=True)  # YYYY-MM
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    locked_at = models.DateTimeField(null=True, blank=True)
    reopened_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reopen_reason = models.CharField(max_length=300, blank=True)
    reopened_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-month"]


class Expense(ProtectedModel):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        MPESA = "mpesa", "M-Pesa"
        BANK = "bank", "Bank"

    category = models.CharField(max_length=80)
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="expenses")
    amount = models.PositiveIntegerField()
    method = models.CharField(max_length=10, choices=Method.choices)
    reference = models.CharField(max_length=60, blank=True)
    occurred_at = models.DateTimeField()
    recorded_at = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=300, blank=True)
    receipt_file = models.FileField(upload_to="private/expense-receipts/", blank=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="expense_amount_positive"),
        ]


# ---------- orders, delivery, backorders, cancellations ----------


class SalesOrder(models.Model):
    class Status(models.TextChoices):
        PLACED = "placed", "Placed"
        CONFIRMED = "confirmed", "Confirmed"
        OUT_FOR_DELIVERY = "out_for_delivery", "Out for delivery"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    class ConfirmedBy(models.TextChoices):
        COMPANY = "company", "Company"
        CUSTOMER = "customer", "Customer"
        AUTOMATIC = "automatic", "Automatic"

    number = models.CharField(max_length=30, unique=True)
    customer = models.ForeignKey("ledger.Customer", on_delete=models.PROTECT, related_name="sales_orders")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PLACED)
    requested_date = models.DateField()
    confirmed_date = models.DateField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    area = models.CharField(max_length=120, blank=True)
    delivery_charge = models.PositiveIntegerField(default=0)
    discount = models.PositiveIntegerField(default=0)
    paid_now = models.PositiveIntegerField(default=0)
    placed_at = models.DateTimeField(default=timezone.now)
    delivered_at = models.DateTimeField(null=True, blank=True)
    delivery_confirmed_by = models.CharField(max_length=10, choices=ConfirmedBy.choices, null=True, blank=True)
    delivery_person = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    delivery_note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-placed_at", "-id"]


class OrderLine(models.Model):
    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(
        "ledger.Product", null=True, blank=True, on_delete=models.PROTECT, related_name="order_lines"
    )
    description = models.CharField(max_length=200, blank=True)
    quantity = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField()
    apply_vat = models.BooleanField(default=False)
    discount = models.PositiveIntegerField(default=0)
    tab = models.ForeignKey("ledger.Tab", null=True, blank=True, on_delete=models.PROTECT, related_name="order_lines")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="order_line_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="order_line_price_nonnegative"),
        ]


class BackorderNeed(models.Model):
    class Status(models.TextChoices):
        TO_BUY = "to_buy", "To buy"
        BOUGHT = "bought", "Bought"

    order_line = models.OneToOneField(OrderLine, on_delete=models.PROTECT, related_name="backorder_need")
    shortfall_quantity = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.TO_BUY)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(shortfall_quantity__gt=0), name="backorder_shortfall_positive"),
        ]


class OrderCancellation(models.Model):
    class RefundStatus(models.TextChoices):
        NONE = "none", "No refund required"
        PENDING = "pending", "Refund pending"
        PAID = "paid", "Refund paid"

    order = models.OneToOneField(SalesOrder, on_delete=models.PROTECT, related_name="cancellation")
    reason = models.CharField(max_length=300)
    cancelled_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    cancelled_at = models.DateTimeField(default=timezone.now)
    refund_status = models.CharField(max_length=10, choices=RefundStatus.choices, default=RefundStatus.NONE)
    refund_method = models.CharField(max_length=20, blank=True)
    refund_reference = models.CharField(max_length=60, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)


# ---------- branding jobs ----------


class BrandingJob(models.Model):
    class CustomerVisibleStatus(models.TextChoices):
        REQUESTED = "requested", "Requested"
        PROPOSAL = "proposal", "Proposal"
        DESIGN_ROUNDS = "design_rounds", "Design rounds"
        APPROVED = "approved", "Approved"
        IN_PRODUCTION = "in_production", "In production"
        DELIVERED = "delivered", "Delivered"

    class InternalStatus(models.TextChoices):
        REQUESTED = "requested", "Requested"
        PROPOSAL = "proposal", "Proposal"
        DESIGN_ROUNDS = "design_rounds", "Design rounds"
        APPROVED = "approved", "Approved"
        IN_PRODUCTION = "in_production", "In production"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    number = models.CharField(max_length=30, unique=True)
    customer = models.ForeignKey("ledger.Customer", on_delete=models.PROTECT, related_name="branding_jobs")
    item_description = models.CharField(max_length=300)
    customer_visible_status = models.CharField(
        max_length=14, choices=CustomerVisibleStatus.choices, default=CustomerVisibleStatus.REQUESTED
    )
    internal_status = models.CharField(
        max_length=14, choices=InternalStatus.choices, default=InternalStatus.REQUESTED
    )
    agreed_price = models.PositiveIntegerField(default=0)
    deposit = models.PositiveIntegerField(default=0)
    discount = models.PositiveIntegerField(default=0)
    deposit_required = models.BooleanField(default=False)
    approved_design_version = models.ForeignKey(
        "ledger.DesignVersion", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    locked_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class DesignVersion(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        REVISION_REQUESTED = "revision_requested", "Revision requested"

    job = models.ForeignKey(BrandingJob, on_delete=models.CASCADE, related_name="design_versions")
    version_number = models.PositiveIntegerField()
    front_description = models.TextField()
    back_description = models.TextField()
    logo_file = models.FileField(upload_to="private/branding/", blank=True)
    design_text = models.TextField(blank=True)
    status = models.CharField(max_length=18, choices=Status.choices, default=Status.SUBMITTED)
    submitted_at = models.DateTimeField(default=timezone.now)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["job", "version_number"]
        constraints = [
            models.UniqueConstraint(fields=["job", "version_number"], name="one_design_version_number"),
            models.CheckConstraint(condition=Q(version_number__gt=0), name="design_version_number_positive"),
        ]


class JobMeeting(models.Model):
    class Visibility(models.TextChoices):
        INTERNAL = "internal", "Internal"
        CUSTOMER = "customer", "Customer visible"

    job = models.ForeignKey(BrandingJob, on_delete=models.CASCADE, related_name="meetings")
    meeting_time = models.DateTimeField()
    attendees = models.CharField(max_length=300)
    agreed = models.TextField(blank=True)
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.INTERNAL)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-meeting_time", "-id"]


class JobFile(models.Model):
    class Visibility(models.TextChoices):
        INTERNAL = "internal", "Internal"
        CUSTOMER = "customer", "Customer visible"

    job = models.ForeignKey(BrandingJob, on_delete=models.CASCADE, related_name="files")
    file = models.FileField(upload_to="private/branding/")
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.INTERNAL)
    name = models.CharField(max_length=200, blank=True)
    uploaded_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class JobCost(models.Model):
    class Kind(models.TextChoices):
        PLAIN_ITEMS = "plain_items", "Plain items"
        PRINTER_CHARGE = "printer_charge", "Printer charge"

    job = models.ForeignKey(BrandingJob, on_delete=models.PROTECT, related_name="costs")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    amount = models.PositiveIntegerField()
    reference = models.CharField(max_length=100, blank=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="job_cost_amount_positive")]


class Service(models.Model):
    """A sellable service such as printing or scanning. It has no stock."""

    name = models.CharField(max_length=120)
    unit = models.CharField(max_length=30, default="job")
    price = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(models.functions.Lower("name"), name="unique_service_name")]

    def __str__(self):
        return self.name


# ---------- reports, future Daraja scope ----------


class ReportRun(ProtectedModel):
    ALLOWED_UPDATE_FIELDS = frozenset({"emailed_at"})

    class Kind(models.TextChoices):
        DAILY = "daily", "Daily"
        WEEKLY = "weekly", "Weekly"
        MONTHLY = "monthly", "Monthly"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    period = models.CharField(max_length=20)
    file_path = models.CharField(max_length=300)
    generated_at = models.DateTimeField(default=timezone.now)
    emailed_at = models.DateTimeField(null=True, blank=True)
    corrected_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="corrections"
    )
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-generated_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "period"], condition=Q(corrected_of__isnull=True), name="one_original_report_run"
            ),
        ]


class OpeningBalance(models.Model):
    """Step 48 owner worksheet: draft, approval, then one opening journal."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPROVED = "approved", "Approved"
        POSTED = "posted", "Posted"

    cut_off_date = models.DateField()
    figures = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    approved_name = models.CharField(max_length=150, blank=True)
    approved_digest = models.CharField(max_length=64, blank=True)
    approved_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    journal_entry = models.ForeignKey(JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class DarajaTransaction(models.Model):
    """Future scope only. Daraja stays disabled in Release 1 (G-01)."""

    checkout_id = models.CharField(max_length=80, unique=True)
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=30, default="pending")
    raw_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    matched_payment = models.ForeignKey(
        "ledger.Payment", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="daraja_amount_positive")]


class PaymentReviewQueue(models.Model):
    """Future scope only: unmatched Daraja transactions go here for review."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        REVIEWED = "reviewed", "Reviewed"

    transaction = models.OneToOneField(DarajaTransaction, on_delete=models.PROTECT, related_name="review")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    note = models.CharField(max_length=300, blank=True)
    reviewed_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
