from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from rest_framework import exceptions, mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .models import Order, Payment
from .realtime import notify_order_update, notify_restaurant_order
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
        if isinstance(exc, exceptions.NotAuthenticated):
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
        if isinstance(exc, exceptions.AuthenticationFailed):
            return Response(
                {'detail': "Token yaroqsiz yoki muddati tugagan."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return super().handle_exception(exc)

    @action(detail=True, methods=['get', 'post'], url_path='pay')
    @transaction.atomic
    def pay(self, request, pk=None):
        """Return payment details for frontend (GET) or process demo card payment (POST)."""
        qs = Order.objects.select_for_update()
        if not request.user.is_staff:
            qs = qs.filter(user=request.user)
        order = get_object_or_404(qs, pk=pk)
        if order.user_id != request.user.id:
            raise PermissionDenied("Faqat buyurtma egasi to'lov qilishi mumkin.")

        payment, _ = Payment.objects.get_or_create(
            order=order,
            defaults={
                'amount': order.total_price,
                'status': Payment.Status.PENDING,
            },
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
                'order': OrderSerializer(
                    self.get_queryset().get(pk=updated_order.pk),
                    context={'request': request},
                ).data,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=['post'], url_path='cancel')
    @transaction.atomic
    def cancel(self, request, pk=None):
        """Atomically cancel an order (Order -> Assignment -> Courier), refund paid orders, notify restaurant."""
        qs = Order.objects.select_for_update()
        if not request.user.is_staff:
            qs = qs.filter(user=request.user)
        order = get_object_or_404(qs, pk=pk)
        if not (order.user_id == request.user.id or request.user.is_staff):
            raise PermissionDenied("Siz ushbu buyurtmani bekor qila olmaysiz.")

        allowed_statuses = (
            (
                Order.Status.AWAITING_PAYMENT,
                Order.Status.PENDING,
                Order.Status.CONFIRMED,
                Order.Status.PREPARING,
            )
            if request.user.is_staff
            else (
                Order.Status.AWAITING_PAYMENT,
                Order.Status.PENDING,
            )
        )
        if order.status not in allowed_statuses:
            return Response(
                {'detail': "Buyurtmani hozirgi holatda bekor qilib bo'lmaydi."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        was_paid = order.payment_status == Order.PaymentStatus.PAID
        order.status = Order.Status.CANCELLED
        update_fields = ['status']
        if was_paid:
            order.payment_status = Order.PaymentStatus.REFUNDED
            update_fields.append('payment_status')
        order.save(update_fields=update_fields)

        if was_paid:
            payment = Payment.objects.select_for_update().filter(order=order).first()
            if payment and payment.status == Payment.Status.PAID:
                payment.status = Payment.Status.REFUNDED
                payment.save(update_fields=['status'])

        from apps.couriers.services import release_order_assignment

        release_order_assignment(order)

        order_id = order.id
        restaurant_id = order.restaurant_id
        order_status = order.status
        payment_status = order.payment_status

        def _notify():
            notify_order_update(
                order_id,
                'order_status_updated',
                {
                    'order_id': order_id,
                    'status': order_status,
                    'payment_status': payment_status,
                },
            )
            if was_paid:
                notify_restaurant_order(
                    restaurant_id,
                    'order_cancelled',
                    {
                        'order_id': order_id,
                        'status': order_status,
                        'payment_status': payment_status,
                    },
                )

        transaction.on_commit(_notify)
        return Response(
            OrderSerializer(
                self.get_queryset().get(pk=order.pk),
                context={'request': request},
            ).data
        )
