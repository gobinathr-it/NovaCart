"""Idempotent seed command populating starter e-commerce categories, products, and demo user."""

from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from store.models import Category, Product


SAMPLE_CATALOG = [
    (
        "Electronics",
        "electronics",
        [
            (
                "Mechanical Keyboard Pro",
                "mechanical-keyboard-pro",
                "Hot-swappable 75% tactile mechanical keyboard with aluminum frame.",
                Decimal("119.00"),
                18,
                "https://images.unsplash.com/photo-1587829741301-dc798b83add3?auto=format&fit=crop&w=600&q=80",
            ),
            (
                "Noise-Canceling Headphones",
                "noise-canceling-headphones",
                "Wireless over-ear ANC headphones with 35-hour battery life.",
                Decimal("189.00"),
                12,
                "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=600&q=80",
            ),
            (
                "USB-C GaN Fast Charger 65W",
                "usbc-gan-charger-65w",
                "Compact dual-port PD charger for laptops and phones.",
                Decimal("39.00"),
                35,
                "https://images.unsplash.com/photo-1583863788434-e58a36330cf0?auto=format&fit=crop&w=600&q=80",
            ),
        ],
    ),
    (
        "Workspace",
        "workspace",
        [
            (
                "Ergonomic Laptop Stand",
                "ergonomic-laptop-stand",
                "Adjustable ventilated aluminum riser for better posture.",
                Decimal("45.00"),
                25,
                "https://images.unsplash.com/photo-1527443224154-c4a3942d3acf?auto=format&fit=crop&w=600&q=80",
            ),
            (
                "Minimalist Desk Mat",
                "minimalist-desk-mat",
                "Water-resistant vegan leather desk pad (900x400mm).",
                Decimal("29.00"),
                40,
                "https://images.unsplash.com/photo-1593642632559-0c6d3fc62b89?auto=format&fit=crop&w=600&q=80",
            ),
        ],
    ),
    (
        "Apparel",
        "apparel",
        [
            (
                "Developer Heavyweight Hoodie",
                "developer-heavyweight-hoodie",
                "420gsm organic cotton fleece hoodie in slate charcoal.",
                Decimal("64.00"),
                20,
                "https://images.unsplash.com/photo-1556821840-3a63f95609a7?auto=format&fit=crop&w=600&q=80",
            ),
        ],
    ),
]


class Command(BaseCommand):
    help = "Seed sample categories, products, and a demo customer account."

    def handle(self, *args, **options) -> None:
        for cat_name, cat_slug, items in SAMPLE_CATALOG:
            category, _ = Category.objects.get_or_create(
                slug=cat_slug, defaults={"name": cat_name}
            )
            for name, slug, desc, price, stock, image_url in items:
                Product.objects.get_or_create(
                    slug=slug,
                    defaults={
                        "category": category,
                        "name": name,
                        "description": desc,
                        "price": price,
                        "stock": stock,
                        "image_url": image_url,
                        "is_active": True,
                    },
                )

        if not User.objects.filter(username="demo").exists():
            User.objects.create_user("demo", "demo@novacart.local", "demo1234")

        self.stdout.write(self.style.SUCCESS("Seeded NovaCart catalog & demo account."))
