"""Step 16 — FIFO stock engine and concurrent stock protection."""

import threading

import pytest

from ledger import blueprint_models as bm
from ledger import services
from ledger.models import Product, Role
from ledger.services import LedgerError

from .conftest import make_user

pytestmark = pytest.mark.django_db(transaction=True)


def _owner():
    return make_user("fifo-owner@example.com", Role.OWNER)


def test_one_layer_consumption():
    owner = _owner()
    prod = services.add_product(owner, opening_qty=5, name="FIFO one", price=10, cost_price=4)
    services.consume_fifo(owner, prod, 2, source_type="sale", source_id="1")
    prod_db = Product.objects.get(pk=prod.pk)
    layer = bm.StockLayer.objects.get(product=prod_db)
    assert layer.quantity_remaining == 3
    assert prod_db.on_hand() == 3
    assert bm.StockBalance.objects.get(product=prod_db).quantity_on_hand == 3
    assert bm.LayerConsumption.objects.filter(layer=layer).count() == 1
    lc = bm.LayerConsumption.objects.get(layer=layer)
    assert lc.quantity == 2
    assert lc.unit_cost == 4


def test_multiple_layers_partial_consumption():
    owner = _owner()
    prod = services.add_product(owner, opening_qty=3, name="FIFO multi", price=10, cost_price=5)
    services.receive_stock(owner, prod, 4, unit_cost=7)
    result = services.consume_fifo(owner, prod, 5, source_type="sale", source_id="2")
    prod_db = Product.objects.get(pk=prod.pk)
    layers = list(bm.StockLayer.objects.filter(product=prod_db).order_by("received_at", "id"))
    assert [layer.quantity_remaining for layer in layers] == [0, 2]
    assert prod_db.on_hand() == 2
    consumptions = list(bm.LayerConsumption.objects.filter(source_type="sale", source_id="2"))
    assert len(consumptions) == 2
    assert sum(c.quantity for c in consumptions) == 5
    assert result["cost"] == 3 * 5 + 2 * 7
    assert sum(c.quantity * c.unit_cost for c in consumptions) == result["cost"]


def test_insufficient_stock_rolls_back():
    owner = _owner()
    prod = services.add_product(owner, opening_qty=2, name="FIFO short", price=10, cost_price=4)
    before_layers = list(bm.StockLayer.objects.filter(product=prod).values_list("quantity_remaining", flat=True))
    before_balance = bm.StockBalance.objects.get(product=prod).quantity_on_hand
    with pytest.raises(LedgerError):
        services.consume_fifo(owner, prod, 3, source_type="sale", source_id="3")
    prod_db = Product.objects.get(pk=prod.pk)
    after_layers = list(bm.StockLayer.objects.filter(product=prod_db).values_list("quantity_remaining", flat=True))
    after_balance = bm.StockBalance.objects.get(product=prod_db).quantity_on_hand
    assert after_layers == before_layers
    assert after_balance == before_balance
    assert prod_db.on_hand() == 2
    assert bm.LayerConsumption.objects.filter(source_id="3").count() == 0


def test_balance_reconciliation():
    owner = _owner()
    prod = services.add_product(owner, opening_qty=4, name="FIFO recon", price=10, cost_price=4)
    services.consume_fifo(owner, prod, 1, source_type="sale", source_id="4")
    prod_db = Product.objects.get(pk=prod.pk)
    bal = bm.StockBalance.objects.get(product=prod_db)
    bal.quantity_on_hand = 999
    bal.save(update_fields=["quantity_on_hand"])
    reconciled = services.reconcile_stock(prod_db)
    expected = bm.StockLayer.objects.filter(product=prod_db).aggregate(
        t=__import__("django.db.models", fromlist=["Sum"]).Sum("quantity_remaining")
    )["t"]
    assert reconciled == expected
    assert bm.StockBalance.objects.get(product=prod_db).quantity_on_hand == expected
    assert prod_db.on_hand() == expected


def test_concurrent_final_unit():
    owner = _owner()
    prod = services.add_product(owner, opening_qty=1, name="FIFO concurrent", price=10, cost_price=4)

    results = []
    errors = []

    def worker():
        from django.db import close_old_connections
        close_old_connections()
        try:
            services.consume_fifo(owner, prod, 1, source_type="sale", source_id="conc")
            results.append("ok")
        except Exception as exc:  # noqa: BLE001
            errors.append(type(exc).__name__)
        finally:
            close_old_connections()

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert len(results) == 1
    assert len(errors) == 1
    prod_db = Product.objects.get(pk=prod.pk)
    assert prod_db.on_hand() == 0
