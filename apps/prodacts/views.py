from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from apps.base.permissions import IsAdminOrRestaurantOwner
from .filters import ProductFilter
from .models import Product, ProductCategory
from .serializers import ProductCategorySerializer, ProductSerializer


class _RestaurantScopedWriteMixin:
    """Ensure only the restaurant owner or staff can create or move categories/products."""

    def _check_restaurant_owner(self, restaurant):
        user = self.request.user
        if not (user.is_staff or restaurant.owner_id == user.id):
            raise PermissionDenied(
                "Siz faqat o'zingizga tegishli restoran uchun mahsulot yoki kategoriya boshqara olasiz."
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

    queryset = ProductCategory.objects.select_related('restaurant').order_by('id')
    serializer_class = ProductCategorySerializer
    permission_classes = [IsAdminOrRestaurantOwner]
    filterset_fields = ('restaurant',)
    search_fields = ('name',)
    ordering_fields = ('id', 'name', 'created_at')


class ProductViewSet(_RestaurantScopedWriteMixin, viewsets.ModelViewSet):
    """CRUD viewset for products (public read, owner/admin write)."""

    queryset = Product.objects.select_related('restaurant', 'category').order_by(
        '-created_at', 'id'
    )
    serializer_class = ProductSerializer
    permission_classes = [IsAdminOrRestaurantOwner]
    filterset_class = ProductFilter
    search_fields = ('name', 'description')
    ordering_fields = ('id', 'price', 'name', 'created_at')
