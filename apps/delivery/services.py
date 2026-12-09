from decimal import Decimal
import re
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.couriers.services import assign_nearest_courier, haversine_km
from apps.restaurants.models import Restaurant
from .models import Order, Payment
from .realtime import notify_order_update, notify_restaurant_order

BASE_DELIVERY_FEE = Decimal('5000.00')
PER_KM_DELIVERY_FEE = Decimal('2000.00')


def calculate_delivery_fee(restaurant, order_lat, order_lon):
    """Calculate delivery fee from distance between restaurant and customer."""
    distance_km = haversine_km(
        restaurant.latitude,
        restaurant.longitude,
        order_lat,
        order_lon,
    )
    if distance_km is None:
        return BASE_DELIVERY_FEE
    return (
        BASE_DELIVERY_FEE + Decimal(str(distance_km)) * PER_KM_DELIVERY_FEE
    ).quantize(Decimal('0.01'))


def normalize_card_number(raw_card_number):
    return re.sub(r'[\s-]+', '', raw_card_number or '')


def detect_card_brand(digits):
    if digits.startswith('4'):
        return Payment.CardBrand.VISA
    if digits.startswith(('8600', '5614')):
        return Payment.CardBrand.UZCARD
    if digits.startswith('9860'):
        return Payment.CardBrand.HUMO
    return Payment.CardBrand.OTHER


def validate_card_payload(raw_card_number, raw_cvv=None):
    """Validate 16-digit card number and enforce CVV only when the card is Visa."""
    digits = normalize_card_number(raw_card_number)
    if not digits.isdigit() or len(digits) != 16:
        raise serializers.ValidationError(
            {'card_number': "Karta raqami 16 ta raqamdan iborat bo'lishi kerak."}
        )

    brand = detect_card_brand(digits)
    if brand == Payment.CardBrand.VISA:
        cvv_clean = (raw_cvv or '').strip()
        if not cvv_clean.isdigit() or len(cvv_clean) not in (3, 4):
            raise serializers.ValidationError(
                {'cvv': "Visa karta uchun 3-4 xonali CVV kodi kiritilishi shart."}
            )
    return digits, brand


@transaction.atomic
def complete_demo_payment(payment, card_number, cvv=None):
    """Always succeed in demo mode, send paid order to restaurant, and reserve nearest courier."""
    order = Order.objects.select_for_update().get(pk=payment.order_id)
    locked_restaurant = Restaurant.objects.select_for_update().get(
        pk=order.restaurant_id
    )
    order.restaurant = locked_restaurant
    locked_payment = Payment.objects.select_for_update().get(pk=payment.pk)

    if locked_payment.status == Payment.Status.PAID:
        raise serializers.ValidationError(
            {'detail': "Ushbu buyurtma allaqachon to'langan."}
        )
    if order.status == Order.Status.CANCELLED:
        raise serializers.ValidationError(
            {'detail': "Bekor qilingan buyurtma uchun to'lov qilib bo'lmaydi."}
        )
    if locked_restaurant.is_deleted:
        raise serializers.ValidationError(
            {'detail': "O'chirilgan restoran buyurtmasi uchun to'lov qilib bo'lmaydi."}
        )

    digits, brand = validate_card_payload(card_number, cvv)

    locked_payment.status = Payment.Status.PAID
    locked_payment.card_brand = brand
    locked_payment.card_last4 = digits[-4:]
    locked_payment.paid_at = timezone.now()
    locked_payment.save(update_fields=['status', 'card_brand', 'card_last4', 'paid_at'])

    order.payment_status = Order.PaymentStatus.PAID
    order.status = Order.Status.PENDING
    order.save(update_fields=['payment_status', 'status'])

    assignment = assign_nearest_courier(order)

    restaurant_id = order.restaurant_id
    order_id = order.id
    order_status = order.status
    payment_status = order.payment_status
    total_price_str = str(order.total_price)
    courier_id = assignment.courier_id if assignment else None

    def _notify():
        notify_restaurant_order(
            restaurant_id,
            'order_paid',
            {
                'order_id': order_id,
                'status': order_status,
                'total_price': total_price_str,
            },
        )
        notify_order_update(
            order_id,
            'order_status_updated',
            {
                'order_id': order_id,
                'status': order_status,
                'payment_status': payment_status,
                'courier_id': courier_id,
            },
        )

    transaction.on_commit(_notify)
    return locked_payment, order
