from django.urls import path

from store import views

urlpatterns = [
    path("health/", views.health_check),
    path("categories/", views.CategoryListView.as_view()),
    path("products/", views.ProductListView.as_view()),
    path("products/<int:pk>/", views.ProductDetailView.as_view()),
    path("auth/register/", views.register_user),
    path("auth/login/", views.login_user),
    path("orders/", views.list_my_orders),
    path("orders/checkout/", views.checkout_order),
]
