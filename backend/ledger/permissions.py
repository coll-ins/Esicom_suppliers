"""Blueprint Step 09 — database-backed role permissions and checks.

Roles and permissions live in the database (role, permission, user_role and the
owner-only SystemSetting key "role_permissions"). The defaults below close G-09,
G-10 and G-25 and follow the Part 6.1 role matrix and Part 4.6 confidentiality
boundaries. Any permission not granted is denied.
"""

from .blueprint_models import Permission, Role, SystemSetting, UserRole

ROLE_DEFINITIONS = {
    "owner": ("Owner", "Full access to every screen and setting."),
    "admin": ("Admin", "Same access as the owner except owner-reserved settings and selling prices."),
    "staff": ("Staff", "Sales, tabs, payments, stock requests and return inspections."),
    "delivery": ("Delivery person", "Assigned deliveries only."),
    "customer": ("Profile customer", "Own profile and own records only."),
    "walk_in": ("Walk-in customer", "Pay-at-sale counter purchase only; no login."),
}

PERMISSIONS = {
    "users.manage": ("Manage users and roles", "Add, remove, restore users and assign roles."),
    "settings.manage": ("Change owner settings", "Change business settings reserved to the owner (G-09)."),
    "price.change": ("Change selling price", "Add products and change selling prices."),
    "discount.give": ("Give discounts", "Apply discounts to orders, invoices, tabs and branding jobs."),
    "cost.view": ("View cost data", "See product cost prices, FIFO costs and job costs."),
    "supplier.view": ("View supplier data", "See supplier names, contacts and purchase details."),
    "sale.record": ("Record sales and quotations", "Sales, quotations, customers, tabs, documents, leads and uploads."),
    "document.void": ("Void documents and payments", "Void documents and payments and issue credit notes."),
    "payment.record": ("Record payments", "Record customer payments and make receipts."),
    "return.inspect": ("Inspect returns", "Record return inspection outcomes."),
    "stock.view": ("View stock operations", "See stock levels and the buy list."),
    "stock.receive": ("Receive stock", "Receive stock into a product."),
    "stock.event.create": ("Create stock events", "Request or post internal use and stock loss events."),
    "stock.event.post": ("Post stock events immediately", "Post stock events immediately without approval."),
    "stock.event.approve": ("Approve stock events", "Approve or reject staff stock events."),
    "expense.record": ("Record expenses", "Record business expenses (G-23)."),
    "report.view": ("View company reports", "Owner dashboard, money, aging, sales and VAT reports."),
    "report.profit": ("View profit report", "See the profit report."),
    "audit.view": ("View audit history", "View and export the audit log (G-25)."),
    "credit_limit.change": (
        "Change credit limits and terms",
        "Credit limits, part-payment permission and payment terms.",
    ),
    "refund.approve": ("Approve refunds", "Refund customer credit and approve money refunds."),
    "period.reopen": ("Reopen accounting periods", "Reopen a locked accounting month."),
    "account_mapping.change": ("Change account mappings", "Change which accounts postings use."),
    "delivery_charge.override": ("Override delivery charges", "Change or waive a quoted delivery charge."),
    "delivery.view_all": ("View all deliveries", "See every delivery in the company."),
    "delivery.view_assigned": ("View assigned deliveries", "See deliveries assigned to the user."),
    "delivery.mark_delivered": ("Mark deliveries delivered", "Mark an assigned delivery as Delivered."),
    "backdate.any": ("Back-date to any date", "Use any business date allowed by period locks."),
    "backdate.7days": ("Back-date up to 7 days", "Back-date a record by up to 7 days."),
    "portal.self": ("Use the customer portal", "See own customer profile and own records."),
}

_ALL = set(PERMISSIONS)

# G-10: actions the admin may not do. G-25: admin may view and export audit history.
_ADMIN_DENIED = {
    "users.manage",
    "settings.manage",
    "price.change",
    "discount.give",
    "credit_limit.change",
    "refund.approve",
    "period.reopen",
    "account_mapping.change",
    "delivery_charge.override",
    "stock.event.approve",
}

DEFAULT_ROLE_PERMISSIONS = {
    "owner": sorted(_ALL),
    "admin": sorted(_ALL - _ADMIN_DENIED),
    "staff": sorted(
        {
            "sale.record",
            "document.void",  # the service still checks the owner's staff_can_void setting
            "payment.record",
            "return.inspect",
            "stock.view",
            "stock.receive",
            "stock.event.create",
            "delivery.view_assigned",
            "delivery.mark_delivered",
            "backdate.7days",
        }
    ),
    "delivery": sorted({"delivery.view_assigned", "delivery.mark_delivered"}),
    "customer": sorted({"portal.self"}),
    "walk_in": [],
}

SETTING_KEY = "role_permissions"


def default_matrix() -> dict[str, list[str]]:
    return {role: list(codes) for role, codes in DEFAULT_ROLE_PERMISSIONS.items()}


def role_permissions() -> dict[str, set[str]]:
    """The live role-to-permission matrix from the database."""
    row = SystemSetting.objects.filter(key=SETTING_KEY).first()
    raw = row.value if row is not None and isinstance(row.value, dict) else {}
    matrix = {}
    for role in ROLE_DEFINITIONS:
        values = raw.get(role, DEFAULT_ROLE_PERMISSIONS[role])
        if not isinstance(values, list):
            values = DEFAULT_ROLE_PERMISSIONS[role]
        matrix[role] = {str(code) for code in values if str(code) in PERMISSIONS}
    return matrix


def role_of(user) -> str | None:
    if not user or not user.is_authenticated:
        return None
    profile = getattr(user, "ledger_profile", None)
    if profile is not None:
        return profile.role
    name = UserRole.objects.filter(user=user).values_list("role__name", flat=True).first()
    if name:
        return name
    if hasattr(user, "customer_account"):
        return "customer"
    return None


def has_permission(user, codename: str) -> bool:
    role = role_of(user)
    if not role:
        return False
    return codename in role_permissions().get(role, set())


def permissions_for(user) -> list[str]:
    role = role_of(user)
    if not role:
        return []
    return sorted(role_permissions().get(role, set()))


def assign_role(user, role_name: str) -> None:
    """Keep the database user_role rows in step with the user's current role."""
    role, _ = Role.objects.get_or_create(
        name=role_name,
        defaults={
            "label": ROLE_DEFINITIONS[role_name][0],
            "description": ROLE_DEFINITIONS[role_name][1],
        },
    )
    UserRole.objects.filter(user=user).exclude(role=role).delete()
    UserRole.objects.get_or_create(user=user, role=role, defaults={"assigned_by": None})


def seed_defaults() -> None:
    """Create the six roles, the permission catalogue, the default matrix and user links."""
    for name, (label, description) in ROLE_DEFINITIONS.items():
        Role.objects.update_or_create(name=name, defaults={"label": label, "description": description})
    for codename, (name, description) in PERMISSIONS.items():
        Permission.objects.update_or_create(codename=codename, defaults={"name": name, "description": description})
    SystemSetting.objects.get_or_create(key=SETTING_KEY, defaults={"value": default_matrix()})
    from django.contrib.auth import get_user_model

    User = get_user_model()
    for user in User.objects.filter(ledger_profile__isnull=False).select_related("ledger_profile"):
        assign_role(user, user.ledger_profile.role)
    for user in User.objects.filter(customer_account__isnull=False).distinct():
        assign_role(user, "customer")


def customer_owns(user, obj) -> bool:
    """True only when obj belongs to the signed-in customer account (own records only)."""
    from .models import Customer

    if not user or not user.is_authenticated:
        return False
    if isinstance(obj, Customer):
        return bool(obj.account_user_id == user.pk and not obj.is_walk_in)
    customer_id = getattr(obj, "customer_id", None)
    if customer_id is None:
        return False
    return Customer.objects.filter(pk=customer_id, account_user=user, is_walk_in=False).exists()
