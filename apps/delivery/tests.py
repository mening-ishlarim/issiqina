from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import threading
from asgiref.sync import async_to_sync, sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connections
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from apps.couriers.models import Courier, DeliveryAssignment
from apps.prodacts.models import Product
from apps.restaurants.models import Restaurant
from core.asgi import application
from .models import Order, Payment

User = get_user_model()


class DeliveryAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(
            email='restowner@example.com',
            first_name='Rest',
            last_name='Owner',
            password='StrongPassword123!',
            is_restaurant_owner=True,
        )
        self.user = User.objects.create_user(
            email='customer@example.com',
            first_name='Sardor',
            last_name='Karimov',
            password='StrongPassword123!',
        )
        self.other_user = User.objects.create_user(
            email='other@example.com',
            first_name='Jasur',
            last_name='Aliyev',
            password='StrongPassword123!',
        )
        self.restaurant = Restaurant.objects.create(
            owner=self.owner,
            name='Osh Markazi',
            address='Toshkent, Chilonzor',
            latitude=Decimal('41.285800'),
            longitude=Decimal('69.203600'),
            phone_number='+998901234567',
        )
        self.other_restaurant = Restaurant.objects.create(
            owner=self.owner,
            name='Burger House',
            address='Toshkent, Yunusobod',
            latitude=Decimal('41.360000'),
            longitude=Decimal('69.290000'),
            phone_number='+998907654321',
        )
        self.product_1 = Product.objects.create(
            name="To'y oshi",
            price=Decimal('45000.00'),
            is_available=True,
            restaurant=self.restaurant,
        )
        self.product_2 = Product.objects.create(
            name='Choy',
            price=Decimal('5000.00'),
            is_available=True,
            restaurant=self.restaurant,
        )
        self.unavailable_product = Product.objects.create(
            name='Tugagan taom',
            price=Decimal('30000.00'),
            is_available=False,
            restaurant=self.restaurant,
        )
        self.foreign_product = Product.objects.create(
            name='Cheeseburger',
            price=Decimal('35000.00'),
            is_available=True,
            restaurant=self.other_restaurant,
        )

        self.orders_url = reverse('delivery:order-list')
        self.register_url = reverse('accunts:register')

    def _auth_as(self, email, password='StrongPassword123!'):
        token_res = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': email, 'password': password},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {token_res.data['access']}"
        )

    def test_unauthenticated_json_returns_401_with_register_url(self):
        res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent, Sergeli',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product_1.id, 'quantity': 1}],
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(res.data['register_url'], self.register_url)
        self.assertEqual(res['Location'], self.register_url)

    def test_unauthenticated_html_redirects_to_register(self):
        res = self.client.get(
            self.orders_url,
            HTTP_ACCEPT='text/html',
            follow=True,
        )
        self.assertRedirects(res, self.register_url, status_code=302, target_status_code=200)

    def test_closed_restaurant_and_single_restaurant_restriction(self):
        self._auth_as('customer@example.com')

        mixed_res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [
                    {'product': self.product_1.id, 'quantity': 1},
                    {'product': self.foreign_product.id, 'quantity': 1},
                ],
            },
            format='json',
        )
        self.assertEqual(mixed_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('items', mixed_res.data)

        self.restaurant.is_open = False
        self.restaurant.save(update_fields=['is_open'])
        closed_res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product_1.id, 'quantity': 1}],
            },
            format='json',
        )
        self.assertEqual(closed_res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('restaurant', closed_res.data)

    def test_demo_payment_visa_requires_cvv_and_owner_manages_paid_orders(self):
        self._auth_as('customer@example.com')

        create_res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent, Mirzo Ulugbek',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'note': 'Tezroq olib keling',
                'items': [
                    {'product': self.product_1.id, 'quantity': 2},
                    {'product': self.product_2.id, 'quantity': 1},
                ],
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Decimal(create_res.data['subtotal_price']), Decimal('95000.00'))
        self.assertEqual(Decimal(create_res.data['delivery_fee']), Decimal('18900.00'))
        self.assertEqual(Decimal(create_res.data['total_price']), Decimal('113900.00'))
        self.assertEqual(create_res.data['status'], Order.Status.AWAITING_PAYMENT)
        self.assertEqual(create_res.data['payment_status'], Order.PaymentStatus.UNPAID)
        order_id = create_res.data['id']
        pay_url = create_res.data['payment_url']

        # Customer cannot access restaurant's incoming orders endpoint
        rest_orders_url = reverse(
            'restaurants:restaurant-orders',
            kwargs={'pk': self.restaurant.id},
        )
        self.assertEqual(
            self.client.get(rest_orders_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Restaurant owner sees 0 orders before payment
        self._auth_as('restowner@example.com')
        self.assertEqual(len(self.client.get(rest_orders_url).data['results']), 0)

        # Customer pays with Visa (without CVV -> 400, with CVV -> 200)
        self._auth_as('customer@example.com')
        visa_no_cvv = self.client.post(
            pay_url,
            {'card_number': '4111 1111 1111 1111'},
            format='json',
        )
        self.assertEqual(visa_no_cvv.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('cvv', visa_no_cvv.data)

        visa_ok = self.client.post(
            pay_url,
            {'card_number': '4111 1111 1111 1111', 'cvv': '123'},
            format='json',
        )
        self.assertEqual(visa_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(visa_ok.data['payment']['status'], Payment.Status.PAID)
        self.assertEqual(visa_ok.data['payment']['card_brand'], Payment.CardBrand.VISA)
        self.assertEqual(visa_ok.data['order']['status'], Order.Status.PENDING)

        # Restaurant owner sees paid order and confirms -> preparing
        self._auth_as('restowner@example.com')
        rest_orders = self.client.get(rest_orders_url)
        self.assertEqual(len(rest_orders.data['results']), 1)
        self.assertEqual(rest_orders.data['results'][0]['id'], order_id)
        self.assertNotIn('token', rest_orders.data['results'][0]['payment'])

        confirm_res = self.client.post(
            reverse(
                'restaurants:restaurant-confirm-order',
                kwargs={'pk': self.restaurant.id, 'order_id': order_id},
            )
        )
        self.assertEqual(confirm_res.status_code, status.HTTP_200_OK)
        self.assertEqual(confirm_res.data['status'], Order.Status.CONFIRMED)

        prep_res = self.client.post(
            reverse(
                'restaurants:restaurant-preparing-order',
                kwargs={'pk': self.restaurant.id, 'order_id': order_id},
            )
        )
        self.assertEqual(prep_res.status_code, status.HTTP_200_OK)
        self.assertEqual(prep_res.data['status'], Order.Status.PREPARING)

        # Other user cannot view this order
        self._auth_as('other@example.com')
        self.assertEqual(len(self.client.get(self.orders_url).data['results']), 0)
        detail_url = reverse('delivery:order-detail', kwargs={'pk': order_id})
        self.assertEqual(
            self.client.get(detail_url).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_non_visa_uzcard_needs_no_cvv_and_pay_info_api_works(self):
        self._auth_as('customer@example.com')

        create_res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product_1.id, 'quantity': 1}],
            },
            format='json',
        )
        pay_url = create_res.data['payment_url']
        self.assertNotIn('payment_page_url', create_res.data)

        info_res = self.client.get(pay_url)
        self.assertEqual(info_res.status_code, status.HTTP_200_OK)
        self.assertTrue(info_res.data['rules']['visa_requires_cvv'])
        self.assertFalse(info_res.data['rules']['other_requires_cvv'])

        pay_res = self.client.post(
            pay_url,
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        self.assertEqual(pay_res.status_code, status.HTTP_200_OK)

        order = Order.objects.get(pk=create_res.data['id'])
        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.payment.card_brand, Payment.CardBrand.UZCARD)
        self.assertEqual(order.payment.card_last4, '9012')

    def test_order_validation_rejects_unavailable_or_foreign_product(self):
        self._auth_as('customer@example.com')

        res_unavail = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.unavailable_product.id, 'quantity': 1}],
            },
            format='json',
        )
        self.assertEqual(res_unavail.status_code, status.HTTP_400_BAD_REQUEST)

        res_foreign = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.foreign_product.id, 'quantity': 1}],
            },
            format='json',
        )
        self.assertEqual(res_foreign.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_jwt_returns_401_without_register_redirect_and_staff_cannot_pay_other_order(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer invalid.jwt.token')
        bad_token_res = self.client.get(self.orders_url)
        self.assertEqual(bad_token_res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn('register_url', bad_token_res.data)

        # Customer creates order, staff user tries to pay for it -> 403 Forbidden
        self._auth_as('customer@example.com')
        create_res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product_1.id, 'quantity': 1}],
            },
            format='json',
        )
        pay_url = create_res.data['payment_url']

        User.objects.create_user(
            email='staff@example.com',
            first_name='Staff',
            last_name='User',
            password='StrongPassword123!',
            is_staff=True,
        )
        self._auth_as('staff@example.com')
        staff_pay_res = self.client.post(
            pay_url,
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        self.assertEqual(staff_pay_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_order_requires_coordinates_and_enforces_max_distance(self):
        self._auth_as('customer@example.com')

        missing_coords = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'phone_number': '+998901112233',
                'items': [{'product': self.product_1.id, 'quantity': 1}],
            },
            format='json',
        )
        self.assertEqual(missing_coords.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('latitude', missing_coords.data)
        self.assertIn('longitude', missing_coords.data)

        with override_settings(MAX_DELIVERY_DISTANCE_KM=10.0):
            too_far = self.client.post(
                self.orders_url,
                {
                    'restaurant': self.restaurant.id,
                    'address': 'Samarqand',
                    'latitude': '39.654200',
                    'longitude': '66.959700',
                    'phone_number': '+998901112233',
                    'items': [{'product': self.product_1.id, 'quantity': 1}],
                },
                format='json',
            )
            self.assertEqual(too_far.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('address', too_far.data)

    def test_cannot_pay_unpaid_order_for_deleted_restaurant(self):
        self._auth_as('customer@example.com')
        create_res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product_1.id, 'quantity': 1}],
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        pay_url = create_res.data['payment_url']
        order_id = create_res.data['id']

        self.restaurant.is_deleted = True
        self.restaurant.save(update_fields=['is_deleted'])

        pay_res = self.client.post(
            pay_url,
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        self.assertEqual(pay_res.status_code, status.HTTP_400_BAD_REQUEST)
        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.payment_status, Order.PaymentStatus.UNPAID)

    def test_customer_cannot_cancel_confirmed_or_preparing_order(self):
        self._auth_as('customer@example.com')
        create_res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product_1.id, 'quantity': 1}],
            },
            format='json',
        )
        order_id = create_res.data['id']
        self.assertEqual(
            self.client.post(
                create_res.data['payment_url'],
                {'card_number': '8600 1234 5678 9012'},
                format='json',
            ).status_code,
            status.HTTP_200_OK,
        )

        # Restaurant confirms -> customer can no longer cancel
        self._auth_as('restowner@example.com')
        self.assertEqual(
            self.client.post(
                reverse(
                    'restaurants:restaurant-confirm-order',
                    kwargs={'pk': self.restaurant.id, 'order_id': order_id},
                )
            ).status_code,
            status.HTTP_200_OK,
        )
        self._auth_as('customer@example.com')
        cancel_url = reverse('delivery:order-cancel', kwargs={'pk': order_id})
        self.assertEqual(self.client.post(cancel_url).status_code, status.HTTP_400_BAD_REQUEST)

        # Restaurant starts preparing -> customer still cannot cancel
        self._auth_as('restowner@example.com')
        self.assertEqual(
            self.client.post(
                reverse(
                    'restaurants:restaurant-preparing-order',
                    kwargs={'pk': self.restaurant.id, 'order_id': order_id},
                )
            ).status_code,
            status.HTTP_200_OK,
        )
        self._auth_as('customer@example.com')
        self.assertEqual(self.client.post(cancel_url).status_code, status.HTTP_400_BAD_REQUEST)


class DeliveryWebSocketTestCase(APITransactionTestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(
            email='wsowner@example.com',
            first_name='WS',
            last_name='Owner',
            password='StrongPassword123!',
            is_restaurant_owner=True,
        )
        self.customer = User.objects.create_user(
            email='wscustomer@example.com',
            first_name='WS',
            last_name='Customer',
            password='StrongPassword123!',
        )
        self.restaurant = Restaurant.objects.create(
            owner=self.owner,
            name='WS Cafe',
            address='Toshkent',
            phone_number='+998901234567',
        )
        self.product = Product.objects.create(
            name='Lagman',
            price=Decimal('30000.00'),
            restaurant=self.restaurant,
        )

    def test_order_and_restaurant_websocket_notifications(self):
        cust_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'wscustomer@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']
        owner_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'wsowner@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
        order_res = self.client.post(
            reverse('delivery:order-list'),
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        order_id = order_res.data['id']
        pay_url = order_res.data['payment_url']

        async def _run_ws():
            order_ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order_id}/?token={cust_token}',
            )
            rest_ws = WebsocketCommunicator(
                application,
                f'/ws/restaurants/{self.restaurant.id}/orders/?token={owner_token}',
            )
            connected_order, _ = await order_ws.connect()
            connected_rest, _ = await rest_ws.connect()
            self.assertTrue(connected_order)
            self.assertTrue(connected_rest)

            pay_res = await sync_to_async(self.client.post)(
                pay_url,
                {'card_number': '8600 1234 5678 9012'},
                format='json',
            )
            self.assertEqual(pay_res.status_code, status.HTTP_200_OK)

            order_msg = await order_ws.receive_json_from()
            rest_msg = await rest_ws.receive_json_from()
            await order_ws.disconnect()
            await rest_ws.disconnect()
            return order_msg, rest_msg

        order_msg, rest_msg = async_to_sync(_run_ws)()
        self.assertEqual(order_msg['event'], 'order_status_updated')
        self.assertEqual(order_msg['data']['payment_status'], 'paid')
        self.assertEqual(rest_msg['event'], 'order_paid')
        self.assertEqual(rest_msg['data']['order_id'], order_id)

    def test_cancel_paid_order_sets_refunded_frees_courier_and_notifies_restaurant(self):
        courier_user = User.objects.create_user(
            email='wscourier@example.com',
            first_name='WS',
            last_name='Courier',
            password='StrongPassword123!',
        )
        courier = Courier.objects.create(
            user=courier_user,
            phone_number='+998905556677',
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.286000'),
            longitude=Decimal('69.204000'),
        )
        cust_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'wscustomer@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']
        owner_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'wsowner@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
        order_res = self.client.post(
            reverse('delivery:order-list'),
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        order_id = order_res.data['id']
        pay_res = self.client.post(
            order_res.data['payment_url'],
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        self.assertEqual(pay_res.status_code, status.HTTP_200_OK)

        cancel_url = reverse('delivery:order-cancel', kwargs={'pk': order_id})

        async def _run_cancel_ws():
            rest_ws = WebsocketCommunicator(
                application,
                f'/ws/restaurants/{self.restaurant.id}/orders/?token={owner_token}',
            )
            order_ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order_id}/?token={cust_token}',
            )
            self.assertTrue((await rest_ws.connect())[0])
            self.assertTrue((await order_ws.connect())[0])

            cancel_res = await sync_to_async(self.client.post)(cancel_url)
            rest_msg = await rest_ws.receive_json_from()
            order_msg = await order_ws.receive_json_from()
            await rest_ws.disconnect()
            await order_ws.disconnect()
            return cancel_res, rest_msg, order_msg

        cancel_res, rest_msg, order_msg = async_to_sync(_run_cancel_ws)()
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel_res.data['status'], Order.Status.CANCELLED)
        self.assertEqual(cancel_res.data['payment_status'], Order.PaymentStatus.REFUNDED)

        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.payment_status, Order.PaymentStatus.REFUNDED)
        self.assertEqual(order.payment.status, Payment.Status.REFUNDED)

        courier.refresh_from_db()
        self.assertFalse(courier.is_busy)
        self.assertEqual(
            DeliveryAssignment.objects.get(order=order, courier=courier).stage,
            DeliveryAssignment.Stage.CANCELLED,
        )

        self.assertEqual(rest_msg['event'], 'order_cancelled')
        self.assertEqual(rest_msg['data']['payment_status'], Order.PaymentStatus.REFUNDED)
        self.assertEqual(order_msg['event'], 'order_status_updated')
        self.assertEqual(order_msg['data']['status'], Order.Status.CANCELLED)
        self.assertEqual(order_msg['data']['payment_status'], Order.PaymentStatus.REFUNDED)

    def test_rejected_and_cancelled_couriers_lose_open_and_reconnect_websocket(self):
        courier_user = User.objects.create_user(
            email='rejws@example.com',
            first_name='Rej',
            last_name='Courier',
            password='StrongPassword123!',
        )
        Courier.objects.create(
            user=courier_user,
            phone_number='+998906667788',
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.286000'),
            longitude=Decimal('69.204000'),
        )
        cust_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'wscustomer@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']
        courier_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'rejws@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
        order_res = self.client.post(
            reverse('delivery:order-list'),
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        pay_res = self.client.post(
            order_res.data['payment_url'],
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        order_id = pay_res.data['order']['id']
        assignment_id = pay_res.data['order']['assigned_courier']['assignment_id']

        reject_url = reverse('couriers:delivery-reject', kwargs={'pk': assignment_id})
        courier_client = APIClient()
        courier_client.credentials(HTTP_AUTHORIZATION=f'Bearer {courier_token}')

        async def _run_reject_ws():
            courier_ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order_id}/?token={courier_token}',
            )
            connected, _ = await courier_ws.connect()
            self.assertTrue(connected)

            rej_res = await sync_to_async(courier_client.post)(reject_url)
            self.assertEqual(rej_res.status_code, status.HTTP_200_OK)

            close_frame = await courier_ws.receive_output(timeout=2)
            self.assertEqual(close_frame['type'], 'websocket.close')
            self.assertEqual(close_frame['code'], 4003)

            reconnect_ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order_id}/?token={courier_token}',
            )
            reconnected, close_code = await reconnect_ws.connect()
            self.assertFalse(reconnected)
            self.assertEqual(close_code, 4003)

        async_to_sync(_run_reject_ws)()

        # Now place a second order, test cancel revoking open courier WS
        order2_res = self.client.post(
            reverse('delivery:order-list'),
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent 2',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        pay2_res = self.client.post(
            order2_res.data['payment_url'],
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        order2_id = pay2_res.data['order']['id']
        cancel2_url = reverse('delivery:order-cancel', kwargs={'pk': order2_id})

        async def _run_cancel_courier_ws():
            courier_ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order2_id}/?token={courier_token}',
            )
            connected, _ = await courier_ws.connect()
            self.assertTrue(connected)

            cancel_res = await sync_to_async(self.client.post)(cancel2_url)
            self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)

            close_frame = await courier_ws.receive_output(timeout=2)
            self.assertEqual(close_frame['type'], 'websocket.close')
            self.assertEqual(close_frame['code'], 4003)

            reconnect_ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order2_id}/?token={courier_token}',
            )
            reconnected, close_code = await reconnect_ws.connect()
            self.assertFalse(reconnected)
            self.assertEqual(close_code, 4003)

        async_to_sync(_run_cancel_courier_ws)()

    def test_disapproved_courier_loses_open_websocket(self):
        from django.contrib.admin.sites import AdminSite
        from apps.couriers.admin import CourierAdmin, disapprove_couriers

        courier_user = User.objects.create_user(
            email='disappws@example.com',
            first_name='Disapp',
            last_name='Courier',
            password='StrongPassword123!',
        )
        courier = Courier.objects.create(
            user=courier_user,
            phone_number='+998903334455',
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.286000'),
            longitude=Decimal('69.204000'),
        )
        cust_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'wscustomer@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']
        courier_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'disappws@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
        order_res = self.client.post(
            reverse('delivery:order-list'),
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        pay_res = self.client.post(
            order_res.data['payment_url'],
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        order_id = pay_res.data['order']['id']

        model_admin = CourierAdmin(Courier, AdminSite())

        async def _run_disapprove_ws():
            courier_ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order_id}/?token={courier_token}',
            )
            connected, _ = await courier_ws.connect()
            self.assertTrue(connected)

            await sync_to_async(disapprove_couriers)(
                model_admin,
                None,
                Courier.objects.filter(pk=courier.pk),
            )
            close_frame = await courier_ws.receive_output(timeout=2)
            self.assertEqual(close_frame['type'], 'websocket.close')
            self.assertEqual(close_frame['code'], 4003)

            reconnect_ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order_id}/?token={courier_token}',
            )
            reconnected, close_code = await reconnect_ws.connect()
            self.assertFalse(reconnected)
            self.assertEqual(close_code, 4003)

        async_to_sync(_run_disapprove_ws)()

    def test_websocket_subprotocol_auth_echoes_accepted_subprotocol(self):
        cust_token = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': 'wscustomer@example.com', 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
        order_res = self.client.post(
            reverse('delivery:order-list'),
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        order_id = order_res.data['id']

        async def _run_subprotocol():
            ws = WebsocketCommunicator(
                application,
                f'/ws/orders/{order_id}/',
                subprotocols=['bearer', cust_token],
            )
            connected, accepted_subprotocol = await ws.connect()
            await ws.disconnect()
            return connected, accepted_subprotocol

        connected, accepted_subprotocol = async_to_sync(_run_subprotocol)()
        self.assertTrue(connected)
        self.assertEqual(accepted_subprotocol, 'bearer')
        self.assertNotEqual(accepted_subprotocol, cust_token)


class DeliveryConcurrencyTestCase(APITransactionTestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(
            email='concowner@example.com',
            first_name='Conc',
            last_name='Owner',
            password='StrongPassword123!',
            is_restaurant_owner=True,
        )
        self.customer = User.objects.create_user(
            email='conccustomer@example.com',
            first_name='Conc',
            last_name='Customer',
            password='StrongPassword123!',
        )
        self.staff = User.objects.create_user(
            email='concstaff@example.com',
            first_name='Conc',
            last_name='Staff',
            password='StrongPassword123!',
            is_staff=True,
        )
        self.courier_user = User.objects.create_user(
            email='conccourier@example.com',
            first_name='Conc',
            last_name='Courier',
            password='StrongPassword123!',
        )
        self.courier = Courier.objects.create(
            user=self.courier_user,
            phone_number='+998907778899',
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.286000'),
            longitude=Decimal('69.204000'),
        )
        self.restaurant = Restaurant.objects.create(
            owner=self.owner,
            name='Conc Cafe',
            address='Toshkent',
            latitude=Decimal('41.285800'),
            longitude=Decimal('69.203600'),
            phone_number='+998901234567',
        )
        self.product = Product.objects.create(
            name='Somsa',
            price=Decimal('15000.00'),
            restaurant=self.restaurant,
        )

    def _token(self, email):
        return self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': email, 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']

    def _create_paid_order(self, cust_token, owner_token, move_to_preparing=True):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
        create_res = client.post(
            reverse('delivery:order-list'),
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        pay_res = client.post(
            create_res.data['payment_url'],
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        order_id = pay_res.data['order']['id']
        assignment_id = pay_res.data['order']['assigned_courier']['assignment_id']

        if move_to_preparing:
            owner_client = APIClient()
            owner_client.credentials(HTTP_AUTHORIZATION=f'Bearer {owner_token}')
            owner_client.post(
                reverse(
                    'restaurants:restaurant-confirm-order',
                    kwargs={'pk': self.restaurant.id, 'order_id': order_id},
                )
            )
            owner_client.post(
                reverse(
                    'restaurants:restaurant-preparing-order',
                    kwargs={'pk': self.restaurant.id, 'order_id': order_id},
                )
            )
        return order_id, assignment_id

    def test_concurrent_cancel_and_pickup_is_race_safe(self):
        cust_token = self._token('conccustomer@example.com')
        owner_token = self._token('concowner@example.com')
        staff_token = self._token('concstaff@example.com')
        courier_token = self._token('conccourier@example.com')

        order_id, assignment_id = self._create_paid_order(
            cust_token, owner_token, move_to_preparing=True
        )
        cancel_url = reverse('delivery:order-cancel', kwargs={'pk': order_id})
        pickup_url = reverse(
            'couriers:delivery-picked-up', kwargs={'pk': assignment_id}
        )

        barrier = threading.Barrier(2)

        def _hit(token, url):
            connections.close_all()
            try:
                client = APIClient()
                client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
                barrier.wait(timeout=5)
                return client.post(url).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_cancel = pool.submit(_hit, staff_token, cancel_url)
            f_pickup = pool.submit(_hit, courier_token, pickup_url)
            cancel_status = f_cancel.result(timeout=10)
            pickup_status = f_pickup.result(timeout=10)

        self.assertCountEqual([cancel_status, pickup_status], [200, 400])

        order = Order.objects.get(pk=order_id)
        assignment = DeliveryAssignment.objects.get(pk=assignment_id)
        self.courier.refresh_from_db()

        if cancel_status == 200:
            self.assertEqual(order.status, Order.Status.CANCELLED)
            self.assertEqual(order.payment_status, Order.PaymentStatus.REFUNDED)
            self.assertEqual(assignment.stage, DeliveryAssignment.Stage.CANCELLED)
            self.assertFalse(self.courier.is_busy)
        else:
            self.assertEqual(order.status, Order.Status.ON_THE_WAY)
            self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
            self.assertEqual(assignment.stage, DeliveryAssignment.Stage.PICKED_UP)
            self.assertTrue(self.courier.is_busy)

    def test_concurrent_double_cancel_sets_refunded_once(self):
        cust_token = self._token('conccustomer@example.com')
        owner_token = self._token('concowner@example.com')
        order_id, _ = self._create_paid_order(
            cust_token, owner_token, move_to_preparing=False
        )
        cancel_url = reverse('delivery:order-cancel', kwargs={'pk': order_id})

        barrier = threading.Barrier(2)

        def _cancel():
            connections.close_all()
            try:
                client = APIClient()
                client.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
                barrier.wait(timeout=5)
                return client.post(cancel_url).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = [
                f.result(timeout=10)
                for f in (pool.submit(_cancel), pool.submit(_cancel))
            ]

        self.assertCountEqual(statuses, [200, 400])
        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(order.payment_status, Order.PaymentStatus.REFUNDED)
        self.assertEqual(order.payment.status, Payment.Status.REFUNDED)

    def test_concurrent_payment_and_restaurant_delete_are_mutually_exclusive(self):
        cust_token = self._token('conccustomer@example.com')
        owner_token = self._token('concowner@example.com')

        cust_client = APIClient()
        cust_client.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
        create_res = cust_client.post(
            reverse('delivery:order-list'),
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998901112233',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        order_id = create_res.data['id']
        pay_url = create_res.data['payment_url']
        rest_delete_url = reverse(
            'restaurants:restaurant-detail', kwargs={'pk': self.restaurant.id}
        )

        barrier = threading.Barrier(2)

        def _pay():
            connections.close_all()
            try:
                c = APIClient()
                c.credentials(HTTP_AUTHORIZATION=f'Bearer {cust_token}')
                barrier.wait(timeout=5)
                return c.post(
                    pay_url,
                    {'card_number': '8600 1234 5678 9012'},
                    format='json',
                ).status_code
            finally:
                connections.close_all()

        def _delete_rest():
            connections.close_all()
            try:
                c = APIClient()
                c.credentials(HTTP_AUTHORIZATION=f'Bearer {owner_token}')
                barrier.wait(timeout=5)
                return c.delete(rest_delete_url).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_pay = pool.submit(_pay)
            f_del = pool.submit(_delete_rest)
            pay_status = f_pay.result(timeout=10)
            del_status = f_del.result(timeout=10)

        self.assertIn((pay_status, del_status), ((200, 400), (400, 204)))
        order = Order.objects.get(pk=order_id)
        self.restaurant.refresh_from_db()
        if pay_status == 200:
            self.assertEqual(del_status, 400)
            self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
            self.assertFalse(self.restaurant.is_deleted)
        else:
            self.assertEqual(del_status, 204)
            self.assertEqual(order.payment_status, Order.PaymentStatus.UNPAID)
            self.assertTrue(self.restaurant.is_deleted)
