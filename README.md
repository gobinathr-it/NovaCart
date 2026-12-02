# NovaCart — E-Commerce Website (React + Django + PostgreSQL + Docker)

A clean, containerized full-stack e-commerce storefront built with **React (Vite)**, **Django + Django REST Framework**, and **PostgreSQL**.

## Architecture

```mermaid
flowchart LR
    Buyer["Shopper Browser (React Vite :5174)"] -->|"REST JSON + Token Auth"| API["Django + DRF (:8001)"]
    Admin["Store Manager (:8001/admin/)"] --> API
    API -->|"ACID Transactions + Row Locks"| PG["PostgreSQL 16 (ecommerce_db)"]
```

## Features
- **Product Catalog & Filtering:** Browse products by category or search query (`GET /api/products/?category=...&q=...`).
- **Token Authentication:** Register (`POST /api/auth/register/`), sign in (`POST /api/auth/login/`), and view past orders (`GET /api/orders/`).
- **Race-Safe Checkout (`@transaction.atomic` + `select_for_update`):** Deducts stock atomically in PostgreSQL so two concurrent shoppers cannot oversell the last item.
- **Django Admin:** Manage categories, products, inventory, and orders at `http://localhost:8001/admin/`.
- **Starter Seed Data:** Automatically seeds 6 products across 3 categories plus demo buyer `demo` / `demo1234`.

## Quick Start (Docker Compose)
```bash
docker compose up --build
```
- **Storefront (React):** `http://localhost:5174`
- **Backend API Health:** `http://localhost:8001/api/health/`
- **Django Admin:** `http://localhost:8001/admin/`

To create a Django Admin superuser:
```bash
docker compose exec backend python manage.py createsuperuser
```

## Running Tests Locally
```bash
python backend/manage.py test store
```
