# Issiqina Backend

Restoranlar, menyu katalogi, buyurtmalar, demo to'lov va kuryer yetkazib berish tizimi uchun backend API.

## Texnologiyalar

- Python 3.14, Django 6.1, Django REST Framework
- PostgreSQL
- SimpleJWT (refresh rotation va token blacklist)
- Django Modeltranslation (`uz`, `ru`, `en`)
- Django Filter, drf-spectacular (Swagger / Redoc)
- Celery + Redis (email xabarnomalar)
- Django Channels + Daphne (WebSocket)
- Django Jazzmin (admin panel)

## Lokal ishga tushirish

1. Paketlarni o'rnatish:

```bash
uv sync
```

2. `.env.example` dan nusxa olib, o'zgaruvchilarni (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `SECRET_KEY`, `EMAIL_*`) to'ldirish:

```bash
cp .env.example .env
```

3. Migratsiyalar va superuser yaratish:

```bash
uv run python manage.py migrate
uv run python manage.py createsuperuser
```

4. Serverni ishga tushirish:

```bash
uv run daphne -b 0.0.0.0 -p 8000 core.asgi:application
```

Agar `REDIS_URL` ulangan bo'lsa, Celery worker'ni alohida ishga tushiring:

```bash
uv run celery -A core worker -l info
```

## Docker bilan ishga tushirish

```bash
docker compose up --build
```

## Asosiy yo'nalishlar

- Admin panel: `/admin/`
- Swagger UI: `/api/docs/`
- Redoc: `/api/redoc/`
- Healthcheck: `/api/health/`
- Tillar bo'yicha API: `/uz/api/...`, `/ru/api/...`, `/en/api/...`

Modullar:
- `accounts` — email kod orqali ro'yxatdan o'tish, login, JWT tokenlar, parol tiklash, email almashtirish, akkountni o'chirish
- `restaurants` — restoranlar, kategoriyalar, ish vaqti, buyurtmalarni tasdiqlash
- `products` — mahsulotlar, kategoriyalar, qidiruv va narx bo'yicha filtrlash
- `delivery` — bitta restorandan buyurtma yaratish, masofaga qarab yetkazib berish narxi, demo karta to'lovi
- `couriers` — kuryer profili (admin tasdig'i bilan), GPS koordinatalar, eng yaqin kuryerga biriktirish
- WebSocket: `/ws/orders/<id>/?token=<jwt>`, `/ws/restaurants/<id>/orders/?token=<jwt>`

## Testlar

```bash
uv run python manage.py test
```
