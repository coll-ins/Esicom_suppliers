import pytest

from .test_api import post

pytestmark = pytest.mark.django_db


def test_discount_credit_note_on_no_vat_invoice_must_not_add_vat(owner_client, customer):
    r = post(owner_client, "/api/ledger/sales/", {"customer_id": customer.pk, "items": [{"description": "Svc", "qty": 1, "unit_price": 1000}]})
    inv = r.json()
    inv_id = inv.get("invoice", {}).get("id") or inv.get("id")
    r = post(owner_client, f"/api/ledger/documents/{inv_id}/credit-note/",
             {"items": [{"description": "Discount", "qty": 1, "unit_price": 500, "vat_exempt": False}], "reason": "Agreed", "overpay": "credit"})
    assert r.status_code == 201, r.content
    assert r.json()["total"] == 500, f"credit note added VAT: {r.json()['total']}"
