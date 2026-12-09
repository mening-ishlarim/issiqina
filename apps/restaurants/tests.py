from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.prodacts.models import Product
from .models import Category, Restaurant

User = get_user_model()


class RestaurantsAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(
            email='owner@example.com',
            first_name='Owner',
            last_name='User',
            password='StrongPassword123!',
            is_restaurant_owner=True,
        )
        self.regular_user = User.objects.create_user(
            email='customer@example.com',
            first_name='Regular',
            last_name='User',
            password='StrongPassword123!',
        )
        self.staff_user = User.objects.create_user(
            email='admin@example.com',
            first_name='Admin',
            last_name='User',
            password='StrongPassword123!',
            is_staff=True,
        )
        self.cat_1 = Category.objects.create(
            name='Milliy taomlar',
            description="O'zbek milliy taomlari",
        )
        self.cat_2 = Category.objects.create(
            name='Fast Food',
            description='Tez tayyorlanadigan taomlar',
        )
        self.restaurant = Restaurant.objects.create(
            owner=self.owner,
            name='Osh Markazi',
            description='Eng mazali osh',
            address='Toshkent, Chilonzor',
            phone_number='+998901234567',
            category=self.cat_1,
        )
        Product.objects.create(
            name="To'y oshi",
            price=Decimal('45000.00'),
            restaurant=self.restaurant,
        )

        self.category_list_url = reverse('restaurants:category-list')
        self.restaurant_list_url = reverse('restaurants:restaurant-list')

    def _auth_as(self, email):
        token_res = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': email, 'password': 'StrongPassword123!'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_res.data['access']}"
        )

    def test_public_read_filtering_and_products_action(self):
        res_cats = self.client.get(self.category_list_url)
        self.assertEqual(res_cats.status_code, status.HTTP_200_OK)
        self.assertEqual(res_cats.data['count'], 2)

        res_rests = self.client.get(self.restaurant_list_url)
        self.assertEqual(res_rests.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_rests.data['results']), 1)
        self.assertEqual(res_rests.data['results'][0]['category_name'], 'Milliy taomlar')

        res_filtered = self.client.get(
            f"{self.restaurant_list_url}?category={self.cat_2.id}"
        )
        self.assertEqual(len(res_filtered.data['results']), 0)

        res_search = self.client.get(f"{self.restaurant_list_url}?search=Chilonzor")
        self.assertEqual(len(res_search.data['results']), 1)

        products_url = reverse(
            'restaurants:restaurant-products',
            kwargs={'pk': self.restaurant.id},
        )
        res_products = self.client.get(products_url)
        self.assertEqual(res_products.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_products.data['results']), 1)
        self.assertEqual(res_products.data['results'][0]['name'], "To'y oshi")

    def test_category_write_restricted_to_staff_and_restaurant_to_owner(self):
        res = self.client.post(
            self.restaurant_list_url,
            {
                'name': 'Yangi Restoran',
                'address': 'Toshkent',
                'phone_number': '+998909998877',
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        # Regular user cannot create global Category or edit someone else's Restaurant
        self._auth_as('customer@example.com')
        cat_res = self.client.post(
            self.category_list_url,
            {'name': 'Yangi kategoriya'},
            format='json',
        )
        self.assertEqual(cat_res.status_code, status.HTTP_403_FORBIDDEN)

        detail_url = reverse(
            'restaurants:restaurant-detail',
            kwargs={'pk': self.restaurant.id},
        )
        self.assertEqual(
            self.client.patch(detail_url, {'name': 'Hacked'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Staff can create Category
        self._auth_as('admin@example.com')
        staff_cat_res = self.client.post(
            self.category_list_url,
            {'name': 'Desertlar'},
            format='json',
        )
        self.assertEqual(staff_cat_res.status_code, status.HTTP_201_CREATED)

    def test_authenticated_owner_crud(self):
        self._auth_as('owner@example.com')

        create_res = self.client.post(
            self.restaurant_list_url,
            {
                'name': 'Burger House',
                'address': 'Toshkent, Yunusobod',
                'phone_number': '+998907654321',
                'category': self.cat_2.id,
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data['owner'], self.owner.id)
        new_id = create_res.data['id']

        detail_url = reverse('restaurants:restaurant-detail', kwargs={'pk': new_id})
        patch_res = self.client.patch(
            detail_url,
            {'address': 'Toshkent, Mirzo Ulugbek'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['address'], 'Toshkent, Mirzo Ulugbek')

        del_res = self.client.delete(detail_url)
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)

        bad_hours = self.client.post(
            self.restaurant_list_url,
            {
                'name': 'Half Hours',
                'address': 'Toshkent',
                'phone_number': '+998901234567',
                'open_time': '09:00:00',
            },
            format='json',
        )
        self.assertEqual(bad_hours.status_code, status.HTTP_400_BAD_REQUEST)

    def test_soft_delete_restaurant_preserves_order_and_payment_history(self):
        from django.db.models import ProtectedError
        from apps.delivery.models import Order, OrderItem, Payment

        product = Product.objects.get(restaurant=self.restaurant)
        order = Order.objects.create(
            user=self.regular_user,
            restaurant=self.restaurant,
            address='Toshkent',
            phone_number='+998901112233',
            status=Order.Status.DELIVERED,
            payment_status=Order.PaymentStatus.PAID,
            total_price=Decimal('50000.00'),
        )
        item = OrderItem.objects.create(
            order=order,
            product=product,
            quantity=1,
            price=Decimal('45000.00'),
        )
        payment = Payment.objects.create(
            order=order,
            amount=Decimal('50000.00'),
            status=Payment.Status.PAID,
        )

        # Direct ORM hard delete is blocked by PROTECT
        with self.assertRaises(ProtectedError):
            self.restaurant.delete()

        self._auth_as('owner@example.com')
        detail_url = reverse(
            'restaurants:restaurant-detail', kwargs={'pk': self.restaurant.id}
        )
        del_res = self.client.delete(detail_url)
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)

        self.restaurant.refresh_from_db()
        product.refresh_from_db()
        self.assertTrue(self.restaurant.is_deleted)
        self.assertTrue(product.is_deleted)
        self.assertEqual(self.client.get(detail_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        self.assertTrue(OrderItem.objects.filter(pk=item.pk).exists())
        self.assertTrue(Payment.objects.filter(pk=payment.pk).exists())

    def test_owner_email_hidden_from_public_api(self):
        list_res = self.client.get(self.restaurant_list_url)
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertNotIn('owner_email', list_res.data['results'][0])

        detail_res = self.client.get(
            reverse('restaurants:restaurant-detail', kwargs={'pk': self.restaurant.id})
        )
        self.assertEqual(detail_res.status_code, status.HTTP_200_OK)
        self.assertNotIn('owner_email', detail_res.data)

    def test_restaurant_products_and_orders_pagination_and_no_n_plus_one(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from apps.couriers.models import Courier, DeliveryAssignment
        from apps.delivery.models import Order, OrderItem, Payment

        for i in range(4):
            Product.objects.create(
                name=f'Taom {i}',
                price=Decimal('20000.00'),
                restaurant=self.restaurant,
            )

        products_url = reverse(
            'restaurants:restaurant-products', kwargs={'pk': self.restaurant.id}
        )
        page2_res = self.client.get(f'{products_url}?page_size=2&page=2')
        self.assertEqual(page2_res.status_code, status.HTTP_200_OK)
        self.assertEqual(page2_res.data['count'], 5)
        self.assertEqual(len(page2_res.data['results']), 2)
        self.assertIsNotNone(page2_res.data['previous'])

        courier_user = User.objects.create_user(
            email='restn1courier@example.com',
            first_name='Courier',
            last_name='One',
            password='StrongPassword123!',
        )
        courier = Courier.objects.create(
            user=courier_user,
            phone_number='+998901001122',
            is_approved=True,
        )
        product = Product.objects.filter(restaurant=self.restaurant).first()

        def _create_paid_order(idx):
            o = Order.objects.create(
                user=self.regular_user,
                restaurant=self.restaurant,
                address=f'Manzil {idx}',
                phone_number='+998901112233',
                status=Order.Status.PENDING,
                payment_status=Order.PaymentStatus.PAID,
                total_price=Decimal('45000.00'),
            )
            OrderItem.objects.create(
                order=o,
                product=product,
                quantity=1,
                price=Decimal('45000.00'),
            )
            Payment.objects.create(
                order=o,
                amount=Decimal('45000.00'),
                status=Payment.Status.PAID,
            )
            return o

        first_order = _create_paid_order(1)
        DeliveryAssignment.objects.create(
            order=first_order,
            courier=courier,
            stage=DeliveryAssignment.Stage.RESERVED,
        )

        self._auth_as('owner@example.com')
        orders_url = reverse(
            'restaurants:restaurant-orders', kwargs={'pk': self.restaurant.id}
        )
        with CaptureQueriesContext(connection) as ctx_one:
            res_one = self.client.get(orders_url)
        self.assertEqual(res_one.status_code, status.HTTP_200_OK)

        for idx in range(2, 6):
            _create_paid_order(idx)

        with CaptureQueriesContext(connection) as ctx_many:
            res_many = self.client.get(orders_url)
        self.assertEqual(res_many.status_code, status.HTTP_200_OK)
        self.assertEqual(res_many.data['count'], 5)
        self.assertEqual(len(ctx_many.captured_queries), len(ctx_one.captured_queries))

        paged_orders = self.client.get(f'{orders_url}?page_size=2&page=2')
        self.assertEqual(paged_orders.status_code, status.HTTP_200_OK)
        self.assertEqual(len(paged_orders.data['results']), 2)

    def test_cannot_delete_restaurant_with_active_orders_via_api_and_admin(self):
        from django.contrib.admin.sites import AdminSite
        from django.core.exceptions import PermissionDenied
        from django.test import RequestFactory
        from apps.delivery.models import Order
        from .admin import RestaurantAdmin

        active_order = Order.objects.create(
            user=self.regular_user,
            restaurant=self.restaurant,
            address='Toshkent',
            phone_number='+998901112233',
            status=Order.Status.PENDING,
            payment_status=Order.PaymentStatus.PAID,
        )

        # API delete blocked while active order exists
        self._auth_as('owner@example.com')
        detail_url = reverse(
            'restaurants:restaurant-detail', kwargs={'pk': self.restaurant.id}
        )
        del_res = self.client.delete(detail_url)
        self.assertEqual(del_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.restaurant.refresh_from_db()
        self.assertFalse(self.restaurant.is_deleted)

        # Admin delete blocked while active order exists
        superuser = User.objects.create_superuser(
            email='superadmin@example.com',
            first_name='Super',
            last_name='Admin',
            password='StrongPassword123!',
        )
        rf = RequestFactory()
        admin_req = rf.post('/admin/restaurants/restaurant/')
        admin_req.user = superuser
        rest_admin = RestaurantAdmin(Restaurant, AdminSite())
        self.assertFalse(rest_admin.has_delete_permission(admin_req, self.restaurant))
        with self.assertRaises(PermissionDenied):
            rest_admin.delete_model(admin_req, self.restaurant)
        with self.assertRaises(PermissionDenied):
            rest_admin.delete_queryset(
                admin_req, Restaurant.objects.filter(pk=self.restaurant.pk)
            )
        self.restaurant.refresh_from_db()
        self.assertFalse(self.restaurant.is_deleted)

        # Once order is delivered, restaurant can be soft-deleted
        active_order.status = Order.Status.DELIVERED
        active_order.save(update_fields=['status'])
        self.assertTrue(rest_admin.has_delete_permission(admin_req, self.restaurant))
        rest_admin.delete_model(admin_req, self.restaurant)
        self.restaurant.refresh_from_db()
        self.assertTrue(self.restaurant.is_deleted)

    def test_mine_action_returns_only_authenticated_owners_restaurants(self):
        mine_url = reverse('restaurants:restaurant-mine')
        self.assertEqual(self.client.get(mine_url).status_code, status.HTTP_401_UNAUTHORIZED)

        Restaurant.objects.create(
            owner=self.regular_user,
            name='Other Owner Cafe',
            address='Toshkent, Yunusobod',
            phone_number='+998905554433',
        )
        deleted_own = Restaurant.objects.create(
            owner=self.owner,
            name='Deleted Own Cafe',
            address='Toshkent, Olmazor',
            phone_number='+998905554422',
            is_deleted=True,
        )

        self._auth_as('owner@example.com')
        res = self.client.get(mine_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in res.data['results']]
        self.assertEqual(ids, [self.restaurant.id])
        self.assertNotIn(deleted_own.id, ids)

    def test_regular_user_cannot_create_or_manage_restaurants_until_admin_grants_permission(self):
        mine_url = reverse('restaurants:restaurant-mine')
        me_url = reverse('accunts:profile')

        # Regular registered user cannot self-grant is_restaurant_owner via profile update
        self._auth_as('customer@example.com')
        me_patch = self.client.patch(
            me_url,
            {'first_name': 'Updated', 'is_restaurant_owner': True},
            format='json',
        )
        self.assertEqual(me_patch.status_code, status.HTTP_200_OK)
        self.assertFalse(me_patch.data['is_restaurant_owner'])
        self.regular_user.refresh_from_db()
        self.assertFalse(self.regular_user.is_restaurant_owner)

        # Blocked from /mine/ and creating/managing restaurants
        self.assertEqual(self.client.get(mine_url).status_code, status.HTTP_403_FORBIDDEN)
        create_forbidden = self.client.post(
            self.restaurant_list_url,
            {
                'name': 'Ruxsatsiz Kafe',
                'address': 'Toshkent',
                'phone_number': '+998901234500',
            },
            format='json',
        )
        self.assertEqual(create_forbidden.status_code, status.HTTP_403_FORBIDDEN)

        # Admin grants permission via DB/Admin panel
        self.regular_user.is_restaurant_owner = True
        self.regular_user.save(update_fields=['is_restaurant_owner'])

        me_after = self.client.get(me_url)
        self.assertTrue(me_after.data['is_restaurant_owner'])
        self.assertEqual(self.client.get(mine_url).status_code, status.HTTP_200_OK)

        create_ok = self.client.post(
            self.restaurant_list_url,
            {
                'name': 'Ruxsatli Kafe',
                'address': 'Toshkent',
                'phone_number': '+998901234500',
            },
            format='json',
        )
        self.assertEqual(create_ok.status_code, status.HTTP_201_CREATED)

        # Admin revoking permission immediately blocks mutations and /mine/ again
        self.regular_user.is_restaurant_owner = False
        self.regular_user.save(update_fields=['is_restaurant_owner'])
        self.assertEqual(self.client.get(mine_url).status_code, status.HTTP_403_FORBIDDEN)
        detail_url = reverse(
            'restaurants:restaurant-detail',
            kwargs={'pk': create_ok.data['id']},
        )
        self.assertEqual(
            self.client.patch(detail_url, {'name': 'Blocked'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )
