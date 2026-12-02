from django.contrib import admin
from django.urls import path

admin.site.site_header = "AegisRAG Compliance & Ingestion Admin"
admin.site.site_title = "AegisRAG Admin"

urlpatterns = [
    path("admin/", admin.site.urls),
]
