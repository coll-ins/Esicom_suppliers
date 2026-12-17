from datetime import date

import pytest
from django.test import override_settings
from django.utils import timezone

from ledger import controls, opening_balances
from ledger.blueprint_models import Account, JournalEntry, OpeningBalance, StockBalance, StockLayer
from ledger.models import Product, StockMovement

pytestmark = pytest.mark.django_db

URL = "/api/ledger/opening-balance/"


@pytest.fixture
def fresh_product(owner):
    p = Product.objects.create(name="Opening stock item", unit="piece", price=800, cost_price=0)
    return p


def post_json(client, url, data=None, method="post"):
    fn = getattr(client, method)
    return fn(url, data or {}, content_type="application/json")


def full_figures(product, customer):
    return {
        "cut_off_date": "2027-01-01",
        "figures": {
            "stock": [{"product_id": product.pk, "quantity": 10, "unit_cost": 500}],
            "cash": 2000,
            "mpesa": 1000,
            "bank": 3000,
            "receivables": [{"customer_id": customer.pk, "amount": 1500}],
            "other_assets": [{"account_code": "1900", "description": "Rent deposit", "amount": 500}],
            "liabilities": [{"account_code": "2900", "description": "Supplier loan", "amount": 1000}],
        },
    }


def test_owner_can_preview_opening_balances(owner_client, fresh_product, customer):
    res = owner_client.get(URL)
    assert res.status_code == 200
    data = res.json()
    assert data["record"]["status"] == "draft"
    assert data["record"]["cut_off_date"] == "2027-01-01"
    assert data["options"]["products"][0]["id"] == fresh_product.pk

    payload = full_figures(fresh_product, customer)
    res = post_json(owner_client, URL + "preview/", payload)
    assert res.status_code == 200, res.content
    preview = res.json()["preview"]
    assert preview["stock_value"] == 5000
    assert preview["receivables_total"] == 1500
    assert preview["cash_total"] == 6000
    assert preview["assets_total"] == 13000
    assert preview["liabilities_total"] == 1000
    assert preview["equity_amount"] == 12000
    assert preview["debit_total"] == preview["credit_total"] == 13000
    assert preview["balanced"] is True
    lines = {line["account_code"]: line for line in preview["lines"]}
    assert lines["1200"]["debit"] == 5000
    assert lines["1000"]["debit"] == 2000
    assert lines["1010"]["debit"] == 1000
    assert lines["1020"]["debit"] == 3000
    assert lines["1100"]["debit"] == 1500
    assert lines["1900"]["debit"] == 500
    assert lines["2900"]["credit"] == 1000
    assert lines["3100"]["credit"] == 12000


def test_preview_handles_liabilities_above_assets(owner_client, customer):
    payload = {
        "cut_off_date": "2027-01-01",
        "figures": {"liabilities": [{"account_code": "2900", "description": "Loan", "amount": 4000}]},
    }
    res = post_json(owner_client, URL + "preview/", payload)
    assert res.status_code == 200, res.content
    preview = res.json()["preview"]
    lines = {line["account_code"]: line for line in preview["lines"]}
    assert lines["3100"]["debit"] == 4000
    assert lines["2900"]["credit"] == 4000
    assert preview["balanced"] is True


def test_owner_saves_approves_and_posts_opening_balances(owner_client, owner, fresh_product, customer):
    payload = full_figures(fresh_product, customer)
    res = post_json(owner_client, URL, payload, method="put")
    assert res.status_code == 200, res.content
    data = res.json()
    digest = data["preview"]["digest"]
    assert data["record"]["status"] == "draft"

    # Posting before approval is refused.
    res = post_json(owner_client, URL + "post/", {"digest": digest})
    assert res.status_code == 400
    assert "approve" in res.json()["detail"].lower()
    assert JournalEntry.objects.count() == 0

    # Wrong digest or blank name is refused.
    res = post_json(owner_client, URL + "approve/", {"approved_name": "Esther", "digest": "bad"})
    assert res.status_code == 400
    res = post_json(owner_client, URL + "approve/", {"approved_name": "", "digest": digest})
    assert res.status_code == 400

    res = post_json(owner_client, URL + "approve/", {"approved_name": "Esther", "digest": digest})
    assert res.status_code == 200, res.content
    approved = res.json()["record"]
    assert approved["status"] == "approved"
    assert approved["approved_name"] == "Esther"

    res = post_json(owner_client, URL + "post/", {"digest": digest})
    assert res.status_code == 200, res.content
    posted = res.json()["record"]
    assert posted["status"] == "posted"
    assert posted["journal_number"]

    record = OpeningBalance.objects.get()
    assert record.status == OpeningBalance.Status.POSTED
    assert record.posted_at is not None
    entry = record.journal_entry
    assert entry.source_type == "opening_balance"
    assert entry.effective_date == date(2027, 1, 1)
    assert entry.lines.count() == 8

    fresh_product.refresh_from_db()
    assert fresh_product.cost_price == 500
    movement = StockMovement.objects.get(product=fresh_product, kind=StockMovement.Kind.OPENING)
    assert movement.qty == 10 and movement.unit_cost == 500
    layer = StockLayer.objects.get(product=fresh_product, source_type="opening")
    assert layer.quantity_received == 10 and layer.quantity_remaining == 10 and layer.unit_cost == 500
    assert StockBalance.objects.get(product=fresh_product).quantity_on_hand == 10

    balances = {
        line.account.code: (line.debit, line.credit)
        for line in entry.lines.select_related("account")
    }
    assert balances["1200"] == (5000, 0)
    assert balances["3100"] == (0, 12000)
    assert balances["2900"] == (0, 1000)
    assert controls.reconcile()["balanced"] is True

    # A posted opening balance is locked.
    res = post_json(owner_client, URL + "post/", {"digest": digest})
    assert res.status_code == 400
    res = post_json(owner_client, URL, payload, method="put")
    assert res.status_code == 400


def test_editing_approved_draft_requires_new_approval(owner_client, fresh_product, customer):
    payload = full_figures(fresh_product, customer)
    res = post_json(owner_client, URL, payload, method="put")
    digest = res.json()["preview"]["digest"]
    assert post_json(owner_client, URL + "approve/", {"approved_name": "Esther", "digest": digest}).status_code == 200

    payload["figures"]["cash"] = 2500
    res = post_json(owner_client, URL, payload, method="put")
    assert res.status_code == 200
    assert res.json()["record"]["status"] == "draft"
    assert res.json()["record"]["approved_name"] == ""
    res = post_json(owner_client, URL + "post/", {"digest": res.json()["preview"]["digest"]})
    assert res.status_code == 400
    assert JournalEntry.objects.count() == 0


def test_product_with_stock_history_is_refused_at_post(owner_client, owner, paper, customer):
    payload = {
        "cut_off_date": "2027-01-01",
        "figures": {"stock": [{"product_id": paper.pk, "quantity": 2, "unit_cost": 100}], "cash": 500},
    }
    res = post_json(owner_client, URL, payload, method="put")
    digest = res.json()["preview"]["digest"]
    assert post_json(owner_client, URL + "approve/", {"approved_name": "Owner", "digest": digest}).status_code == 200
    res = post_json(owner_client, URL + "post/", {"digest": digest})
    assert res.status_code == 400
    assert "already has stock records" in res.json()["detail"]
    assert JournalEntry.objects.count() == 0
    assert OpeningBalance.objects.get().status == OpeningBalance.Status.APPROVED


def test_staff_cannot_use_opening_balances(staff_client, fresh_product, customer):
    assert staff_client.get(URL).status_code in (401, 403)
    payload = full_figures(fresh_product, customer)
    assert post_json(staff_client, URL, payload, method="put").status_code in (401, 403)
    assert post_json(staff_client, URL + "preview/", payload).status_code in (401, 403)
    assert post_json(staff_client, URL + "approve/", {"approved_name": "Staff"}).status_code in (401, 403)
    assert post_json(staff_client, URL + "post/", {}).status_code in (401, 403)


@override_settings(TIME_ZONE="Africa/Nairobi")
def test_opening_stock_occurred_at_is_cut_off_midnight_nairobi(owner_client, fresh_product, customer):
    payload = full_figures(fresh_product, customer)
    res = post_json(owner_client, URL, payload, method="put")
    digest = res.json()["preview"]["digest"]
    post_json(owner_client, URL + "approve/", {"approved_name": "Esther", "digest": digest})
    post_json(owner_client, URL + "post/", {"digest": digest})
    movement = StockMovement.objects.get(product=fresh_product, kind=StockMovement.Kind.OPENING)
    local = timezone.localtime(movement.occurred_at)
    assert (local.year, local.month, local.day, local.hour, local.minute) == (2027, 1, 1, 0, 0)
    assert day_str(local) == "2027-01-01"


def day_str(value):
    return value.strftime("%Y-%m-%d")


def test_invalid_figures_are_rejected(owner_client, fresh_product):
    cases = [
        {"figures": {"cash": -1}},
        {"figures": {"cash": "10.50"}},
        {"figures": {"stock": [{"product_id": fresh_product.pk, "quantity": 0, "unit_cost": 100}]}},
        {"figures": {"other_assets": [{"account_code": "2900", "description": "Wrong type", "amount": 100}]}},
        {
            "figures": {"other_assets": [{"account_code": "1900", "description": "x", "amount": 100}]},
            "cut_off_date": "bad",
        },
    ]
    for case in cases:
        res = post_json(owner_client, URL + "preview/", case)
        assert res.status_code == 400, case
    assert opening_balances.parse_cut_off("") == date(2027, 1, 1)
    assert Account.objects.filter(code="3100").exists()
