import pytest

from .test_api import post

pytestmark = pytest.mark.django_db


def test_discount_credit_note_on_no_vat_invoice_must_not_add_vat(owner_client, customer):
    owner_client.put("/api/ledger/settings/", {"vat_enabled": False}, content_type="application/json")
    r = post(
        owner_client,
        "/api/ledger/sales/",
        {"customer_id": customer.pk, "items": [{"description": "Svc", "qty": 1, "unit_price": 1000}]},
    )
    inv = r.json()
    inv_id = inv.get("invoice", {}).get("id") or inv.get("id")
    invoice_line_id = inv["invoice"]["lines"][0]["id"]
    r = post(
        owner_client,
        f"/api/ledger/documents/{inv_id}/credit-note/",
        {
            "items": [
                {
                    "invoice_line_id": invoice_line_id,
                    "mode": "discount",
                    "description": "Discount",
                    "amount": 500,
                }
            ],
            "reason": "Agreed",
            "overpay": "credit",
        },
    )
    assert r.status_code == 201, r.content
    assert r.json()["total"] == 500, f"credit note added VAT: {r.json()['total']}"


def test_inclusive_vat_snapshot_is_reversed_by_credit_note(owner_client, customer):
    r = post(
        owner_client,
        "/api/ledger/sales/",
        {
            "customer_id": customer.pk,
            "with_vat": True,
            "items": [{
                "description": "Taxable service",
                "qty": 1,
                "unit_price": 754,
                "tax_treatment": "standard_rated",
            }],
        },
    )
    assert r.status_code == 201, r.content
    invoice = r.json()["invoice"]
    line = invoice["lines"][0]
    assert (invoice["subtotal"], invoice["vat"], invoice["total"]) == (650, 104, 754)
    assert line["price_includes_vat"] is True and line["apply_vat"] is True

    credit = post(
        owner_client,
        f"/api/ledger/documents/{invoice['id']}/credit-note/",
        {
            "items": [{"invoice_line_id": line["id"], "mode": "line", "qty": 1}],
            "reason": "Customer credit",
            "overpay": "credit",
        },
    )
    assert credit.status_code == 201, credit.content
    note = credit.json()
    assert (note["subtotal"], note["vat"], note["total"]) == (650, 104, 754)
