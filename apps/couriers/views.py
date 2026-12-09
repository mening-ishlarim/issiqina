from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.delivery.models import Order
from apps.delivery.realtime import disconnect_order_courier, notify_order_update
from .models import Courier, DeliveryAssignment
from .serializers import (
    CourierLocationSerializer,
    CourierRegisterSerializer,
    CourierSerializer,
    DeliveryAssignmentSerializer,
)
from .services import (
    ACTIVE_STAGES,
    assign_nearest_courier,
    assign_waiting_order_to_courier,
)


def _get_courier_or_404(user):
    courier = Courier.objects.select_related('user').filter(user=user).first()
    if not courier:
        raise NotFound("Siz kuryer sifatida ro'yxatdan o'tmagansiz.")
    return courier


class IsApprovedCourier(permissions.BasePermission):
    """Allow access only to couriers approved by an admin."""

    message = "Kuryerlik arizangiz hali admin tomonidan tasdiqlanmagan."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        courier = getattr(request, '_courier_profile', None)
        if courier is None:
            courier = _get_courier_or_404(request.user)
            request._courier_profile = courier
        return courier.is_approved


class CourierRegisterView(generics.CreateAPIView):
    """Register the authenticated user as a courier."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = CourierRegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        courier = serializer.save()
        return Response(
            CourierSerializer(courier).data,
            status=status.HTTP_201_CREATED,
        )


class CourierProfileView(generics.RetrieveUpdateAPIView):
    """Retrieve or update the authenticated courier's profile and availability."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = CourierSerializer

    def get_object(self):
        return _get_courier_or_404(self.request.user)

    def perform_update(self, serializer):
        courier = serializer.save()
        if courier.is_approved and courier.is_available and not courier.is_busy:
            assign_waiting_order_to_courier(courier)


class CourierLocationUpdateView(APIView):
    """Update the authenticated courier's live GPS coordinates."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = CourierLocationSerializer

    @transaction.atomic
    def post(self, request):
        courier = _get_courier_or_404(request.user)
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        courier.latitude = serializer.validated_data['latitude']
        courier.longitude = serializer.validated_data['longitude']
        courier.location_updated_at = timezone.now()
        courier.save(update_fields=['latitude', 'longitude', 'location_updated_at'])

        active = (
            DeliveryAssignment.objects.filter(courier=courier, stage__in=ACTIVE_STAGES)
            .first()
        )
        if active:
            order_id = active.order_id
            courier_id = courier.id
            lat_str = str(courier.latitude)
            lon_str = str(courier.longitude)
            transaction.on_commit(
                lambda: notify_order_update(
                    order_id,
                    'courier_location_updated',
                    {
                        'order_id': order_id,
                        'courier_id': courier_id,
                        'latitude': lat_str,
                        'longitude': lon_str,
                    },
                )
            )
        elif courier.is_approved and courier.is_available and not courier.is_busy:
            assign_waiting_order_to_courier(courier)

        return Response(CourierSerializer(courier).data, status=status.HTTP_200_OK)


class CourierDeliveryViewSet(viewsets.ReadOnlyModelViewSet):
    """Courier delivery workflow: view reserved orders, claim waiting orders, pickup, complete, or reject."""

    permission_classes = [permissions.IsAuthenticated, IsApprovedCourier]
    serializer_class = DeliveryAssignmentSerializer
    filterset_fields = ('stage',)

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return DeliveryAssignment.objects.none()
        return DeliveryAssignment.objects.filter(courier__user=user).select_related(
            'order',
            'order__restaurant',
            'order__user',
            'courier',
        )

    def _lock_order_assignment_courier(self, pk):
        """Acquire row locks in strict global order: Order -> DeliveryAssignment -> Courier."""
        ref = get_object_or_404(
            DeliveryAssignment.objects.filter(courier__user=self.request.user)
            .values('pk', 'order_id', 'courier_id'),
            pk=pk,
        )
        locked_order = Order.objects.select_for_update().get(pk=ref['order_id'])
        assignment = (
            DeliveryAssignment.objects.select_for_update()
            .filter(pk=ref['pk'], courier_id=ref['courier_id'])
            .first()
        )
        if assignment is None:
            raise NotFound("Buyurtma topilmadi.")
        locked_courier = Courier.objects.select_for_update().get(pk=ref['courier_id'])
        assignment.order = locked_order
        assignment.courier = locked_courier
        return assignment

    @action(detail=False, methods=['get'], url_path='active')
    def active(self, request):
        """Return the courier's currently active reserved or picked-up delivery."""
        assignment = self.get_queryset().filter(stage__in=ACTIVE_STAGES).first()
        if not assignment:
            return Response(
                {'detail': "Hozircha faol buyurtma yo'q.", 'delivery': None},
                status=status.HTTP_200_OK,
            )
        return Response(self.get_serializer(assignment).data)

    @action(detail=False, methods=['post'], url_path='claim-nearest')
    def claim_nearest(self, request):
        """Claim the nearest waiting paid order if this courier is currently free."""
        courier = _get_courier_or_404(request.user)
        if courier.is_busy:
            return Response(
                {'detail': "Sizda allaqachon faol buyurtma bor."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        assignment = assign_waiting_order_to_courier(courier)
        if not assignment:
            return Response(
                {'detail': "Hozircha kutayotgan buyurtmalar yo'q.", 'delivery': None},
                status=status.HTTP_200_OK,
            )
        return Response(self.get_serializer(assignment).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='picked-up')
    @transaction.atomic
    def picked_up(self, request, pk=None):
        """Courier confirms 'zakazni oldim' at the restaurant; destination switches to customer."""
        assignment = self._lock_order_assignment_courier(pk)
        if assignment.stage != DeliveryAssignment.Stage.RESERVED:
            return Response(
                {'detail': "Faqat bron qilingan buyurtmani olish mumkin."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if assignment.order.status != Order.Status.PREPARING:
            return Response(
                {
                    'detail': (
                        "Buyurtmani faqat restoran tayyorlashni boshlagandan "
                        "('preparing') keyin olish mumkin."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        assignment.stage = DeliveryAssignment.Stage.PICKED_UP
        assignment.picked_up_at = timezone.now()
        assignment.save(update_fields=['stage', 'picked_up_at'])

        assignment.order.status = Order.Status.ON_THE_WAY
        assignment.order.save(update_fields=['status'])

        order_id = assignment.order_id
        order_status = assignment.order.status
        stage = assignment.stage
        transaction.on_commit(
            lambda: notify_order_update(
                order_id,
                'order_status_updated',
                {
                    'order_id': order_id,
                    'status': order_status,
                    'assignment_stage': stage,
                },
            )
        )
        return Response(self.get_serializer(self.get_queryset().get(pk=assignment.pk)).data)

    @action(detail=True, methods=['post'], url_path='delivered')
    @transaction.atomic
    def delivered(self, request, pk=None):
        """Courier confirms delivery to customer and becomes available for waiting orders."""
        assignment = self._lock_order_assignment_courier(pk)
        if assignment.stage != DeliveryAssignment.Stage.PICKED_UP:
            return Response(
                {'detail': "Avval restorandan buyurtmani oling ('picked-up')."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        assignment.stage = DeliveryAssignment.Stage.DELIVERED
        assignment.delivered_at = timezone.now()
        assignment.save(update_fields=['stage', 'delivered_at'])

        assignment.order.status = Order.Status.DELIVERED
        assignment.order.save(update_fields=['status'])

        assignment.courier.is_busy = False
        assignment.courier.save(update_fields=['is_busy'])

        order_id = assignment.order_id
        order_status = assignment.order.status
        stage = assignment.stage
        transaction.on_commit(
            lambda: notify_order_update(
                order_id,
                'order_status_updated',
                {
                    'order_id': order_id,
                    'status': order_status,
                    'assignment_stage': stage,
                },
            )
        )
        assign_waiting_order_to_courier(assignment.courier)
        return Response(self.get_serializer(self.get_queryset().get(pk=assignment.pk)).data)

    @action(detail=True, methods=['post'], url_path='reject')
    @transaction.atomic
    def reject(self, request, pk=None):
        """Reject a reserved order before pickup and re-reserve to the next nearest courier."""
        assignment = self._lock_order_assignment_courier(pk)
        if assignment.stage != DeliveryAssignment.Stage.RESERVED:
            return Response(
                {'detail': "Faqat bron qilingan buyurtmani rad etish mumkin."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        assignment.stage = DeliveryAssignment.Stage.REJECTED
        assignment.save(update_fields=['stage'])

        assignment.courier.is_busy = False
        assignment.courier.save(update_fields=['is_busy'])

        rejected_order_id = assignment.order_id
        rejected_courier_id = assignment.courier_id
        transaction.on_commit(
            lambda: disconnect_order_courier(rejected_order_id, rejected_courier_id)
        )

        excluded_ids = list(
            DeliveryAssignment.objects.filter(
                order=assignment.order,
                stage=DeliveryAssignment.Stage.REJECTED,
            ).values_list('courier_id', flat=True)
        )
        reassigned = assign_nearest_courier(
            assignment.order,
            exclude_courier_ids=excluded_ids,
        )
        if reassigned:
            order_id = assignment.order_id
            order_status = assignment.order.status
            courier_id = reassigned.courier_id
            stage = reassigned.stage
            transaction.on_commit(
                lambda: notify_order_update(
                    order_id,
                    'order_status_updated',
                    {
                        'order_id': order_id,
                        'status': order_status,
                        'courier_id': courier_id,
                        'assignment_stage': stage,
                    },
                )
            )
        return Response(
            {
                'detail': "Buyurtma rad etildi.",
                'reassigned': reassigned is not None,
            },
            status=status.HTTP_200_OK,
        )
