from decimal import Decimal
from django.conf import settings
from django.db import transaction
from django.urls import reverse
from rest_framework import serializers

from apps.base.serializers import validate_latitude, validate_longitude
from apps.couriers.services import haversine_km
from apps.prodacts.models import Product
from .models import Order, OrderItem, Payment
from .services import (
    calculate_delivery_fee,
    complete_demo_payment,
    validate_card_payload,
)


class OrderItemSerializer(serializers.ModelSerializer):
    """Read serializer for order line items."""

    product_name = serializers.CharField(source='product.name', read_only=True)
    subtotal = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = OrderItem
        fields = (
            'id',
            'product',
            'product_name',
            'quantity',
            'price',
            'subtotal',
        )


class PaymentSerializer(serializers.ModelSerializer):
    """Read serializer for demo payment records."""

    class Meta:
        model = Payment
        fields = (
            'id',
            'amount',
            'status',
            'card_brand',
            'card_last4',
            'paid_at',
            'created_at',
        )
        read_only_fields = fields


class OrderSerializer(serializers.ModelSerializer):
    """Read serializer for delivery orders including breakdown, payment URL, and assigned courier."""

    user_email = serializers.EmailField(source='user.email', read_only=True)
    restaurant_name = serializers.CharField(source='restaurant.name', read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)
    assigned_courier = serializers.SerializerMethodField()
    payment_url = serializers.SerializerMethodField()
    payment = PaymentSerializer(read_only=True)

    class Meta:
        model = Order
        fields = (
            'id',
            'user',
            'user_email',
            'restaurant',
            'restaurant_name',
            'address',
            'latitude',
            'longitude',
            'phone_number',
            'note',
            'status',
            'payment_status',
            'subtotal_price',
            'delivery_fee',
            'total_price',
            'payment_url',
            'payment',
            'assigned_courier',
            'items',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields

    def get_assigned_courier(self, obj) -> dict | None:
        assignment = next(
            (
                item
                for item in obj.assignments.all()
                if item.stage in ('reserved', 'picked_up', 'delivered')
            ),
            None,
        )
        if not assignment:
            return None
        courier = assignment.courier
        include_coords = assignment.stage in ('reserved', 'picked_up')
        return {
            'assignment_id': assignment.id,
            'courier_id': courier.id,
            'name': f"{courier.user.first_name} {courier.user.last_name}".strip(),
            'phone_number': courier.phone_number,
            'vehicle_type': courier.vehicle_type,
            'stage': assignment.stage,
            'distance_km': assignment.distance_km,
            'latitude': (
                str(courier.latitude)
                if include_coords and courier.latitude is not None
                else None
            ),
            'longitude': (
                str(courier.longitude)
                if include_coords and courier.longitude is not None
                else None
            ),
        }

    def get_payment_url(self, obj) -> str:
        return reverse('delivery:order-pay', kwargs={'pk': obj.pk})


class OrderItemInputSerializer(serializers.Serializer):
    """Input serializer for a single item when placing an order."""

    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.filter(is_deleted=False)
    )
    quantity = serializers.IntegerField(min_value=1)


class OrderCreateSerializer(serializers.ModelSerializer):
    """Serializer for placing a single-restaurant order with required delivery coordinates."""

    items = OrderItemInputSerializer(many=True, write_only=True)

    class Meta:
        model = Order
        fields = (
            'restaurant',
            'address',
            'latitude',
            'longitude',
            'phone_number',
            'note',
            'items',
        )
        extra_kwargs = {
            'latitude': {
                'validators': [validate_latitude],
                'required': True,
                'allow_null': False,
            },
            'longitude': {
                'validators': [validate_longitude],
                'required': True,
                'allow_null': False,
            },
        }

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError("Kamida bitta mahsulot tanlanishi kerak.")
        return value

    def validate(self, attrs):
        restaurant = attrs['restaurant']
        items = attrs['items']

        if restaurant.is_deleted or not restaurant.is_currently_open:
            raise serializers.ValidationError(
                {'restaurant': "Ushbu restoran hozirda yopiq."}
            )

        if restaurant.latitude is not None and restaurant.longitude is not None:
            distance_km = haversine_km(
                restaurant.latitude,
                restaurant.longitude,
                attrs['latitude'],
                attrs['longitude'],
            )
            if (
                distance_km is not None
                and distance_km > settings.MAX_DELIVERY_DISTANCE_KM
            ):
                raise serializers.ValidationError(
                    {
                        'address': (
                            f"Yetkazib berish masofasi juda uzoq ({distance_km} km). "
                            f"Maksimal ruxsat etilgan masofa: {settings.MAX_DELIVERY_DISTANCE_KM} km."
                        )
                    }
                )

        restaurant_ids = {item['product'].restaurant_id for item in items}
        if len(restaurant_ids) > 1 or restaurant.id not in restaurant_ids:
            raise serializers.ValidationError(
                {'items': "Bir buyurtmada faqat bitta restorandan zakaz berish mumkin."}
            )

        for item in items:
            product = item['product']
            if not product.is_available:
                raise serializers.ValidationError(
                    {'items': f"'{product.name}' hozirda mavjud emas."}
                )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop('items')
        user = self.context['request'].user

        aggregated = {}
        for item in items_data:
            product = item['product']
            qty = item['quantity']
            if product.id in aggregated:
                aggregated[product.id]['quantity'] += qty
            else:
                aggregated[product.id] = {'product': product, 'quantity': qty}

        order = Order.objects.create(
            user=user,
            status=Order.Status.AWAITING_PAYMENT,
            payment_status=Order.PaymentStatus.UNPAID,
            **validated_data,
        )

        subtotal_price = Decimal('0.00')
        order_items = []
        for entry in aggregated.values():
            product = entry['product']
            quantity = entry['quantity']
            order_items.append(
                OrderItem(
                    order=order,
                    product=product,
                    quantity=quantity,
                    price=product.price,
                )
            )
            subtotal_price += product.price * quantity

        OrderItem.objects.bulk_create(order_items)
        delivery_fee = calculate_delivery_fee(
            order.restaurant,
            order.latitude,
            order.longitude,
        )
        total_price = subtotal_price + delivery_fee

        order.subtotal_price = subtotal_price
        order.delivery_fee = delivery_fee
        order.total_price = total_price
        order.save(update_fields=['subtotal_price', 'delivery_fee', 'total_price'])

        Payment.objects.create(
            order=order,
            amount=total_price,
            status=Payment.Status.PENDING,
        )
        return order

    def to_representation(self, instance):
        return OrderSerializer(instance, context=self.context).data


class DemoPaymentSerializer(serializers.Serializer):
    """Serializer for processing demo card payment (CVV required only for Visa)."""

    card_number = serializers.CharField(max_length=25, required=True)
    cvv = serializers.CharField(max_length=4, required=False, allow_blank=True)

    def validate(self, attrs):
        validate_card_payload(attrs.get('card_number'), attrs.get('cvv'))
        return attrs

    def save(self, **kwargs):
        payment = self.context['payment']
        return complete_demo_payment(
            payment,
            self.validated_data['card_number'],
            self.validated_data.get('cvv'),
        )
