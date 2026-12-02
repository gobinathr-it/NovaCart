"""API tests for NovaCart catalog, auth, atomic checkout, and stock protection."""

from decimal import Decimal

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from store.models import Category, Order, Product


class StoreAPITests(APITestCase):
    def setUp(self) -> None:
        self.cat = Category.objects.create(name="Electronics", slug="electronics")
        self.keyboard = Product.objects.create(
            category=self.cat,
            name="Mechanical Keyboard",
            slug="mechanical-keyboard",
            description="Tactile keyboard",
            price=Decimal("100.00"),
            stock=5,
        )

    def test_health_and_catalog_filtering(self) -> None:
        health = self.client.get("/api/health/")
        self.assertEqual(health.status_code, status.HTTP_200_OK)

        res = self.client.get("/api/products/?category=electronics&q=Keyboard")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]["name"], "Mechanical Keyboard")

    def test_register_login_and_atomic_checkout(self) -> None:
        reg = self.client.post(
            "/api/auth/register/",
            {"username": "alice", "email": "alice@example.com", "password": "password123"},
            format="json",
        )
        self.assertEqual(reg.status_code, status.HTTP_201_CREATED)
        token = reg.data["token"]

        # Unauthenticated checkout fails with 401
        unauth = self.client.post(
            "/api/orders/checkout/",
            {
                "full_name": "Alice",
                "shipping_address": "123 Main St",
                "items": [{"product_id": self.keyboard.id, "quantity": 2}],
            },
            format="json",
        )
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        # Authenticated checkout succeeds and deducts stock
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        ok = self.client.post(
            "/api/orders/checkout/",
            {
                "full_name": "Alice",
                "shipping_address": "123 Main St, City",
                "items": [{"product_id": self.keyboard.id, "quantity": 2}],
            },
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ok.data["total_amount"], "200.00")

        self.keyboard.refresh_from_db()
        self.assertEqual(self.keyboard.stock, 3)
        self.assertEqual(Order.objects.count(), 1)

    def test_checkout_rejects_insufficient_stock_and_rolls_back(self) -> None:
        user = User.objects.create_user("bob", "bob@example.com", "secret123")
        self.client.force_authenticate(user=user)

        res = self.client.post(
            "/api/orders/checkout/",
            {
                "full_name": "Bob",
                "shipping_address": "456 Oak Ave",
                "items": [{"product_id": self.keyboard.id, "quantity": 99}],
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.keyboard.refresh_from_db()
        self.assertEqual(self.keyboard.stock, 5)
        self.assertEqual(Order.objects.count(), 0)
