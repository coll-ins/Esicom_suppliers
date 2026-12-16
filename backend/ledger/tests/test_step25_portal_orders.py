"""Step 25 — portal order placement and confirmation."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from ledger.models import Customer

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db
User = get_user_model()


def test_portal_order_placement(owner, paper):
    customer_user = User.objects.create_user(
        username="portal25@example.com", email="portal25@example.com", password=PASSWORD
    )
    Customer.objects.create(name="Portal Customer", email="portal25@example.com", account_user=customer_user)
    client = Client()
    login = client.post(
        "/api/ledger/auth/customer/login/",
        {"email": customer_user.email, "password": PASSWORD},
        content_type="application/json",
    )
    assert login.status_code == 200
    response = client.post(
        "/api/ledger/portal/orders/",
        {"items": [{"product_id": paper.pk, "qty": 2, "unit_price": paper.price}]},
        content_type="application/json",
    )
    assert response.status_code == 201
    assert response.json()["status"] == "placed"
    assert response.json()["lines"][0]["quantity"] == 2
