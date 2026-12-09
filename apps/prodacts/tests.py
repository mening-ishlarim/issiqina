from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.restaurants.models import Category, Restaurant
from .models import Product, ProductCategory

User = get_user_model()


class ProdactsAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email='owner@example.com',
            first_name='Owner',
            last_name='User',
            password='StrongPassword123!',
            is_restaurant_owner=True,
        )
        self.other_user = User.objects.create_user(
            email='stranger@example.com',
            first_name='Other',
            last_name='User',
            password='StrongPassword123!',
            is_restaurant_owner=True,
        )
        self.rest_category = Category.objects.create(name='Milliy taomlar')
        self.restaurant_1 = Restaurant.objects.create(
            owner=self.user,
            name='Osh Markazi',
            address='Toshkent, Chilonzor',
            phone_number='+998901234567',
            category=self.rest_category,
        )
        self.restaurant_2 = Restaurant.objects.create(
            owner=self.other_user,
            name='Burger House',
            address='Toshkent, Yunusobod',
            phone_number='+998907654321',
            category=self.rest_category,
        )
        self.prod_cat_1 = ProductCategory.objects.create(
            name='Palovlar',
            restaurant=self.restaurant_1,
        )
        self.prod_cat_2 = ProductCategory.objects.create(
            name='Burgerlar',
            restaurant=self.restaurant_2,
        )
        self.product = Product.objects.create(
            name="To'y oshi",
            description='Issiqina palov',
            price=Decimal('45000.00'),
            weight=Decimal('350.00'),
            is_available=True,
            restaurant=self.restaurant_1,
            category=self.prod_cat_1,
        )

        self.category_list_url = reverse('prodacts:product-category-list')
        self.product_list_url = reverse('prodacts:product-list')

    def _auth_as(self, email):
        token_res = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': email, 'password': 'StrongPassword123!'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_res.data['access']}"
        )

    def test_public_read_access_filtering_and_pagination(self):
        res_cats = self.client.get(self.category_list_url)
        self.assertEqual(res_cats.status_code, status.HTTP_200_OK)
        self.assertEqual(res_cats.data['count'], 2)

        res_cats_filtered = self.client.get(
            f"{self.category_list_url}?restaurant={self.restaurant_1.id}"
        )
        self.assertEqual(res_cats_filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_cats_filtered.data['results']), 1)
        self.assertEqual(res_cats_filtered.data['results'][0]['name'], 'Palovlar')

        res_prods = self.client.get(self.product_list_url)
        self.assertEqual(res_prods.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_prods.data['results']), 1)
        self.assertEqual(res_prods.data['results'][0]['restaurant_name'], 'Osh Markazi')
        self.assertEqual(res_prods.data['results'][0]['category_name'], 'Palovlar')

        res_search = self.client.get(f"{self.product_list_url}?search=palov")
        self.assertEqual(len(res_search.data['results']), 1)

        res_unavail = self.client.get(f"{self.product_list_url}?is_available=false")
        self.assertEqual(len(res_unavail.data['results']), 0)

    def test_price_range_and_ordering_filters(self):
        Product.objects.create(
            name='Choy',
            price=Decimal('5000.00'),
            restaurant=self.restaurant_1,
            category=self.prod_cat_1,
        )

        res_range = self.client.get(
            f"{self.product_list_url}?price__gte=10000&price__lte=50000"
        )
        self.assertEqual(res_range.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_range.data['results']), 1)
        self.assertEqual(res_range.data['results'][0]['name'], "To'y oshi")

        res_ordered = self.client.get(f"{self.product_list_url}?ordering=price")
        self.assertEqual(res_ordered.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [item['name'] for item in res_ordered.data['results']],
            ['Choy', "To'y oshi"],
        )

    def test_unauthenticated_write_forbidden(self):
        res = self.client.post(
            self.product_list_url,
            {
                'name': 'Choyxona palov',
                'price': '50000.00',
                'restaurant': self.restaurant_1.id,
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_non_owner_cannot_mutate_other_restaurant_products(self):
        self._auth_as('stranger@example.com')

        create_res = self.client.post(
            self.product_list_url,
            {
                'name': 'Unauthorized item',
                'price': '20000.00',
                'restaurant': self.restaurant_1.id,
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_403_FORBIDDEN)

        detail_url = reverse('prodacts:product-detail', kwargs={'pk': self.product.id})
        patch_res = self.client.patch(detail_url, {'price': '1000.00'}, format='json')
        self.assertEqual(patch_res.status_code, status.HTTP_403_FORBIDDEN)

        # Owner of restaurant_1 cannot move their own product (or with foreign category) into restaurant_2
        uncategorized = Product.objects.create(
            name='Lavash',
            price=Decimal('25000.00'),
            restaurant=self.restaurant_1,
        )
        self._auth_as('owner@example.com')
        move_res = self.client.patch(
            reverse('prodacts:product-detail', kwargs={'pk': uncategorized.id}),
            {'restaurant': self.restaurant_2.id, 'category': self.prod_cat_2.id},
            format='json',
        )
        self.assertEqual(move_res.status_code, status.HTTP_403_FORBIDDEN)
        uncategorized.refresh_from_db()
        self.assertEqual(uncategorized.restaurant_id, self.restaurant_1.id)

        # Owner of restaurant_1 cannot move their ProductCategory into restaurant_2
        cat_move_res = self.client.patch(
            reverse('prodacts:product-category-detail', kwargs={'pk': self.prod_cat_1.id}),
            {'restaurant': self.restaurant_2.id},
            format='json',
        )
        self.assertEqual(cat_move_res.status_code, status.HTTP_403_FORBIDDEN)
        self.prod_cat_1.refresh_from_db()
        self.assertEqual(self.prod_cat_1.restaurant_id, self.restaurant_1.id)

        # PATCH cannot blank out all translations of a required field
        blank_res = self.client.patch(
            detail_url,
            {'name': '', 'name_uz': ''},
            format='json',
        )
        self.assertEqual(blank_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_authenticated_owner_crud_and_category_restaurant_validation(self):
        self._auth_as('owner@example.com')

        bad_res = self.client.post(
            self.product_list_url,
            {
                'name': 'Xato taom',
                'price': '30000.00',
                'restaurant': self.restaurant_1.id,
                'category': self.prod_cat_2.id,
            },
            format='json',
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('category', bad_res.data)

        create_res = self.client.post(
            self.product_list_url,
            {
                'name': 'Somsa',
                'price': '12000.00',
                'restaurant': self.restaurant_1.id,
                'category': self.prod_cat_1.id,
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        new_id = create_res.data['id']

        detail_url = reverse('prodacts:product-detail', kwargs={'pk': new_id})
        patch_res = self.client.patch(
            detail_url,
            {'is_available': False, 'price': '14000.00'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertFalse(patch_res.data['is_available'])

        del_res = self.client.delete(detail_url)
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)

    def test_soft_delete_product_preserves_order_items(self):
        from django.db.models import ProtectedError
        from apps.delivery.models import Order, OrderItem

        customer = User.objects.create_user(
            email='prodorder@example.com',
            first_name='Prod',
            last_name='Order',
            password='StrongPassword123!',
        )
        order = Order.objects.create(
            user=customer,
            restaurant=self.restaurant_1,
            address='Toshkent',
            phone_number='+998901112233',
            status=Order.Status.DELIVERED,
            payment_status=Order.PaymentStatus.PAID,
        )
        item = OrderItem.objects.create(
            order=order,
            product=self.product,
            quantity=2,
            price=Decimal('45000.00'),
        )

        with self.assertRaises(ProtectedError):
            self.product.delete()

        self._auth_as('owner@example.com')
        detail_url = reverse('prodacts:product-detail', kwargs={'pk': self.product.id})
        del_res = self.client.delete(detail_url)
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)

        self.product.refresh_from_db()
        self.assertTrue(self.product.is_deleted)
        self.assertFalse(self.product.is_available)
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(OrderItem.objects.filter(pk=item.pk).exists())

    def test_cannot_create_product_or_category_for_deleted_restaurant(self):
        self._auth_as('owner@example.com')
        self.restaurant_1.is_deleted = True
        self.restaurant_1.save(update_fields=['is_deleted'])

        prod_res = self.client.post(
            self.product_list_url,
            {
                'name': 'New Pizza',
                'price': '30000.00',
                'restaurant': self.restaurant_1.id,
            },
            format='json',
        )
        self.assertEqual(prod_res.status_code, status.HTTP_400_BAD_REQUEST)

        cat_res = self.client.post(
            self.category_list_url,
            {
                'name': 'New Category',
                'restaurant': self.restaurant_1.id,
            },
            format='json',
        )
        self.assertEqual(cat_res.status_code, status.HTTP_400_BAD_REQUEST)
