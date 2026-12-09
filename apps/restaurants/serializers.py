from rest_framework import serializers

from apps.base.serializers import (
    TranslatedFieldsRequiredMixin,
    validate_latitude,
    validate_longitude,
)
from .models import Category, Restaurant


class CategorySerializer(TranslatedFieldsRequiredMixin, serializers.ModelSerializer):
    """Serializer for restaurant categories with uz/ru/en translations."""

    required_translated_fields = ('name',)

    class Meta:
        model = Category
        fields = (
            'id',
            'name',
            'name_uz',
            'name_ru',
            'name_en',
            'description',
            'description_uz',
            'description_ru',
            'description_en',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')
        extra_kwargs = {
            'name': {'required': False},
        }


class RestaurantSerializer(TranslatedFieldsRequiredMixin, serializers.ModelSerializer):
    """Serializer for restaurants with uz/ru/en translations, owner, coordinates, and hours."""

    required_translated_fields = ('name', 'address')
    owner_email = serializers.EmailField(source='owner.email', read_only=True, default=None)
    category_name = serializers.CharField(
        source='category.name',
        read_only=True,
        default=None,
    )
    is_currently_open = serializers.BooleanField(read_only=True)

    class Meta:
        model = Restaurant
        fields = (
            'id',
            'owner',
            'owner_email',
            'name',
            'name_uz',
            'name_ru',
            'name_en',
            'description',
            'description_uz',
            'description_ru',
            'description_en',
            'logo',
            'address',
            'address_uz',
            'address_ru',
            'address_en',
            'latitude',
            'longitude',
            'phone_number',
            'category',
            'category_name',
            'is_open',
            'open_time',
            'close_time',
            'is_currently_open',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'owner', 'owner_email', 'is_currently_open', 'created_at', 'updated_at')
        extra_kwargs = {
            'name': {'required': False},
            'address': {'required': False},
            'latitude': {'validators': [validate_latitude]},
            'longitude': {'validators': [validate_longitude]},
        }

    def validate(self, attrs):
        attrs = super().validate(attrs)
        open_time = attrs.get('open_time', getattr(self.instance, 'open_time', None))
        close_time = attrs.get('close_time', getattr(self.instance, 'close_time', None))
        if (open_time is None) != (close_time is None):
            raise serializers.ValidationError(
                {'open_time': "open_time va close_time ikkalasi birga kiritilishi kerak."}
            )
        return attrs
