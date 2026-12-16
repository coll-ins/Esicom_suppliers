"""Step 14 — supplier records and confidentiality."""

import pytest

from ledger.models import Role
from .conftest import make_user, logged_in

pytestmark = pytest.mark.django_db


def post(client, url, data=None):
    return client.post(url, data or {}, content_type="application/json")


def patch(client, url, data=None):
    return client.patch(url, data or {}, content_type="application/json")


def test_owner_creates_supplier_with_blank_kra_pin(owner_client):
    r = post(owner_client, "/api/ledger/suppliers/", {"name": "Acme Supplies", "kra_pin": ""})
    assert r.status_code == 201, r.content
    assert r.json()["kra_pin"] == ""


def test_staff_cannot_list_suppliers(staff_client):
    r = staff_client.get("/api/ledger/suppliers/")
    assert r.status_code in (401, 403), r.content


def test_staff_cannot_get_supplier(owner_client, staff_client):
    r = post(owner_client, "/api/ledger/suppliers/", {"name": "Hidden Co"})
    sid = r.json()["id"]
    r2 = staff_client.get(f"/api/ledger/suppliers/{sid}/")
    assert r2.status_code in (401, 403), r2.content


def test_admin_can_update_supplier(owner_client):
    r = post(owner_client, "/api/ledger/suppliers/", {"name": "Updatable"})
    sid = r.json()["id"]
    r2 = patch(owner_client, f"/api/ledger/suppliers/{sid}/", {"notes": "updated"})
    assert r2.status_code == 200, r2.content
    assert r2.json()["notes"] == "updated"


def test_supplier_detail_includes_purchase_totals(owner_client):
    r = post(owner_client, "/api/ledger/suppliers/", {"name": "Counted"})
    sid = r.json()["id"]
    r2 = owner_client.get(f"/api/ledger/suppliers/{sid}/")
    assert r2.status_code == 200
    assert r2.json()["purchase_count"] == 0
    assert r2.json()["total_purchased"] == 0
