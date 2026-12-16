"""Focused test: auto-confirm honours BusinessSettings.order_auto_confirm_hours."""

import pytest
from django.utils import timezone
from datetime import timedelta

from ledger import services
from ledger.blueprint_models import SalesOrder
from ledger.models import BusinessSettings, Role

from .conftest import make_user

pytestmark = pytest.mark.django_db


def test_auto_confirm_uses_configured_hours_and_requires_dispatch():
    owner = make_user("ac26-owner@example.com", Role.OWNER)
    customer = __import__("ledger.models", fromlist=["Customer"]).Customer.objects.create(
        name="Acme", phone="+254712345678", email="acme26@example.com"
    )

    bs = BusinessSettings.load()
    bs.order_auto_confirm_hours = 1
    bs.save()

    # Dispatched long enough ago -> auto-confirms.
    dispatched = SalesOrder.objects.create(
        number="ESI-ORD-AC26-1",
        customer=customer,
        status=SalesOrder.Status.OUT_FOR_DELIVERY,
        requested_date=timezone.now().date(),
        dispatched_at=timezone.now() - timedelta(hours=2),
    )
    # Never dispatched -> stays out for delivery.
    not_dispatched = SalesOrder.objects.create(
        number="ESI-ORD-AC26-2",
        customer=customer,
        status=SalesOrder.Status.OUT_FOR_DELIVERY,
        requested_date=timezone.now().date(),
    )
    # Dispatched too recently -> stays out for delivery.
    recent = SalesOrder.objects.create(
        number="ESI-ORD-AC26-3",
        customer=customer,
        status=SalesOrder.Status.OUT_FOR_DELIVERY,
        requested_date=timezone.now().date(),
        dispatched_at=timezone.now(),
    )

    services.auto_confirm_deliveries()

    dispatched.refresh_from_db()
    not_dispatched.refresh_from_db()
    recent.refresh_from_db()

    assert dispatched.status == SalesOrder.Status.DELIVERED
    assert dispatched.delivery_confirmed_by == SalesOrder.ConfirmedBy.AUTOMATIC
    assert not_dispatched.status == SalesOrder.Status.OUT_FOR_DELIVERY
    assert recent.status == SalesOrder.Status.OUT_FOR_DELIVERY
