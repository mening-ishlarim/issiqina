from django.shortcuts import redirect
from django.urls import reverse
from rest_framework import exceptions, mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Order, Payment
from .serializers import (
    DemoPaymentSerializer,
    OrderCreateSerializer,
    OrderSerializer,
    PaymentSerializer,
)


class OrderViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Order placement, demo payment, and tracking endpoint for authenticated users."""

    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ('status', 'payment_status', 'restaurant')
    ordering_fields = ('id', 'total_price', 'created_at')

    def get_serializer_class(self):
        if self.action == 'create':
            return OrderCreateSerializer
        if self.action == 'pay':
            return DemoPaymentSerializer
        return OrderSerializer

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return Order.objects.none()

        queryset = Order.objects.select_related(
            'user',
            'restaurant',
            'payment',
        ).prefetch_related(
            'items__product',
            'assignments__courier__user',
        )
        if not user.is_staff:
            queryset = queryset.filter(user=user)
        return queryset

    def handle_exception(self, exc):
        if isinstance(
            exc,
            (exceptions.NotAuthenticated, exceptions.AuthenticationFailed),
        ):
            register_url = reverse('accunts:register')
            renderer = getattr(self.request, 'accepted_renderer', None)
            if renderer and renderer.format in ('api', 'html'):
                return redirect(register_url)
            return Response(
                {
                    'detail': "Buyurtma berish uchun avval ro'yxatdan o'ting yoki tizimga kiring.",
                    'register_url': register_url,
                    'login_url': reverse('accunts:login'),
                },
                status=status.HTTP_401_UNAUTHORIZED,
                headers={'Location': register_url},
            )
        return super().handle_exception(exc)

    @action(detail=True, methods=['get', 'post'], url_path='pay')
    def pay(self, request, pk=None):
        """Return payment details for frontend (GET) or process demo card payment (POST)."""
        order = self.get_object()
        payment = getattr(order, 'payment', None)
        if not payment:
            payment = Payment.objects.create(
                order=order,
                amount=order.total_price,
                status=Payment.Status.PENDING,
            )

        if request.method == 'GET':
            return Response(
                {
                    'order_id': order.id,
                    'restaurant_name': order.restaurant.name,
                    'payment': PaymentSerializer(payment).data,
                    'rules': {
                        'visa_prefix': '4',
                        'visa_requires_cvv': True,
                        'other_requires_cvv': False,
                    },
                },
                status=status.HTTP_200_OK,
            )

        serializer = DemoPaymentSerializer(
            data=request.data,
            context={'request': request, 'payment': payment},
        )
        serializer.is_valid(raise_exception=True)
        paid_payment, updated_order = serializer.save()
        return Response(
            {
                'detail': "To'lov muvaffaqiyatli amalga oshirildi. Buyurtma restoranga yuborildi.",
                'payment': PaymentSerializer(paid_payment).data,
                'order': OrderSerializer(updated_order, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        """Cancel an unpaid or pending order belonging to the authenticated user."""
        order = self.get_object()
        if order.status not in (Order.Status.AWAITING_PAYMENT, Order.Status.PENDING):
            return Response(
                {'detail': "Faqat kutilayotgan buyurtmani bekor qilish mumkin."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        order.status = Order.Status.CANCELLED
        order.save(update_fields=['status'])

        from apps.couriers.services import release_order_assignment

        release_order_assignment(order)
        return Response(OrderSerializer(order, context={'request': request}).data)
