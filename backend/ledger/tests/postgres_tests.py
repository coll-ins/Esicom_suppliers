from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, connections, transaction
from django.test import Client

from ledger import accounting, permissions, services
from ledger.models import Customer, Document, Product, Profile, Role, StockMovement

pytestmark = pytest.mark.django_db(transaction=True)

PASSWORD = "PostgreSQL-Test-Only-Password-9"


def create_owner():
    user_model = get_user_model()
    user = user_model.objects.create_user(
        username="postgres-owner@example.com",
        email="postgres-owner@example.com",
        password=PASSWORD,
    )
    Profile.objects.create(user=user, role=Role.OWNER)
    permissions.assign_role(user, Role.OWNER)
    # TransactionTestCase flushes tables between tests, including the seeded chart.
    accounting.seed_chart_of_accounts()
    return user


def logged_in_client():
    client = Client()
    response = client.post(
        "/api/ledger/auth/login/",
        {"email": "postgres-owner@example.com", "password": PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200
    return client


def test_postgres_settings_use_distinct_test_databases(settings):
    assert connection.vendor == "postgresql"
    default_test_name = settings.DATABASES["default"]["TEST"]["NAME"]
    neon_test_name = settings.DATABASES["neon"]["TEST"]["NAME"]
    assert default_test_name.startswith("test_esicom_test_")
    assert neon_test_name.startswith("test_esicom_test_")
    assert default_test_name != neon_test_name


def test_postgres_unique_constraint_rejects_case_insensitive_duplicate():
    Product.objects.create(name="PostgreSQL constraint", price=10)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Product.objects.create(name="postgresql constraint", price=20)


def test_postgres_row_lock_blocks_a_second_transaction():
    assert connection.vendor == "postgresql"
    customer = Customer.objects.create(name="Locking test customer")
    locked = Event()
    release = Event()
    contender_started = Event()
    contender_acquired = Event()

    def hold_lock():
        connections.close_all()
        try:
            with transaction.atomic():
                from ledger.models import Customer

                Customer.objects.select_for_update().get(pk=customer.pk)
                locked.set()
                if not release.wait(timeout=10):
                    raise TimeoutError("Timed out waiting to release the PostgreSQL row lock.")
        finally:
            connections.close_all()

    def acquire_after_wait():
        connections.close_all()
        try:
            with transaction.atomic():
                contender_started.set()
                from ledger.models import Customer

                Customer.objects.select_for_update().get(pk=customer.pk)
                contender_acquired.set()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(hold_lock)
        assert locked.wait(timeout=5), "The first transaction did not acquire its row lock."
        second = executor.submit(acquire_after_wait)
        try:
            assert contender_started.wait(timeout=5), "The second transaction did not start."
            assert not contender_acquired.wait(timeout=0.25), "The second transaction bypassed the row lock."
        finally:
            release.set()
        first.result(timeout=5)
        second.result(timeout=5)


def test_postgres_concurrent_duplicate_sale_request_is_recorded_once():
    owner = create_owner()
    product = services.add_product(
        owner,
        opening_qty=10,
        name="Concurrent PostgreSQL sale",
        price=100,
        cost_price=75,
    )
    clients = [logged_in_client(), logged_in_client()]
    barrier = Barrier(2)
    payload = {
        "walk_in": True,
        "items": [{"product_id": product.pk, "qty": 1}],
        "paid_now": {"amount": 116, "method": "cash"},
    }

    def submit(client):
        connections.close_all()
        try:
            barrier.wait(timeout=10)
            response = client.post(
                "/api/ledger/sales/",
                payload,
                content_type="application/json",
                HTTP_IDEMPOTENCY_KEY="postgres-concurrent-sale",
            )
            return response.status_code, response.json()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(submit, clients))

    assert [status for status, _ in results] == [201, 201], results
    assert results[0][1]["invoice"]["number"] == results[1][1]["invoice"]["number"]
    assert Document.objects.count() == 1
    assert StockMovement.objects.filter(product=product, kind=StockMovement.Kind.SALE).count() == 1
    product.refresh_from_db()
    assert product.on_hand() == 9
