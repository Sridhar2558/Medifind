# MediFind Backend & Admin System

**MediFind** is a medicine discovery and nearby medical shop price-comparison backend built with **Django 5.x + Django REST Framework**.

> **Business Model Note:** MediFind is **NOT** an e-commerce store. There is **no cart, no online medicine ordering, no delivery, and no prescription upload**. Customers search medicines, compare prices/MRP/discounts/offers across nearby licensed shops, view timings/directions/contact details, and visit the shop physically. Online payments (Razorpay / Stripe) apply **exclusively** to **shopkeeper subscription plans**.

---

## Architecture & Apps

| App | Responsibility |
| --- | --- |
| `apps.core` | `TimeStampedModel`, PostGIS/Haversine geolocation, DRF permissions, throttles, upload validators, `AuditLog`, CMS (`ContentPage`), `ReportIncorrectData`, CSV exports, custom Admin KPI dashboard, `seed_medifind` command |
| `apps.accounts` | Custom `User` (`admin`, `shopkeeper`, `user`), `OTPVerification`, JWT auth with rotation & blacklist, profile management |
| `apps.shops` | `MedicalShop`, `ShopImage`, `ShopStaff`, `ShopOffer`, `ShopInventory`, open/closed timing computation, bulk CSV/Excel import, nearby discovery, admin approval workflow |
| `apps.medicines` | `TherapeuticCategory`, `MedicineMaster`, `MedicineImage`, PostgreSQL FTS + portable fallback, nearby search + Redis caching + price comparison engine |
| `apps.subscriptions` | `SubscriptionPlan`, `ShopSubscription`, `@require_plan_feature` decorator, `HasPlanFeature` permission, 3-day grace period, downgrade product-hiding, 7/3/1-day reminders |
| `apps.payments` | `PaymentTransaction`, Razorpay & Stripe adapters, webhook signature verification + activation, ReportLab PDF tax invoice generation |
| `apps.notifications` | `Notification`, Firebase Cloud Messaging (FCM) integration, price-drop alerts, new-offer alerts, admin broadcasts |
| `apps.analytics` | `SearchLog`, `ShopViewLog`, shopkeeper analytics & nearby demand insights, platform KPIs, weekly demand reports |
| `apps.favorites` | `FavoriteShop`, `FavoriteMedicine` (wishlist) |
| `apps.reviews` | `Review` with shopkeeper reply and signal-based `rating_avg`/`review_count` updates |

---

## Quick Start (Local Development)

```bash
cd medifind
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements/dev.txt

cp .env.example .env
python manage.py migrate
python manage.py seed_medifind
python manage.py runserver
```

Demo accounts created by `seed_medifind`:
- **Super Admin:** `admin@medifind.in` / `Admin@12345`
- **Shopkeeper (Premium):** `apollo.owner@medifind.in` / `Shop@12345`
- **Shopkeeper (Trial):** `wellness.owner@medifind.in` / `Shop@12345`
- **Customer:** `customer@medifind.in` / `User@12345`

API Documentation:
- Swagger UI: `http://localhost:8000/api/docs/`
- Redoc: `http://localhost:8000/api/redoc/`
- OpenAPI Schema: `http://localhost:8000/api/schema/`
- Postman Collection: `docs/MediFind.postman_collection.json`
- Django Admin Dashboard: `http://localhost:8000/admin/`

---

## Docker Compose (Production Stack)

```bash
cp .env.example .env
# Edit .env with real secrets, Razorpay/Stripe keys, S3/Cloudinary creds
docker compose up --build -d
docker compose exec web python manage.py seed_medifind
```

Services started:
- `db` (`postgis/postgis:16-3.4`)
- `redis` (`redis:7-alpine`)
- `web` (Gunicorn + Django 5.x, runs migrations & `collectstatic`)
- `celery` (Async worker for broadcasts, reminders, demand reports)
- `celery-beat` (Scheduled expiry transitions, reminders, OTP cleanup)
- `nginx` (Reverse proxy serving `/static/`, `/media/`, and `/api/`)

---

## Running Tests

```bash
pytest --cov=apps --cov-report=term-missing
```

Tests run against fast in-memory SQLite with the Haversine geo fallback and eager Celery execution.

---

## Subscription Feature Gating

Protect any shopkeeper DRF view method with `@require_plan_feature`:

```python
from apps.subscriptions.decorators import require_plan_feature

class ShopAnalyticsView(APIView):
    @require_plan_feature("analytics")
    def get(self, request):
        ...
```

When a shop downgrades or expires:
- Existing inventory data is **never deleted**.
- Items above `plan.max_products` are marked `is_hidden_by_plan=True` and excluded from public search results until upgraded/renewed.
- Expired subscriptions enter a **3-day grace period** before transitioning to `expired`.
