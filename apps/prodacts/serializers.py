from rest_framework import serializers

from apps.base.serializers import TranslatedFieldsRequiredMixin
from .models import Product, ProductCategory


class ProductCategorySerializer(
    TranslatedFieldsRequiredMixin,
    serializers.ModelSerializer,
):
    """Serializer for restaurant product categories with uz/ru/en translations."""

    required_translated_fields = ('name',)
    restaurant_name = serializers.CharField(source='restaurant.name', read_only=True)

    class Meta:
        model = ProductCategory
        fields = (
            'id',
            'name',
            'name_uz',
            'name_ru',
            'name_en',
            'restaurant',
            'restaurant_name',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')
        extra_kwargs = {
            'name': {'required': False},
        }

    def validate_restaurant(self, value):
        if value.is_deleted:
            raise serializers.ValidationError(
                "O'chirilgan restoran uchun kategoriya yaratib bo'lmaydi."
            )
        return value


class ProductSerializer(TranslatedFieldsRequiredMixin, serializers.ModelSerializer):
    """Serializer for restaurant products with uz/ru/en translations."""

    required_translated_fields = ('name',)
    restaurant_name = serializers.CharField(source='restaurant.name', read_only=True)
    category_name = serializers.CharField(
        source='category.name',
        read_only=True,
        default=None,
    )

    class Meta:
        model = Product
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
            'price',
            'weight',
            'image',
            'is_available',
            'restaurant',
            'restaurant_name',
            'category',
            'category_name',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')
        extra_kwargs = {
            'name': {'required': False},
        }

    def validate_restaurant(self, value):
        if value.is_deleted:
            raise serializers.ValidationError(
                "O'chirilgan restoran uchun kategoriya yaratib bo'lmaydi."
            )
        return value

    def validate_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Narx 0 dan katta bo'lishi kerak.")
        return value

    def validate_weight(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("Og'irlik 0 dan katta bo'lishi kerak.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        restaurant = attrs.get(
            'restaurant',
            getattr(self.instance, 'restaurant', None),
        )
        category = attrs.get(
            'category',
            getattr(self.instance, 'category', None),
        )
        if restaurant and restaurant.is_deleted:
            raise serializers.ValidationError(
                {'restaurant': "O'chirilgan restoran uchun mahsulot qo'shib yoki tahrirlab bo'lmaydi."}
            )
        if category and category.is_deleted:
            raise serializers.ValidationError(
                {'category': "Tanlangan kategoriya o'chirilgan."}
            )
        if category and restaurant and category.restaurant_id != restaurant.id:
            raise serializers.ValidationError(
                {'category': "Tanlangan kategoriya ushbu restoranga tegishli emas."}
            )
        return attrs
