# Issiqina Backend

Restoranlar, menyu katalogi, buyurtmalar, demo karta to'lovi va kuryer yetkazib berish tizimi uchun backend API.

## Texnologiyalar

- Python 3.14, Django 6.1, Django REST Framework
- PostgreSQL
- SimpleJWT (refresh token rotation va blacklist)
- Django Modeltranslation (`uz`, `ru`, `en`)
- Django Filter, drf-spectacular (Swagger / Redoc)
- Celery + Redis (email xabarnomalar va cache)
- Django Channels + Daphne (WebSocket)
- WhiteNoise (production static files) + Jazzmin (admin panel)

## Lokal ishga tushirish

1. Paketlarni o'rnatish:

```bash
uv sync
```

2. `.env.example` dan nusxa olib, o'zgaruvchilarni to'ldirish (`SECRET_KEY` kamida 50 belgili tasodifiy kalit bo'lishi kerak):

```bash
cp .env.example .env
```

3. Migratsiyalar, static fayllar va superuser yaratish:

```bash
uv run python manage.py migrate
uv run python manage.py collectstatic --noinput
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

## Muhim sozlamalar (`.env`)

- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` — PostgreSQL ulanishi
- `REDIS_URL` — Redis (Celery, Channels va Cache uchun; bo'sh bo'lsa in-memory fallback ishlaydi)
- `MAX_DELIVERY_DISTANCE_KM` — restoran va mijoz orasidagi maksimal yetkazib berish masofasi (standart: `25`)
- `DRF_NUM_PROXIES` — reverse proxy soni (`NUM_PROXIES`, standart: `0` — bevosita `REMOTE_ADDR` ishlatiladi; faqat ishonchli reverse proxy (Nginx/ALB) ortida bo'lsa `1` qilib sozlang)
- `SERVE_MEDIA` — Nginx/S3 ishlatilmaydigan muhitda `/media/` ni ilova orqali uzatish (`True`/`False`)
- `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` — SMTP email sozlamalari

## Docker bilan ishga tushirish

```bash
docker compose up --build
```

Docker Compose ishga tushirilgach, frontend `http://localhost:5173`, backend API va admin panel esa `http://localhost:8000` (hamda frontend Nginx proxy orqali `/api/`, `/uz/api/`, `/ws/`, `/media/` yo'nalishlarida) ishlaydi.

## Frontend (`frontend/`)

React + TypeScript + Vite web ilovasi `frontend/` papkasida joylashgan:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Development rejimida `vite.config.ts` `/api`, `/uz/api`, `/ru/api`, `/en/api`, `/media` va `/ws` so'rovlarini ham `http://127.0.0.1:8000` ga proxy qiladi. Frontend tekshiruvlari:

```bash
npm run typecheck
npm run lint
npm run test
npm run build
```

Production muhitda static fayllar WhiteNoise (`STATIC_URL=/static/`, `STATIC_ROOT=staticfiles/`) orqali uzatiladi, media fayllar esa `MEDIA_ROOT` (`/app/media`) volume'da saqlanadi (kengaytirilgan tizimlarda Nginx yoki S3 orqali uzatish tavsiya etiladi).

## Asosiy yo'nalishlar

- Admin panel: `/admin/`
- Swagger UI: `/api/docs/`
- Redoc: `/api/redoc/`
- Healthcheck: `/api/health/`
- Tillar bo'yicha API: `/uz/api/...`, `/ru/api/...`, `/en/api/...`

Modullar:
- `accounts` — email kod orqali ro'yxatdan o'tish (5 urinish cheklovi), login, JWT tokenlar, parol o'zgartirish/tiklashda refresh tokenlarni blacklist qilish, email almashtirish, akkountni o'chirish/anonymize, rate limiting
- `restaurants` — restoranlar (soft-delete, `owner_email` ochiq API da yashirilgan), kategoriyalar, ish vaqti, buyurtmalarni tasdiqlash/tayyorlash, paginatsiyalangan `products` va `orders`
- `products` — mahsulotlar (soft-delete), kategoriyalar, qidiruv va narx bo'yicha filtrlash
- `delivery` — bitta restorandan majburiy koordinatali buyurtma yaratish, masofaga qarab yetkazib berish narxi, demo karta to'lovi, bekor qilinganda `refunded` holati va restoranga xabar berish
- `couriers` — kuryer profili (admin tasdig'i bilan), GPS koordinatalar, restoranga eng yaqin kuryerga atomik biriktirish, faqat `preparing` holatidan keyin `picked-up`
- WebSocket: `/ws/orders/<id>/?token=<jwt>`, `/ws/restaurants/<id>/orders/?token=<jwt>` (rad etilgan/bekor qilingan/tasdiqi olingan kuryerlar ulanishi darhol uziladi)

## Tekshiruvlar va Testlar

```bash
uv run ruff check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py test --verbosity=2
```

GitHub Actions CI (`.github/workflows/ci.yml`) har bir push va PR da `ruff`, `check`, `check --deploy`, `makemigrations --check`, PostgreSQL testlari va Docker build'ni tekshiradi.
