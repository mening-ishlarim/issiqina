from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import threading
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connections
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from apps.delivery.models import Order
from apps.prodacts.models import Product
from apps.restaurants.models import Restaurant
from .models import Courier, DeliveryAssignment
from .services import assign_nearest_courier

User = get_user_model()


class CouriersAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(
            email='restowner@example.com',
            first_name='Rest',
            last_name='Owner',
            password='StrongPassword123!',
            is_restaurant_owner=True,
        )
        self.customer = User.objects.create_user(
            email='customer@example.com',
            first_name='Sardor',
            last_name='Karimov',
            password='StrongPassword123!',
        )
        self.courier_near_user = User.objects.create_user(
            email='near@example.com',
            first_name='Yaqin',
            last_name='Kuryer',
            password='StrongPassword123!',
        )
        self.courier_far_user = User.objects.create_user(
            email='far@example.com',
            first_name='Uzoq',
            last_name='Kuryer',
            password='StrongPassword123!',
        )
        self.courier_busy_user = User.objects.create_user(
            email='busy@example.com',
            first_name='Band',
            last_name='Kuryer',
            password='StrongPassword123!',
        )

        # Near to restaurant (41.285800, 69.203600), even though far from customer
        self.courier_near = Courier.objects.create(
            user=self.courier_near_user,
            phone_number='+998901111111',
            vehicle_type=Courier.VehicleType.SCOOTER,
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.286000'),
            longitude=Decimal('69.204000'),
        )
        # Right next to customer (41.311100, 69.279700), but ~7km from restaurant
        self.courier_far = Courier.objects.create(
            user=self.courier_far_user,
            phone_number='+998902222222',
            vehicle_type=Courier.VehicleType.CAR,
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.311100'),
            longitude=Decimal('69.279700'),
        )
        self.courier_busy = Courier.objects.create(
            user=self.courier_busy_user,
            phone_number='+998903333333',
            vehicle_type=Courier.VehicleType.SCOOTER,
            is_approved=True,
            is_available=True,
            is_busy=True,
            latitude=Decimal('41.285800'),
            longitude=Decimal('69.203600'),
        )

        self.restaurant = Restaurant.objects.create(
            owner=self.owner,
            name='Osh Markazi',
            address='Toshkent, Chilonzor',
            latitude=Decimal('41.285800'),
            longitude=Decimal('69.203600'),
            phone_number='+998901234567',
        )
        self.product = Product.objects.create(
            name="To'y oshi",
            price=Decimal('45000.00'),
            is_available=True,
            restaurant=self.restaurant,
        )

        self.orders_url = reverse('delivery:order-list')
        self.active_delivery_url = reverse('couriers:delivery-active')

    def _auth_as(self, email, password='StrongPassword123!'):
        res = self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': email, 'password': password},
            format='json',
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")

    def _place_order(self):
        self._auth_as('customer@example.com')
        create_res = self.client.post(
            self.orders_url,
            {
                'restaurant': self.restaurant.id,
                'address': 'Toshkent, Amir Temur xiyoboni',
                'latitude': '41.311100',
                'longitude': '69.279700',
                'phone_number': '+998909998877',
                'items': [{'product': self.product.id, 'quantity': 1}],
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(create_res.data['assigned_courier'])

        pay_res = self.client.post(
            create_res.data['payment_url'],
            {'card_number': '8600 1234 5678 9012'},
            format='json',
        )
        self.assertEqual(pay_res.status_code, status.HTTP_200_OK)
        return pay_res

    def test_courier_registration_and_location_update(self):
        new_user = User.objects.create_user(
            email='newcourier@example.com',
            first_name='Yangi',
            last_name='Kuryer',
            password='StrongPassword123!',
        )
        self._auth_as('newcourier@example.com')

        reg_res = self.client.post(
            reverse('couriers:register'),
            {'phone_number': '+998904445566', 'vehicle_type': 'bicycle'},
            format='json',
        )
        self.assertEqual(reg_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(reg_res.data['user'], new_user.id)
        self.assertFalse(reg_res.data['is_approved'])

        # Courier cannot self-approve via profile PATCH
        self.client.patch(
            reverse('couriers:profile'),
            {'is_approved': True},
            format='json',
        )
        new_courier = Courier.objects.get(user=new_user)
        self.assertFalse(new_courier.is_approved)

        # Unapproved courier cannot access delivery endpoints
        self.assertEqual(
            self.client.get(self.active_delivery_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Unapproved courier right at the restaurant is skipped until admin approves
        self.client.post(
            reverse('couriers:location'),
            {'latitude': '41.285800', 'longitude': '69.203600'},
            format='json',
        )
        order_res = self._place_order()
        self.assertEqual(
            order_res.data['order']['assigned_courier']['courier_id'],
            self.courier_near.id,
        )

        # Admin approves courier -> now active deliveries endpoint is accessible
        new_courier.is_approved = True
        new_courier.save(update_fields=['is_approved'])
        self._auth_as('newcourier@example.com')
        self.assertEqual(
            self.client.get(self.active_delivery_url).status_code,
            status.HTTP_200_OK,
        )

        bad_loc = self.client.post(
            reverse('couriers:location'),
            {'latitude': '120.000000', 'longitude': '69.200000'},
            format='json',
        )
        self.assertEqual(bad_loc.status_code, status.HTTP_400_BAD_REQUEST)

        ok_loc = self.client.post(
            reverse('couriers:location'),
            {'latitude': '41.300000', 'longitude': '69.250000'},
            format='json',
        )
        self.assertEqual(ok_loc.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(ok_loc.data['location_updated_at'])

    def test_nearest_courier_reserved_and_two_stage_delivery(self):
        pay_res = self._place_order()
        order_id = pay_res.data['order']['id']
        assigned = pay_res.data['order']['assigned_courier']
        self.assertIsNotNone(assigned)
        # Must pick courier nearest to the RESTAURANT, not the customer
        self.assertEqual(assigned['courier_id'], self.courier_near.id)
        self.assertEqual(assigned['stage'], DeliveryAssignment.Stage.RESERVED)
        self.assertEqual(assigned['latitude'], '41.286000')
        self.assertEqual(assigned['longitude'], '69.204000')

        # Near courier sees active delivery targeting the RESTAURANT first
        self._auth_as('near@example.com')
        active_res = self.client.get(self.active_delivery_url)
        self.assertEqual(active_res.status_code, status.HTTP_200_OK)
        self.assertEqual(active_res.data['destination']['phase'], 'to_restaurant')
        self.assertEqual(active_res.data['destination']['name'], 'Osh Markazi')
        self.assertIn('yandex.uz/maps', active_res.data['destination']['yandex_maps_url'])
        self.assertIn('google.com/maps', active_res.data['destination']['google_maps_url'])
        assignment_id = active_res.data['id']
        pickup_url = reverse('couriers:delivery-picked-up', kwargs={'pk': assignment_id})

        # Cannot pick up before restaurant starts preparing (status=PENDING)
        early_pickup = self.client.post(pickup_url)
        self.assertEqual(early_pickup.status_code, status.HTTP_400_BAD_REQUEST)

        # Restaurant confirms -> still cannot pick up before 'preparing'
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
        self._auth_as('near@example.com')
        self.assertEqual(self.client.post(pickup_url).status_code, status.HTTP_400_BAD_REQUEST)

        # Restaurant starts preparing -> courier can now pick up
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

        # Courier presses "zakazni oldim" -> order becomes on_the_way, target switches to CUSTOMER
        self._auth_as('near@example.com')
        pickup_res = self.client.post(pickup_url)
        self.assertEqual(pickup_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pickup_res.data['stage'], DeliveryAssignment.Stage.PICKED_UP)
        self.assertEqual(pickup_res.data['order_status'], Order.Status.ON_THE_WAY)
        self.assertEqual(pickup_res.data['destination']['phase'], 'to_customer')
        self.assertEqual(pickup_res.data['destination']['name'], 'Sardor Karimov')
        self.assertEqual(pickup_res.data['destination']['phone_number'], '+998909998877')

        # Courier completes delivery -> order delivered, courier freed
        deliv_res = self.client.post(
            reverse('couriers:delivery-delivered', kwargs={'pk': assignment_id})
        )
        self.assertEqual(deliv_res.status_code, status.HTTP_200_OK)
        self.assertEqual(deliv_res.data['stage'], DeliveryAssignment.Stage.DELIVERED)
        self.assertEqual(deliv_res.data['order_status'], Order.Status.DELIVERED)
        self.assertIsNone(deliv_res.data['destination'])
        self.courier_near.refresh_from_db()
        self.assertFalse(self.courier_near.is_busy)

    def test_reject_reassigns_to_next_nearest_and_cancel_frees_courier(self):
        pay_res = self._place_order()
        assignment_id = pay_res.data['order']['assigned_courier']['assignment_id']
        order_id = pay_res.data['order']['id']

        # Near courier rejects -> freed and order moves to far courier
        self._auth_as('near@example.com')
        rej_res = self.client.post(
            reverse('couriers:delivery-reject', kwargs={'pk': assignment_id})
        )
        self.assertEqual(rej_res.status_code, status.HTTP_200_OK)
        self.assertTrue(rej_res.data['reassigned'])

        self.courier_near.refresh_from_db()
        self.courier_far.refresh_from_db()
        self.assertFalse(self.courier_near.is_busy)
        self.assertTrue(self.courier_far.is_busy)

        # Customer cancels pending order -> far courier is freed too
        self._auth_as('customer@example.com')
        cancel_res = self.client.post(
            reverse('delivery:order-cancel', kwargs={'pk': order_id})
        )
        self.assertEqual(cancel_res.status_code, status.HTTP_200_OK)
        self.courier_far.refresh_from_db()
        self.assertFalse(self.courier_far.is_busy)

    def test_waiting_order_assigned_via_claim_nearest_when_courier_frees(self):
        # Busy all approved couriers temporarily
        self.courier_near.is_busy = True
        self.courier_near.save(update_fields=['is_busy'])
        self.courier_far.is_busy = True
        self.courier_far.save(update_fields=['is_busy'])

        pay_res = self._place_order()
        self.assertIsNone(pay_res.data['order']['assigned_courier'])
        waiting_order_id = pay_res.data['order']['id']

        # Near courier becomes free and claims nearest waiting order
        self.courier_near.is_busy = False
        self.courier_near.save(update_fields=['is_busy'])
        self._auth_as('near@example.com')
        claim_res = self.client.post(reverse('couriers:delivery-claim-nearest'))
        self.assertEqual(claim_res.status_code, status.HTTP_200_OK)
        self.assertEqual(claim_res.data['order'], waiting_order_id)
        self.assertEqual(claim_res.data['stage'], DeliveryAssignment.Stage.RESERVED)

        # DB UniqueConstraint prevents creating a second active assignment for the same order
        from django.db import IntegrityError

        with self.assertRaises(IntegrityError):
            DeliveryAssignment.objects.create(
                order_id=waiting_order_id,
                courier=self.courier_far,
                stage=DeliveryAssignment.Stage.RESERVED,
            )


class CouriersConcurrencyTestCase(APITransactionTestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(
            email='ccowner@example.com',
            first_name='CC',
            last_name='Owner',
            password='StrongPassword123!',
        )
        self.customer = User.objects.create_user(
            email='cccustomer@example.com',
            first_name='CC',
            last_name='Customer',
            password='StrongPassword123!',
        )
        self.courier_1_user = User.objects.create_user(
            email='cc1@example.com',
            first_name='Courier',
            last_name='One',
            password='StrongPassword123!',
        )
        self.courier_2_user = User.objects.create_user(
            email='cc2@example.com',
            first_name='Courier',
            last_name='Two',
            password='StrongPassword123!',
        )
        self.courier_1 = Courier.objects.create(
            user=self.courier_1_user,
            phone_number='+998901010101',
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.286000'),
            longitude=Decimal('69.204000'),
        )
        self.courier_2 = Courier.objects.create(
            user=self.courier_2_user,
            phone_number='+998902020202',
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.286100'),
            longitude=Decimal('69.204100'),
        )
        self.restaurant = Restaurant.objects.create(
            owner=self.owner,
            name='CC Cafe',
            address='Toshkent',
            latitude=Decimal('41.285800'),
            longitude=Decimal('69.203600'),
            phone_number='+998901234567',
        )
        self.product = Product.objects.create(
            name='Lagman',
            price=Decimal('30000.00'),
            restaurant=self.restaurant,
        )

    def _token(self, email):
        return self.client.post(
            reverse('accunts:token-obtain-pair'),
            {'email': email, 'password': 'StrongPassword123!'},
            format='json',
        ).data['access']

    def test_concurrent_claim_nearest_creates_single_active_assignment(self):
        waiting_order = Order.objects.create(
            user=self.customer,
            restaurant=self.restaurant,
            address='Toshkent',
            latitude=Decimal('41.311100'),
            longitude=Decimal('69.279700'),
            phone_number='+998909998877',
            status=Order.Status.PENDING,
            payment_status=Order.PaymentStatus.PAID,
        )
        t1 = self._token('cc1@example.com')
        t2 = self._token('cc2@example.com')
        claim_url = reverse('couriers:delivery-claim-nearest')
        barrier = threading.Barrier(2)

        def _claim(token):
            connections.close_all()
            try:
                client = APIClient()
                client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
                barrier.wait(timeout=5)
                res = client.post(claim_url)
                return res.status_code, res.data
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_claim, t1)
            f2 = pool.submit(_claim, t2)
            res1 = f1.result(timeout=10)
            res2 = f2.result(timeout=10)

        self.assertEqual(res1[0], 200)
        self.assertEqual(res2[0], 200)
        claimed_ids = [
            data.get('id')
            for _, data in (res1, res2)
            if data.get('order') == waiting_order.id
        ]
        self.assertEqual(len(claimed_ids), 1)
        self.assertEqual(
            DeliveryAssignment.objects.filter(
                order=waiting_order,
                stage__in=(
                    DeliveryAssignment.Stage.RESERVED,
                    DeliveryAssignment.Stage.PICKED_UP,
                ),
            ).count(),
            1,
        )

    def test_concurrent_assign_nearest_assigns_single_courier_at_most_once(self):
        self.courier_2.is_available = False
        self.courier_2.save(update_fields=['is_available'])

        order_1 = Order.objects.create(
            user=self.customer,
            restaurant=self.restaurant,
            address='Toshkent 1',
            latitude=Decimal('41.311100'),
            longitude=Decimal('69.279700'),
            phone_number='+998909998877',
            status=Order.Status.PENDING,
            payment_status=Order.PaymentStatus.PAID,
        )
        order_2 = Order.objects.create(
            user=self.customer,
            restaurant=self.restaurant,
            address='Toshkent 2',
            latitude=Decimal('41.312000'),
            longitude=Decimal('69.280000'),
            phone_number='+998909998877',
            status=Order.Status.PENDING,
            payment_status=Order.PaymentStatus.PAID,
        )
        barrier = threading.Barrier(2)

        def _assign(order):
            connections.close_all()
            try:
                barrier.wait(timeout=5)
                return assign_nearest_courier(order)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_assign, order_1)
            f2 = pool.submit(_assign, order_2)
            a1 = f1.result(timeout=10)
            a2 = f2.result(timeout=10)

        assigned = [a for a in (a1, a2) if a is not None]
        self.assertEqual(len(assigned), 1)
        self.assertEqual(
            DeliveryAssignment.objects.filter(
                courier=self.courier_1,
                stage__in=(
                    DeliveryAssignment.Stage.RESERVED,
                    DeliveryAssignment.Stage.PICKED_UP,
                ),
            ).count(),
            1,
        )

    def test_location_update_sends_websocket_only_on_commit(self):
        from unittest.mock import patch
        from django.db import transaction

        order = Order.objects.create(
            user=self.customer,
            restaurant=self.restaurant,
            address='Toshkent',
            latitude=Decimal('41.311100'),
            longitude=Decimal('69.279700'),
            phone_number='+998909998877',
            status=Order.Status.PENDING,
            payment_status=Order.PaymentStatus.PAID,
        )
        DeliveryAssignment.objects.create(
            order=order,
            courier=self.courier_1,
            stage=DeliveryAssignment.Stage.RESERVED,
        )
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {self._token('cc1@example.com')}")
        location_url = reverse('couriers:location')

        with patch('apps.couriers.views.notify_order_update') as mock_notify:
            try:
                with transaction.atomic():
                    res = client.post(
                        location_url,
                        {'latitude': '41.290000', 'longitude': '69.210000'},
                        format='json',
                    )
                    self.assertEqual(res.status_code, 200)
                    mock_notify.assert_not_called()
                    raise RuntimeError('force rollback')
            except RuntimeError:
                pass
            mock_notify.assert_not_called()

            res_ok = client.post(
                location_url,
                {'latitude': '41.295000', 'longitude': '69.215000'},
                format='json',
            )
            self.assertEqual(res_ok.status_code, 200)
            mock_notify.assert_called_once()
