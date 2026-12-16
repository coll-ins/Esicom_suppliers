"""Step 24 — customer portal account and catalogue visibility."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from ledger.models import Customer

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db
User = get_user_model()


def test_portal_catalogue_hides_quantities(owner, paper):
    product = paper
    customer_user = User.objects.create_user(
        username="portal24@example.com", email="portal24@example.com", password=PASSWORD
    )
    Customer.objects.create(name="Portal Customer", email="portal24@example.com", account_user=customer_user)
    client = Client()
    login = client.post(
        "/api/ledger/auth/customer/login/",
        {"email": customer_user.email, "password": PASSWORD},
        content_type="application/json",
    )
    assert login.status_code == 200
    response = client.get("/api/ledger/portal/catalogue/")
    assert response.status_code == 200
    assert any(row["name"] == product.name for row in response.json())
    for row in response.json():
        assert "on_hand" not in row
        assert "status" not in row
