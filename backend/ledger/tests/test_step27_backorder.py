"""Focused test for Step 27 backorder detection."""

from datetime import date

import pytest

from ledger import services
from ledger.blueprint_models import BackorderNeed, JournalEntry, SalesOrder
from ledger.models import Alert, Customer, Role

from .conftest import item, make_user

pytestmark = pytest.mark.django_db


def test_portal_order_over_stock_creates_backorder_need_and_internal_alert():
    owner = make_user("bo27-owner@example.com", Role.OWNER)
    product = services.add_product(owner, opening_qty=2, name="Step27 item", price=100, cost_price=50)
    customer = Customer.objects.create(name="Bo Customer", email="bo27@example.com")

    # Order 5 when only 2 in stock -> shortfall of 3.
    order = services.place_portal_order(
        owner, customer, [item(product, 5)], requested_date=date.today()
    )

    assert order.status == "placed"
    lines = list(order.lines.all())
    assert len(lines) == 1
    need = BackorderNeed.objects.get(order_line=lines[0])
    assert need.shortfall_quantity == 3
    assert need.status == BackorderNeed.Status.TO_BUY
    assert Alert.objects.filter(kind="backorder").exists()

    # Customer-facing order payload has no stock/shortfall fields.
    assert not hasattr(order, "shortfall_quantity")


def test_backorder_need_not_created_when_stock_sufficient():
    owner = make_user("bo27b-owner@example.com", Role.OWNER)
    product = services.add_product(owner, opening_qty=10, name="Step27b item", price=100, cost_price=50)
    customer = Customer.objects.create(name="Bo Customer 2", email="bo27b@example.com")

    order = services.place_portal_order(
        owner, customer, [item(product, 3)], requested_date=date.today()
    )
    assert not BackorderNeed.objects.filter(order_line__order=order).exists()
    assert not Alert.objects.filter(kind="backorder").exists()


def test_received_stock_reserved_for_backorder():
    owner = make_user("bo27r-owner@example.com", Role.OWNER)
    product = services.add_product(owner, opening_qty=2, name="Step27r item", price=100, cost_price=50)
    customer = Customer.objects.create(name="Bo Customer R", email="bo27r@example.com")

    services.place_portal_order(
        owner, customer, [item(product, 5)], requested_date=date.today()
    )
    # Receive the shortfall quantity.
    services.receive_stock(owner, product, 3)

    # Reserved stock is no longer available for other sales.
    assert services.stock_balance(product) == 2
    with pytest.raises(services.LedgerError):
        services.consume_fifo(owner, product, 3, source_type="sale", source_id="other")


def test_available_stock_reserved_at_order_time():
    owner = make_user("bo27a-owner@example.com", Role.OWNER)
    product = services.add_product(owner, opening_qty=5, name="Step27a item", price=100, cost_price=50)
    customer = Customer.objects.create(name="Bo Customer A", email="bo27a@example.com")

    # Order 8 when 5 available -> shortfall 3; the 5 available must be reserved.
    services.place_portal_order(
        owner, customer, [item(product, 8)], requested_date=date.today()
    )

    assert services.stock_balance(product) == 0
    with pytest.raises(services.LedgerError):
        services.consume_fifo(owner, product, 1, source_type="sale", source_id="other")


def test_one_sale_event_per_delivery():
    owner = make_user("bo27s-owner@example.com", Role.OWNER)
    product = services.add_product(owner, opening_qty=2, name="Step27s item", price=100, cost_price=50)
    customer = Customer.objects.create(name="Bo Customer S", email="bo27s@example.com")

    order = services.place_portal_order(
        owner, customer, [item(product, 5)], requested_date=date.today()
    )
    services.receive_stock(owner, product, 3)
    # Move to out for delivery so it can be marked delivered.
    services.confirm_order(owner, order)
    services.dispatch_order(owner, order)

    services.mark_order_delivered(owner, order)
    assert JournalEntry.objects.filter(source_type="sale", source_id=order.number).count() == 1

    # Second delivery attempt does not create another sale event.
    with pytest.raises(services.LedgerError):
        services.mark_order_delivered(owner, order)
    assert JournalEntry.objects.filter(source_type="sale", source_id=order.number).count() == 1
