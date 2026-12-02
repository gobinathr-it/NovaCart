"""E-Commerce Django ORM models mapped to normalized PostgreSQL tables.

Why this matters (DBMS):
1. Normalization (3NF): Categories, Products, Orders, and OrderItems live in
   separate tables with foreign keys, avoiding duplicated product or customer data.
2. Composite Indexes: (category, -created_at) and (user, -created_at) speed up
   catalog filtering and "my order history" queries with O(log N) index scans.
3. Snapshot Price: OrderItem.unit_price stores the price at purchase time so later
   catalog price edits never alter historical invoices.
"""

from django.conf import settings
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, related_name="products", on_delete=models.PROTECT)
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField(default=0)
    image_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["category", "-created_at"], name="idx_prod_cat_created"),
            models.Index(fields=["is_active"], name="idx_prod_active"),
        ]

    def __str__(self) -> str:
        return f"{self.name} (${self.price})"


class Order(models.Model):
    STATUS_PENDING = "pending"
    STATUS_CONFIRMED = "confirmed"
    STATUS_SHIPPED = "shipped"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_CONFIRMED, "Confirmed"),
        (STATUS_SHIPPED, "Shipped"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="orders", on_delete=models.CASCADE
    )
    full_name = models.CharField(max_length=140)
    shipping_address = models.TextField()
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_CONFIRMED)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="idx_order_user_created"),
        ]

    def __str__(self) -> str:
        return f"Order #{self.id} by {self.user.username} (${self.total_amount})"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, related_name="order_items", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self) -> str:
        return f"{self.quantity}x {self.product.name}"
