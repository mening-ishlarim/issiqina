from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APITestCase

from apps.prodacts.models import Product
from apps.restaurants.models import Category, Restaurant

User = get_user_model()


class MultilingualAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email='multi@example.com',
            first_name='Multi',
            last_name='Lang',
            password='StrongPassword123!',
            is_restaurant_owner=True,
        )
        self.category = Category.objects.create(
            name_uz='Milliy taomlar',
            name_ru='Национальная кухня',
            name_en='National cuisine',
        )
        self.restaurant = Restaurant.objects.create(
            owner=self.user,
            name_uz='Osh Markazi',
            name_ru='Центр Плова',
            name_en='Pilaf Center',
            address_uz='Toshkent, Chilonzor',
            address_ru='Ташкент, Чиланзар',
            address_en='Tashkent, Chilanzar',
            phone_number='+998901234567',
            category=self.category,
        )
        self.product = Product.objects.create(
            name_uz="To'y oshi",
            name_ru='Свадебный плов',
            name_en='Wedding pilaf',
            description_uz='Issiq palov',
            description_ru='Горячий плов',
            description_en='Hot pilaf',
            price=Decimal('45000.00'),
            restaurant=self.restaurant,
        )

    def test_languages_health_swagger_and_cors(self):
        res = self.client.get('/api/languages/', HTTP_ORIGIN='http://localhost:3000')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('access-control-allow-origin', {k.lower() for k in res.headers})
        codes = [item['code'] for item in res.data['languages']]
        self.assertEqual(codes, ['uz', 'ru', 'en'])

        health_res = self.client.get('/api/health/')
        self.assertEqual(health_res.status_code, status.HTTP_200_OK)
        self.assertEqual(health_res.data['status'], 'ok')

        schema_res = self.client.get('/api/schema/')
        self.assertEqual(schema_res.status_code, status.HTTP_200_OK)

        docs_res = self.client.get('/api/docs/')
        self.assertEqual(docs_res.status_code, status.HTTP_200_OK)

    def test_dedicated_uz_ru_en_restaurant_and_product_apis(self):
        expected = {
            'uz': ("To'y oshi", 'Osh Markazi', 'Toshkent, Chilonzor'),
            'ru': ('Свадебный плов', 'Центр Плова', 'Ташкент, Чиланзар'),
            'en': ('Wedding pilaf', 'Pilaf Center', 'Tashkent, Chilanzar'),
        }
        for lang, (prod_name, rest_name, rest_addr) in expected.items():
            prod_res = self.client.get(f'/{lang}/api/products/')
            self.assertEqual(prod_res.status_code, status.HTTP_200_OK)
            self.assertEqual(prod_res.data['results'][0]['name'], prod_name)
            self.assertEqual(prod_res.data['results'][0]['restaurant_name'], rest_name)

            rest_res = self.client.get(f'/{lang}/api/restaurants/')
            self.assertEqual(rest_res.status_code, status.HTTP_200_OK)
            self.assertEqual(rest_res.data['results'][0]['name'], rest_name)
            self.assertEqual(rest_res.data['results'][0]['address'], rest_addr)

    def test_create_product_with_all_language_fields_via_jwt(self):
        token_res = self.client.post(
            '/en/api/accounts/token/',
            {'email': 'multi@example.com', 'password': 'StrongPassword123!'},
            format='json',
        )
        self.assertEqual(token_res.status_code, status.HTTP_200_OK)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_res.data['access']}"
        )

        create_res = self.client.post(
            '/uz/api/products/',
            {
                'name_uz': 'Somsa',
                'name_ru': 'Самса',
                'name_en': 'Samosa',
                'price': '12000.00',
                'restaurant': self.restaurant.id,
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)

        en_detail = self.client.get(f"/en/api/products/{create_res.data['id']}/")
        self.assertEqual(en_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(en_detail.data['name'], 'Samosa')

        ru_detail = self.client.get(f"/ru/api/products/{create_res.data['id']}/")
        self.assertEqual(ru_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(ru_detail.data['name'], 'Самса')

    def test_unauthenticated_delivery_redirects_to_localized_register(self):
        res_ru = self.client.get('/ru/api/delivery/orders/')
        self.assertEqual(res_ru.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res_ru.data['register_url'], '/ru/api/accounts/register/')

        res_en = self.client.get('/en/api/delivery/orders/')
        self.assertEqual(res_en.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res_en.data['register_url'], '/en/api/accounts/register/')

    def test_production_static_media_and_test_cache_settings(self):
        from django.conf import settings as django_settings

        self.assertTrue(django_settings.STATIC_URL.startswith('/'))
        self.assertTrue(django_settings.MEDIA_URL.startswith('/'))
        self.assertIn(
            'whitenoise.middleware.WhiteNoiseMiddleware',
            django_settings.MIDDLEWARE,
        )
        self.assertEqual(
            django_settings.CACHES['default']['BACKEND'],
            'django.core.cache.backends.dummy.DummyCache',
        )
