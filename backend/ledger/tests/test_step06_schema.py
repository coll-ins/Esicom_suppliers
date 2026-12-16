"""Step 06 — database schema, constraints and migration baseline tests."""

from datetime import date

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import BigIntegerField, DecimalField, FloatField, IntegerField, PositiveIntegerField
from django.utils import timezone

from ledger import blueprint_models as bm
from ledger.models import Customer as ExistingCustomer

pytestmark = pytest.mark.django_db

BLUEPRINT_TABLES = [
    "systemsetting",
    "role",
    "permission",
    "userrole",
    "approvalrequest",
    "productpricehistory",
    "supplier",
    "purchase",
    "purchaseline",
    "stocklayer",
    "stockbalance",
    "layerconsumption",
    "stockevent",
    "returncase",
    "returnline",
    "returninspection",
    "supplierissue",
    "account",
    "journalentry",
    "journalline",
    "accountingperiod",
    "expense",
    "salesorder",
    "orderline",
    "backorderneed",
    "ordercancellation",
    "brandingjob",
    "designversion",
    "jobmeeting",
    "jobfile",
    "jobcost",
    "reportrun",
    "darajatransaction",
    "paymentreviewqueue",
]

EXISTING_LEDGER_TABLES = [
    "customer",
    "tab",
    "saleline",
    "product",
    "stockmovement",
    "document",
    "documentline",
    "payment",
    "paymentallocation",
    "refund",
    "sequence",
    "remindersent",
    "profile",
    "loginattempt",
    "passwordresetcode",
    "auditlog",
    "requestkey",
    "alert",
    "jobrun",
]


def _columns(table):
    with connection.cursor() as cursor:
        return {col.name for col in connection.introspection.get_table_description(cursor, table)}


def _expect_integrity_error(callback):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            callback()


def test_all_blueprint_tables_exist():
    tables = set(connection.introspection.table_names())
    missing = [t for t in BLUEPRINT_TABLES if f"ledger_{t}" not in tables]
    assert missing == []


def test_existing_tables_are_preserved():
    tables = set(connection.introspection.table_names())
    missing = [t for t in EXISTING_LEDGER_TABLES if f"ledger_{t}" not in tables]
    assert missing == []
    # quote_request lives in the quotes app and is preserved there.
    assert "quotes_quoterequest" in tables


def test_required_columns_added_to_existing_tables():
    assert {"sold_at", "apply_vat"} <= _columns("ledger_saleline")
    assert {"occurred_at", "recorded_at"} <= _columns("ledger_stockmovement")
    assert {"paid_at"} <= _columns("ledger_payment")
    assert {"apply_vat"} <= _columns("ledger_documentline")
    assert {"apply_vat"} <= _columns("ledger_orderline")


def test_money_fields_use_integer_types_only():
    money_models = [
        bm.Purchase,
        bm.PurchaseLine,
        bm.StockLayer,
        bm.LayerConsumption,
        bm.JournalLine,
        bm.Expense,
        bm.SalesOrder,
        bm.OrderLine,
        bm.BrandingJob,
        bm.JobCost,
    ]
    money_words = ("price", "cost", "amount", "total", "debit", "credit", "charge", "discount", "deposit")
    for model in money_models:
        for field in model._meta.fields:
            if any(word in field.name for word in money_words) and not field.name.endswith("_required"):
                assert isinstance(field, (IntegerField, PositiveIntegerField, BigIntegerField)), (
                    model.__name__,
                    field.name,
                )
                assert not isinstance(field, (FloatField, DecimalField)), (model.__name__, field.name)


def test_quantity_fields_are_whole_numbers():
    for model, field_name in [
        (bm.PurchaseLine, "quantity"),
        (bm.StockLayer, "quantity_received"),
        (bm.StockLayer, "quantity_remaining"),
        (bm.StockEvent, "quantity"),
        (bm.ReturnLine, "quantity"),
        (bm.OrderLine, "quantity"),
        (bm.BackorderNeed, "shortfall_quantity"),
        (bm.DesignVersion, "version_number"),
    ]:
        field = model._meta.get_field(field_name)
        assert isinstance(field, (IntegerField, PositiveIntegerField)), (model.__name__, field_name)


def test_stock_layer_constraints_reject_negative_and_over_consumed_quantities(owner, paper):
    supplier = bm.Supplier.objects.create(name="Paper Supplies")
    layer = bm.StockLayer.objects.create(
        product=paper,
        quantity_received=10,
        quantity_remaining=10,
        unit_cost=300,
        supplier=supplier,
        source_type="purchase",
    )
    layer.quantity_remaining = -1
    _expect_integrity_error(layer.save)
    layer.quantity_remaining = 11
    _expect_integrity_error(layer.save)


def test_stock_balance_rejects_negative_quantity(owner, paper):
    balance, _ = bm.StockBalance.objects.get_or_create(product=paper, defaults={"quantity_on_hand": 5})
    balance.quantity_on_hand = -1
    _expect_integrity_error(balance.save)


def test_journal_line_rejects_both_sides_or_zero(account):
    entry = bm.JournalEntry.objects.create(
        number="ESI-JRN-2026-0001",
        effective_date=date(2026, 12, 15),
        source_type="test",
        source_id="1",
        idempotency_key="key-1",
    )
    _expect_integrity_error(
        lambda: bm.JournalLine.objects.create(entry=entry, account=account, debit=100, credit=100)
    )
    _expect_integrity_error(
        lambda: bm.JournalLine.objects.create(entry=entry, account=account, debit=0, credit=0)
    )


def test_journal_duplicate_key_and_source_are_rejected(account):
    bm.JournalEntry.objects.create(
        number="ESI-JRN-2026-0001",
        effective_date=date(2026, 12, 15),
        source_type="sale",
        source_id="10",
        idempotency_key="sale-10",
    )
    _expect_integrity_error(
        lambda: bm.JournalEntry.objects.create(
            number="ESI-JRN-2026-0002",
            effective_date=date(2026, 12, 15),
            source_type="sale",
            source_id="11",
            idempotency_key="sale-10",
        )
    )
    _expect_integrity_error(
        lambda: bm.JournalEntry.objects.create(
            number="ESI-JRN-2026-0003",
            effective_date=date(2026, 12, 15),
            source_type="sale",
            source_id="10",
            idempotency_key="sale-other",
        )
    )


def test_one_design_version_number_per_job(owner, customer):
    job = bm.BrandingJob.objects.create(number="ESI-JOB-2026-0001", customer=customer, item_description="Shirts")
    bm.DesignVersion.objects.create(
        job=job, version_number=1, front_description="Front", back_description="Back", design_text="Logo text"
    )
    _expect_integrity_error(
        lambda: bm.DesignVersion.objects.create(
            job=job, version_number=1, front_description="Front 2", back_description="Back", design_text="Logo"
        )
    )


def test_report_run_unique_original_and_corrections_allowed():
    original = bm.ReportRun.objects.create(kind="daily", period="2026-12-15", file_path="reports/a.md")
    _expect_integrity_error(
        lambda: bm.ReportRun.objects.create(kind="daily", period="2026-12-15", file_path="reports/b.md")
    )
    corrected = bm.ReportRun.objects.create(
        kind="daily", period="2026-12-15", file_path="reports/c.md", corrected_of=original
    )
    assert corrected.corrected_of_id == original.pk


def test_user_role_pair_is_unique(owner):
    role = bm.Role.objects.create(name="schema_test_role", label="Schema Test")
    bm.UserRole.objects.create(user=owner, role=role)
    _expect_integrity_error(lambda: bm.UserRole.objects.create(user=owner, role=role))


def test_purchase_number_is_unique(supplier):
    bm.Purchase.objects.create(
        number="ESI-PUR-2026-0001",
        supplier=supplier,
        payment_method="cash",
        occurred_at=timezone.now(),
    )
    _expect_integrity_error(
        lambda: bm.Purchase.objects.create(
            number="ESI-PUR-2026-0001",
            supplier=supplier,
            payment_method="cash",
            occurred_at=timezone.now(),
        )
    )


@pytest.mark.django_db(transaction=True)
def test_migration_forward_and_reverse_preserve_existing_rows():
    old_target = [("ledger", "0004_product_pack_size")]
    new_target = [("ledger", "0005_blueprint_schema")]

    executor = MigrationExecutor(connection)
    executor.migrate(old_target)
    old_apps = executor.loader.project_state(old_target).apps
    old_customer = old_apps.get_model("ledger", "Customer")
    old_product = old_apps.get_model("ledger", "Product")
    legacy_customer = old_customer.objects.create(name="Legacy Customer", email="legacy@example.com")
    legacy_product = old_product.objects.create(name="Legacy Product", price=250)
    assert "ledger_journalentry" not in connection.introspection.table_names()

    executor = MigrationExecutor(connection)
    executor.migrate(new_target)
    forward_apps = executor.loader.project_state(new_target).apps
    assert forward_apps.get_model("ledger", "Customer").objects.get(pk=legacy_customer.pk).email == "legacy@example.com"
    assert forward_apps.get_model("ledger", "Product").objects.get(pk=legacy_product.pk).price == 250
    assert "ledger_journalentry" in connection.introspection.table_names()
    assert "ledger_stocklayer" in connection.introspection.table_names()

    executor = MigrationExecutor(connection)
    executor.migrate(old_target)
    reverse_apps = executor.loader.project_state(old_target).apps
    assert reverse_apps.get_model("ledger", "Customer").objects.get(pk=legacy_customer.pk).name == "Legacy Customer"
    assert reverse_apps.get_model("ledger", "Product").objects.get(pk=legacy_product.pk).price == 250
    assert "ledger_journalentry" not in connection.introspection.table_names()

    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes("ledger"))


@pytest.fixture
def supplier():
    return bm.Supplier.objects.create(name="Supplier A")


@pytest.fixture
def account():
    account, _ = bm.Account.objects.get_or_create(
        code="1000", defaults={"name": "Cash", "type": bm.Account.Type.ASSET}
    )
    return account


@pytest.fixture
def customer():
    return ExistingCustomer.objects.create(name="Profile Customer " + str(ExistingCustomer.objects.count()))
