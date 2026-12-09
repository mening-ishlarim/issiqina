from django.utils import timezone
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from apps.base.permissions import IsAdminOrRestaurantOwner
from .filters import ProductFilter
from .models import Product, ProductCategory
from .serializers import ProductCategorySerializer, ProductSerializer


class _RestaurantScopedWriteMixin:
    """Ensure only the restaurant owner or staff can create, move, or soft-delete items."""

    def _check_restaurant_owner(self, restaurant):
        user = self.request.user
        if not (
            user.is_staff
            or (
                getattr(user, 'is_restaurant_owner', False)
                and restaurant.owner_id == user.id
            )
        ):
            raise PermissionDenied(
                "Siz faqat admin ruxsat bergan o'zingizga tegishli restoran uchun mahsulot yoki kategoriya boshqara olasiz."
            )

    def perform_create(self, serializer):
        self._check_restaurant_owner(serializer.validated_data['restaurant'])
        serializer.save()

    def perform_update(self, serializer):
        new_restaurant = serializer.validated_data.get('restaurant')
        if new_restaurant is not None:
            self._check_restaurant_owner(new_restaurant)
        serializer.save()


class ProductCategoryViewSet(_RestaurantScopedWriteMixin, viewsets.ModelViewSet):
    """CRUD viewset for restaurant product categories (public read, owner/admin write)."""

    queryset = (
        ProductCategory.objects.filter(is_deleted=False, restaurant__is_deleted=False)
        .select_related('restaurant')
        .order_by('id')
    )
    serializer_class = ProductCategorySerializer
    permission_classes = [IsAdminOrRestaurantOwner]
    filterset_fields = ('restaurant',)
    search_fields = ('name',)
    ordering_fields = ('id', 'name', 'created_at')

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.save(update_fields=['is_deleted', 'deleted_at'])


class ProductViewSet(_RestaurantScopedWriteMixin, viewsets.ModelViewSet):
    """CRUD viewset for products (public read, owner/admin write)."""

    queryset = (
        Product.objects.filter(is_deleted=False, restaurant__is_deleted=False)
        .select_related('restaurant', 'category')
        .order_by('-created_at', 'id')
    )
    serializer_class = ProductSerializer
    permission_classes = [IsAdminOrRestaurantOwner]
    filterset_class = ProductFilter
    search_fields = ('name', 'description')
    ordering_fields = ('id', 'price', 'name', 'created_at')

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.is_available = False
        instance.save(update_fields=['is_deleted', 'deleted_at', 'is_available'])
