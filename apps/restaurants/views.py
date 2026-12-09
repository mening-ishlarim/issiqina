from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.base.permissions import (
    IsAdminOrReadOnly,
    IsAdminOrRestaurantOwner,
    IsApprovedRestaurantOwner,
)
from apps.delivery.models import Order
from apps.delivery.realtime import notify_order_update
from apps.delivery.serializers import OrderSerializer
from apps.prodacts.serializers import ProductSerializer
from .models import Category, Restaurant
from .serializers import CategorySerializer, RestaurantSerializer


class CategoryViewSet(viewsets.ModelViewSet):
    """CRUD viewset for restaurant categories (public read, admin write)."""

    queryset = Category.objects.all().order_by('id')
    serializer_class = CategorySerializer
    permission_classes = [IsAdminOrReadOnly]
    search_fields = ('name', 'description')
    ordering_fields = ('id', 'name', 'created_at')


class RestaurantViewSet(viewsets.ModelViewSet):
    """CRUD viewset for restaurants (public read, owner/admin write)."""

    queryset = (
        Restaurant.objects.filter(is_deleted=False)
        .select_related('category')
        .order_by('-created_at', 'id')
    )
    serializer_class = RestaurantSerializer
    permission_classes = [IsAdminOrRestaurantOwner]
    filterset_fields = ('category', 'is_open')
    search_fields = ('name', 'description', 'address')
    ordering_fields = ('id', 'name', 'created_at')

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @transaction.atomic
    def perform_destroy(self, instance):
        locked = Restaurant.objects.select_for_update().get(pk=instance.pk)
        if locked.has_active_orders():
            raise ValidationError(
                {'detail': "Faol buyurtmalari bor restoranni o'chirib bo'lmaydi."}
            )
        locked.soft_delete()

    def _ensure_restaurant_manager(self, request, restaurant):
        if not (
            request.user.is_staff
            or (
                getattr(request.user, 'is_restaurant_owner', False)
                and restaurant.owner_id == request.user.id
            )
        ):
            raise PermissionDenied(
                "Siz ushbu restoran buyurtmalarini boshqarish huquqiga ega emassiz."
            )

    def _paginated_response(self, queryset, serializer_cls, request):
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = serializer_cls(page, many=True, context={'request': request})
            return self.get_paginated_response(serializer.data)
        serializer = serializer_cls(queryset, many=True, context={'request': request})
        return Response(serializer.data)

    @action(
        detail=False,
        methods=['get'],
        url_path='mine',
        permission_classes=[IsApprovedRestaurantOwner],
    )
    def mine(self, request):
        """Return paginated restaurants owned by the authenticated user."""
        owned = self.filter_queryset(self.get_queryset().filter(owner=request.user))
        return self._paginated_response(owned, RestaurantSerializer, request)

    @action(detail=True, methods=['get'], url_path='products')
    def products(self, request, pk=None):
        """Return paginated products belonging to this restaurant."""
        restaurant = self.get_object()
        products = (
            restaurant.products.filter(is_deleted=False)
            .select_related('restaurant', 'category')
            .order_by('-created_at', 'id')
        )
        return self._paginated_response(products, ProductSerializer, request)

    @action(
        detail=True,
        methods=['get'],
        url_path='orders',
        permission_classes=[permissions.IsAuthenticated],
    )
    def orders(self, request, pk=None):
        """Return paginated paid/refunded orders received by this restaurant (owner or admin only)."""
        restaurant = self.get_object()
        self._ensure_restaurant_manager(request, restaurant)
        paid_orders = (
            restaurant.orders.filter(
                payment_status__in=(
                    Order.PaymentStatus.PAID,
                    Order.PaymentStatus.REFUNDED,
                )
            )
            .select_related('user', 'restaurant', 'payment')
            .prefetch_related('items__product', 'assignments__courier__user')
        )
        return self._paginated_response(paid_orders, OrderSerializer, request)

    @transaction.atomic
    def _transition_order(self, request, restaurant, order_id, from_status, to_status):
        self._ensure_restaurant_manager(request, restaurant)
        order = get_object_or_404(
            Order.objects.select_for_update(),
            pk=order_id,
            restaurant=restaurant,
            payment_status=Order.PaymentStatus.PAID,
        )
        if order.status != from_status:
            return Response(
                {'detail': f"Buyurtma hozir '{order.status}' holatida."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        order.status = to_status
        order.save(update_fields=['status'])

        oid = order.id
        new_status = order.status
        transaction.on_commit(
            lambda: notify_order_update(
                oid,
                'order_status_updated',
                {'order_id': oid, 'status': new_status},
            )
        )
        return Response(OrderSerializer(order, context={'request': request}).data)

    @action(
        detail=True,
        methods=['post'],
        url_path=r'orders/(?P<order_id>\d+)/confirm',
        permission_classes=[permissions.IsAuthenticated],
    )
    def confirm_order(self, request, pk=None, order_id=None):
        """Confirm a pending paid order at the restaurant."""
        restaurant = self.get_object()
        return self._transition_order(
            request,
            restaurant,
            order_id,
            Order.Status.PENDING,
            Order.Status.CONFIRMED,
        )

    @action(
        detail=True,
        methods=['post'],
        url_path=r'orders/(?P<order_id>\d+)/preparing',
        permission_classes=[permissions.IsAuthenticated],
    )
    def preparing_order(self, request, pk=None, order_id=None):
        """Mark a confirmed order as preparing at the restaurant."""
        restaurant = self.get_object()
        return self._transition_order(
            request,
            restaurant,
            order_id,
            Order.Status.CONFIRMED,
            Order.Status.PREPARING,
        )
