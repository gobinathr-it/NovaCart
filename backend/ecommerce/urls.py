"""Root URL routing for Django Admin and Store REST API."""

from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "NovaCart E-Commerce Admin"
admin.site.site_title = "NovaCart Admin"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("store.urls")),
]
