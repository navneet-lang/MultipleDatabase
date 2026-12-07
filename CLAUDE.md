# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

A multi-vendor marketplace backend (Django REST Framework) with a separate React/Vite frontend. The defining trait of this codebase is that it deliberately spans **two databases** with no ORM bridging them — see "Dual-database architecture" below before touching `products`, `cart`, or `orders`.

## Commands

### Backend (Django, run from repo root)

```bash
# local dev (requires Postgres/Mongo/Redis reachable — see docker-compose.yml for expected hosts/creds,
# or just run the whole stack via Docker — see below)
python manage.py runserver
python manage.py migrate
python manage.py test                       # all apps
python manage.py test apps.orders           # single app
python manage.py test apps.orders.tests.ClassName.test_method   # single test

# project-specific management commands
python manage.py ensure_mongo_indexes        # (re)create text/shop/category indexes on the Mongo `products` collection — idempotent
python manage.py setup_google_oauth          # apps/users/management/commands/setup_google_oauth.py
```

### Full stack via Docker Compose

```bash
docker compose up --build       # postgres (postgis), mongo, redis, django (web), celery_worker
docker compose exec web python manage.py <command>
docker compose logs -f web
```
`entrypoint.sh` waits for Postgres, runs migrations, collects static (if `DJANGO_COLLECTSTATIC=1`), then runs gunicorn (`DJANGO_ENV=production`) or `runserver` otherwise.

### Frontend (`frotnend/` — note the typo'd directory name, not "frontend")

```bash
cd frotnend
npm run dev        # vite dev server
npm run build
npm run lint        # oxlint
npm run preview
```

## Architecture

### Dual-database architecture — the core thing to understand

- **PostgreSQL** holds all relational/identity data: `users`, `shops`, `cart` (CartItem), `orders` (Order/OrderItem). These are normal Django models with migrations.
- **MongoDB** holds `products` only, accessed via raw `pymongo` through `core/mongo.py` (`get_mongo_db()`), **not** Django ORM/ODM. `apps/products/models.py` intentionally has no model classes — all CRUD lives directly in `apps/products/views.py` using `db.products.{find,insert_one,update_one,aggregate,...}`.
- There is **no foreign-key integrity across the two databases**. Postgres rows reference Mongo documents by storing the Mongo ObjectId as a plain string:
  - `CartItem.product_id` (apps/cart/models.py)
  - `OrderItem.product_id` (apps/orders/models.py)
  - These fields are **not** validated against Mongo at the DB layer — application code must look up the product in Mongo and handle the not-found case itself.
- Price snapshotting: `OrderItem` stores its own `name`/`price` captured at checkout time, since the live product record (in Mongo) can change later. `CartItem` does the opposite — it stores no price and re-fetches current price/name/stock from Mongo at display time.
- When adding a products feature, decide up front whether the data is identity/analytics-safe-to-join (→ Postgres model) or product-catalog data (→ Mongo document in `apps/products/views.py` + corresponding index in `ensure_mongo_indexes` if it needs querying/sorting).

### Auth: cookie-based JWT, not header-based

- `core/cookies.py` sets/reads httpOnly `access_token`/`refresh_token` cookies (names configurable via `AUTH_ACCESS_COOKIE_NAME`/`AUTH_REFRESH_COOKIE_NAME`). Refresh cookie is scoped to path `/api/auth/refresh/`.
- `core/authentication.py` (`CookieJWTAuthentication`, the `DEFAULT_AUTHENTICATION_CLASSES` in `config/settings.py`) overrides `JWTAuthentication` to pull the raw token from the cookie first, falling back to the `Authorization` header for non-browser clients.
- Login paths: username/password (`apps/users/views.py: LoginView`) and phone+OTP (`RequestOTPView` → `VerifyOTPView`, backed by `apps/users/models.py: OTPVerifications`, hashed OTP, 5-attempt/5-minute limits). OTP verification auto-creates a user with an unusable password if the phone number is new.
- `SIMPLE_JWT.ROTATE_REFRESH_TOKENS = True` — every refresh issues a new refresh token too; both views must call `set_auth_cookies` with both tokens.

### Role-based permissions (`core/permissions.py`)

- `User.role` (apps/users/models.py) is one of `admin | manager | seller | user`. Signup (`RegisterView`) only allows creating `user`/`seller`; `admin` is createsuperuser-only.
- Generic `HasRole` permission reads `view.allowed_roles` — set that list on the view rather than writing one-off role checks.
- `IsOwerOrAdmin` (note the typo in the class name) is an object-level permission expecting the object to expose a `user` or `owner` attribute.
- Shop/product ownership checks are largely manual in view code (compare `shop.owner_id == request.user.id`) rather than going through DRF object permissions — follow that existing pattern for consistency when adding new views.

### Redis is used for two unrelated things — keep the DBs separate

- Celery broker/result backend → Redis DB 0 (`CELERY_BROKER_URL`/`CELERY_RESULT_BACKEND`).
- Django cache backend → Redis DB 1 (`CACHES["default"]`, see the comment in `config/settings.py`).
- Product detail caching (`apps/products/cache.py`) wraps all cache access in try/except — if Redis is down, it logs and falls back to Mongo rather than failing the request. Follow this fail-open pattern for any new cache usage. Cache invalidation happens explicitly after every product mutation (`invalidate_product(pk)` in `apps/products/views.py`).
- Hit/miss counters are stored as persistent Redis counters (`metrics:product_cache:*`) and exposed via `GET /api/products/cache-stats/` (admin-only).

### Celery

- `config/celery.py` wires up the app; tasks live in `apps/orders/tasks.py` (order confirmation / status-update emails) so checkout/status-update API calls don't block on SMTP.
- Run a worker with `celery -A config worker --loglevel=info` (already the `celery_worker` service command in docker-compose.yml).

### URL layout (`config/urls.py`)

All API routes are mounted under `/api/`: `/api/auth/` (users), `/api/shops/`, `/api/products/`, `/api/cart/`, `/api/orders/`. `allauth` routes live under `/accounts/`. A custom `handler404` always returns JSON (never Django's HTML debug 404 page) — keep this in mind if adding new top-level routes/handlers.

### Media/images

Product and shop images are stored on local disk under `media/` (`MEDIA_ROOT`) and served by Django only in development (`static()` in `config/urls.py`); production is expected to serve `/media/` via nginx/CDN instead. `apps/products/views.py: ProductImageView` validates uploads by actually opening them with Pillow (not trusting `Content-Type`) and only allows JPEG/PNG/WEBP ≤ 2MB.

### Frontend (`frotnend/`)

React 19 + Vite + Tailwind v4, routed with `react-router-dom`, API calls via `axios` (`src/api/*.js`), auth state in `src/context/AuthContext.jsx`. `ProtectedRoute.jsx`/`RoleRoute.jsx` gate pages by login/role, mirroring the backend's role system. Google OAuth uses `@react-oauth/google`. Lint is `oxlint`, not eslint.

## Conventions worth knowing

- Most comments and docstrings throughout the Django backend are written in Hinglish (romanized Hindi mixed with English) explaining the *why* of non-obvious decisions — this is the existing house style for this codebase, not an error.
- `apps/products` has an empty `migrations/` package (just `__init__.py`) by design — it has no Django models, so never try to generate a migration for it.
