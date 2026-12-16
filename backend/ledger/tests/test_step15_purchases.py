"""Step 15 — purchasing and receipt of inventory."""

import pytest

from ledger import services, blueprint_models as bm
from ledger.models import Role, Product
from .conftest import make_user, logged_in

pytestmark = pytest.mark.django_db


def post(client, url, data=None, key=None):
    headers = {}
    if key:
        headers["HTTP_IDEMPOTENCY_KEY"] = key
    return client.post(url, data or {}, content_type="application/json", **headers)


def test_purchase_creates_layer_movement_and_journal(owner):
    from django.utils import timezone
    owner_u = owner
    sup = bm.Supplier.objects.create(name="Sup", created_by=owner_u)
    prod = services.add_product(owner_u, name="P", price=10, unit="piece", opening_qty=0)
    occ = timezone.now()
    pur = services.create_purchase(owner_u, sup, "cash", "R1", occ, [{"product": prod, "quantity": 3, "unit_cost": 5, "vat_amount": 0}])
    assert pur.number.startswith("ESI-PUR-")
    assert bm.StockLayer.objects.filter(product=prod).count() == 1
    layer = bm.StockLayer.objects.get(product=prod)
    assert layer.quantity_received == 3
    assert layer.quantity_remaining == 3
    assert layer.unit_cost == 5
    assert prod.on_hand() == 3
    from ledger.blueprint_models import JournalEntry
    assert JournalEntry.objects.filter(source_type="purchase", source_id=pur.number).count() == 1


def test_invalid_payment_method_rejected(owner):
    from django.utils import timezone
    sup = bm.Supplier.objects.create(name="Sup2", created_by=owner)
    prod = services.add_product(owner, name="P2", price=10, unit="piece", opening_qty=0)
    with pytest.raises(Exception):
        services.create_purchase(owner, sup, "credit", "R", timezone.now(), [{"product": prod, "quantity": 1, "unit_cost": 5}])


def test_retry_does_not_duplicate(owner_client):
    # create supplier and product via service using owner fixture? owner_client logs in owner@example.com
    from django.contrib.auth import get_user_model
    from ledger.models import Profile
    # use API flow
    r = post(owner_client, "/api/ledger/suppliers/", {"name": "SupAPI"})
    sid = r.json()["id"]
    # product
    pr = post(owner_client, "/api/ledger/products/", {"name": "ProdAPI", "price": 10, "unit": "piece"})
    pid = pr.json()["id"]
    import datetime
    payload = {
        "supplier": sid,
        "payment_method": "cash",
        "reference": "R",
        "occurred_at": "2026-12-15",
        "lines": [{"product": pid, "quantity": 2, "unit_cost": 4}],
    }
    r1 = post(owner_client, "/api/ledger/purchases/", payload, key="pur-key-1")
    assert r1.status_code == 201, r1.content
    r2 = post(owner_client, "/api/ledger/purchases/", payload, key="pur-key-1")
    assert r2.status_code == 201, r2.content
    # same purchase returned
    assert r1.json()["number"] == r2.json()["number"]
    from ledger import blueprint_models as bm
    assert bm.Purchase.objects.count() == 1
    assert bm.StockLayer.objects.count() == 1
