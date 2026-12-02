"""REST API views for health, catalog, auth, and transactional checkout.

Why this matters (DBMS - ACID & Concurrency):
Checkout uses @transaction.atomic + Product.objects.select_for_update() so two
concurrent buyers cannot both read stock=1 and oversell the last item. If any
item lacks stock, the entire transaction rolls back cleanly.
"""

from decimal import Decimal

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.db import connection, transaction
from django.db.models import Q
from rest_framework import generics, status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from store.models import Category, Order, OrderItem, Product
from store.serializers import (
    CategorySerializer,
    CheckoutSerializer,
    OrderSerializer,
    ProductSerializer,
    RegisterSerializer,
)


@api_view(["GET"])
def health_check(_request):
    """Verify Django and PostgreSQL connectivity."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return Response({"status": "ok", "database": "ok"})


class CategoryListView(generics.ListAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer


class ProductListView(generics.ListAPIView):
    serializer_class = ProductSerializer

    def get_queryset(self):
        qs = Product.objects.select_related("category").filter(is_active=True)
        category_slug = self.request.query_params.get("category")
        query = self.request.query_params.get("q")
        if category_slug:
            qs = qs.filter(category__slug=category_slug)
        if query:
            qs = qs.filter(Q(name__icontains=query) | Q(description__icontains=query))
        return qs


class ProductDetailView(generics.RetrieveAPIView):
    queryset = Product.objects.select_related("category").filter(is_active=True)
    serializer_class = ProductSerializer


@api_view(["POST"])
def register_user(request):
    serializer = RegisterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    user = User.objects.create_user(
        username=data["username"],
        email=data.get("email", ""),
        password=data["password"],
    )
    token, _ = Token.objects.get_or_create(user=user)
    return Response(
        {"token": token.key, "username": user.username},
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
def login_user(request):
    username = request.data.get("username", "")
    password = request.data.get("password", "")
    user = authenticate(username=username, password=password)
    if user is None:
        return Response(
            {"detail": "Invalid username or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "username": user.username})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_my_orders(request):
    orders = Order.objects.filter(user=request.user).prefetch_related("items__product")
    return Response(OrderSerializer(orders, many=True).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def checkout_order(request):
    serializer = CheckoutSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    # Merge duplicate product_ids cleanly before locking rows in deterministic order.
    requested_qty: dict[int, int] = {}
    for item in data["items"]:
        pid = item["product_id"]
        requested_qty[pid] = requested_qty.get(pid, 0) + item["quantity"]

    product_ids = sorted(requested_qty.keys())

    with transaction.atomic():
        products = {
            p.id: p
            for p in Product.objects.select_for_update().filter(id__in=product_ids, is_active=True)
        }
        if len(products) != len(product_ids):
            return Response(
                {"detail": "One or more products were not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        total = Decimal("0.00")
        for pid in product_ids:
            product = products[pid]
            qty = requested_qty[pid]
            if product.stock < qty:
                return Response(
                    {"detail": f"Insufficient stock for '{product.name}' (available: {product.stock})."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            total += product.price * qty

        order = Order.objects.create(
            user=request.user,
            full_name=data["full_name"],
            shipping_address=data["shipping_address"],
            status=Order.STATUS_CONFIRMED,
            total_amount=total,
        )

        order_items: list[OrderItem] = []
        for pid in product_ids:
            product = products[pid]
            qty = requested_qty[pid]
            product.stock -= qty
            product.save(update_fields=["stock"])
            order_items.append(
                OrderItem(
                    order=order,
                    product=product,
                    quantity=qty,
                    unit_price=product.price,
                )
            )
        OrderItem.objects.bulk_create(order_items)

    return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)
