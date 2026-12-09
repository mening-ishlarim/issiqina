from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.delivery.models import Order
from apps.prodacts.models import Product
from apps.restaurants.models import Restaurant
from .models import Courier, DeliveryAssignment

User = get_user_model()


class CouriersAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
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

        self.courier_near = Courier.objects.create(
            user=self.courier_near_user,
            phone_number='+998901111111',
            vehicle_type=Courier.VehicleType.SCOOTER,
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.312000'),
            longitude=Decimal('69.281000'),
        )
        self.courier_far = Courier.objects.create(
            user=self.courier_far_user,
            phone_number='+998902222222',
            vehicle_type=Courier.VehicleType.CAR,
            is_approved=True,
            is_available=True,
            is_busy=False,
            latitude=Decimal('41.250000'),
            longitude=Decimal('69.150000'),
        )
        self.courier_busy = Courier.objects.create(
            user=self.courier_busy_user,
            phone_number='+998903333333',
            vehicle_type=Courier.VehicleType.SCOOTER,
            is_approved=True,
            is_available=True,
            is_busy=True,
            latitude=Decimal('41.311100'),
            longitude=Decimal('69.279700'),
        )

        self.restaurant = Restaurant.objects.create(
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

        # Unapproved courier at exact customer location is skipped until admin approves
        self.client.post(
            reverse('couriers:location'),
            {'latitude': '41.311100', 'longitude': '69.279700'},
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
        assigned = pay_res.data['order']['assigned_courier']
        self.assertIsNotNone(assigned)
        self.assertEqual(assigned['courier_id'], self.courier_near.id)
        self.assertEqual(assigned['stage'], DeliveryAssignment.Stage.RESERVED)

        # Near courier sees active delivery targeting the RESTAURANT first
        self._auth_as('near@example.com')
        active_res = self.client.get(self.active_delivery_url)
        self.assertEqual(active_res.status_code, status.HTTP_200_OK)
        self.assertEqual(active_res.data['destination']['phase'], 'to_restaurant')
        self.assertEqual(active_res.data['destination']['name'], 'Osh Markazi')
        self.assertIn('yandex.uz/maps', active_res.data['destination']['yandex_maps_url'])
        self.assertIn('google.com/maps', active_res.data['destination']['google_maps_url'])
        assignment_id = active_res.data['id']

        # Courier presses "zakazni oldim" -> order becomes on_the_way, target switches to CUSTOMER
        pickup_res = self.client.post(
            reverse('couriers:delivery-picked-up', kwargs={'pk': assignment_id})
        )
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
