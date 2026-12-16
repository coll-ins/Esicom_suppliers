"""Step 13 — product catalogue, unit rules and selling-price history."""

from ledger import services, blueprint_models as bm
from ledger.models import Role, Product
from .conftest import make_user

import pytest

pytestmark = pytest.mark.django_db


def test_owner_creates_product_with_price(owner):
    p = services.add_product(owner, name="Widget", price=100, unit="piece", opening_qty=0)
    assert p.pk
    assert p.price == 100
    assert p.active is True


def test_price_change_recorded_in_history(owner):
    p = services.add_product(owner, name="Gadget", price=50, unit="piece", opening_qty=0)
    services.change_product_price(owner, p, 75)
    p.refresh_from_db()
    assert p.price == 75
    hist = bm.ProductPriceHistory.objects.filter(product=p)
    assert hist.count() == 1
    h = hist.first()
    assert h.old_price == 50
    assert h.new_price == 75
    assert h.changed_by_id == owner.pk


def test_zero_price_rejected(owner):
    p = services.add_product(owner, name="Thing", price=10, unit="piece", opening_qty=0)
    with pytest.raises(Exception):
        services.change_product_price(owner, p, 0)


def test_staff_cannot_change_price(owner, staff):
    p = services.add_product(owner, name="Item", price=10, unit="piece", opening_qty=0)
    with pytest.raises(Exception):
        services.change_product_price(staff, p, 20)
