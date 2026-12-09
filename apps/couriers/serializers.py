from rest_framework import serializers

from apps.base.serializers import validate_latitude, validate_longitude
from .models import Courier, DeliveryAssignment
from .services import build_map_urls, haversine_km


class CourierSerializer(serializers.ModelSerializer):
    """Serializer for reading and updating a courier's own profile."""

    email = serializers.EmailField(source='user.email', read_only=True)
    first_name = serializers.CharField(source='user.first_name', read_only=True)
    last_name = serializers.CharField(source='user.last_name', read_only=True)

    class Meta:
        model = Courier
        fields = (
            'id',
            'user',
            'email',
            'first_name',
            'last_name',
            'phone_number',
            'vehicle_type',
            'is_approved',
            'is_available',
            'is_busy',
            'latitude',
            'longitude',
            'location_updated_at',
            'created_at',
            'updated_at',
        )
        read_only_fields = (
            'id',
            'user',
            'is_approved',
            'is_busy',
            'location_updated_at',
            'created_at',
            'updated_at',
        )
        extra_kwargs = {
            'latitude': {'validators': [validate_latitude]},
            'longitude': {'validators': [validate_longitude]},
        }


class CourierRegisterSerializer(serializers.ModelSerializer):
    """Serializer for registering the authenticated user as a courier."""

    class Meta:
        model = Courier
        fields = ('phone_number', 'vehicle_type', 'latitude', 'longitude')
        extra_kwargs = {
            'latitude': {'validators': [validate_latitude], 'required': False},
            'longitude': {'validators': [validate_longitude], 'required': False},
        }

    def validate(self, attrs):
        user = self.context['request'].user
        if Courier.objects.filter(user=user).exists():
            raise serializers.ValidationError(
                "Ushbu akkount allaqachon kuryer sifatida ro'yxatdan o'tgan."
            )
        return attrs

    def create(self, validated_data):
        from django.utils import timezone

        user = self.context['request'].user
        has_coords = (
            validated_data.get('latitude') is not None
            and validated_data.get('longitude') is not None
        )
        return Courier.objects.create(
            user=user,
            location_updated_at=timezone.now() if has_coords else None,
            **validated_data,
        )


class CourierLocationSerializer(serializers.Serializer):
    """Serializer for updating a courier's live GPS coordinates."""

    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[validate_latitude],
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        validators=[validate_longitude],
    )


class DeliveryAssignmentSerializer(serializers.ModelSerializer):
    """Serializer for courier deliveries with stage-aware destination guidance."""

    order_status = serializers.CharField(source='order.status', read_only=True)
    restaurant_name = serializers.CharField(
        source='order.restaurant.name', read_only=True
    )
    total_price = serializers.DecimalField(
        source='order.total_price',
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )
    destination = serializers.SerializerMethodField()

    class Meta:
        model = DeliveryAssignment
        fields = (
            'id',
            'order',
            'order_status',
            'restaurant_name',
            'total_price',
            'stage',
            'distance_km',
            'destination',
            'reserved_at',
            'picked_up_at',
            'delivered_at',
        )
        read_only_fields = fields

    def get_destination(self, obj) -> dict | None:
        courier = obj.courier
        if obj.stage == DeliveryAssignment.Stage.RESERVED:
            target = obj.order.restaurant
            phase = 'to_restaurant'
            label = 'Restoran oldiga boring'
            name = target.name
            address = target.address
            phone_number = target.phone_number
            dest_lat, dest_lon = target.latitude, target.longitude
        elif obj.stage == DeliveryAssignment.Stage.PICKED_UP:
            order = obj.order
            phase = 'to_customer'
            label = 'Buyurtmachi oldiga boring'
            name = f"{order.user.first_name} {order.user.last_name}".strip()
            address = order.address
            phone_number = order.phone_number
            dest_lat, dest_lon = order.latitude, order.longitude
        else:
            return None

        distance_km = haversine_km(
            courier.latitude,
            courier.longitude,
            dest_lat,
            dest_lon,
        )
        yandex_url, google_url = build_map_urls(
            courier.latitude,
            courier.longitude,
            dest_lat,
            dest_lon,
        )
        return {
            'phase': phase,
            'label': label,
            'name': name,
            'address': address,
            'phone_number': phone_number,
            'latitude': str(dest_lat) if dest_lat is not None else None,
            'longitude': str(dest_lon) if dest_lon is not None else None,
            'distance_km': distance_km,
            'yandex_maps_url': yandex_url,
            'google_maps_url': google_url,
        }
