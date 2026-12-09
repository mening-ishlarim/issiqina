from decimal import Decimal
import math
from django.db import transaction

from .models import Courier, DeliveryAssignment

EARTH_RADIUS_KM = 6371.0
ACTIVE_STAGES = (
    DeliveryAssignment.Stage.RESERVED,
    DeliveryAssignment.Stage.PICKED_UP,
)


def haversine_km(lat1, lon1, lat2, lon2):
    """Compute great-circle distance in kilometers between two WGS84 points."""
    if None in (lat1, lon1, lat2, lon2):
        return None
    phi1, lam1, phi2, lam2 = map(
        math.radians,
        (float(lat1), float(lon1), float(lat2), float(lon2)),
    )
    dphi = phi2 - phi1
    dlam = lam2 - lam1
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    )
    return round(2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a)), 2)


def build_map_urls(origin_lat, origin_lon, dest_lat, dest_lon):
    """Build ready-to-open Yandex Maps and Google Maps navigation URLs."""
    if dest_lat is None or dest_lon is None:
        return None, None
    if origin_lat is not None and origin_lon is not None:
        yandex_url = (
            f"https://yandex.uz/maps/?rtext={origin_lat},{origin_lon}"
            f"~{dest_lat},{dest_lon}&rtt=auto"
        )
        google_url = (
            f"https://www.google.com/maps/dir/?api=1&origin={origin_lat},{origin_lon}"
            f"&destination={dest_lat},{dest_lon}"
        )
        return yandex_url, google_url
    yandex_url = f"https://yandex.uz/maps/?pt={dest_lon},{dest_lat}&z=16&l=map"
    google_url = (
        f"https://www.google.com/maps/search/?api=1&query={dest_lat},{dest_lon}"
    )
    return yandex_url, google_url


def _order_reference_coords(order):
    """Select the restaurant's coordinates first because couriers travel to the restaurant."""
    if order.restaurant.latitude is not None and order.restaurant.longitude is not None:
        return order.restaurant.latitude, order.restaurant.longitude
    return order.latitude, order.longitude


@transaction.atomic
def assign_nearest_courier(order, exclude_courier_ids=None):
    """Lock the order and reserve it for the nearest approved, available, free courier."""
    from apps.delivery.models import Order

    locked_order = (
        Order.objects.select_for_update(of=('self',))
        .select_related('restaurant')
        .get(pk=order.pk)
    )
    existing = DeliveryAssignment.objects.filter(
        order=locked_order,
        stage__in=ACTIVE_STAGES,
    ).first()
    if existing:
        return existing

    candidates = (
        Courier.objects.select_for_update(skip_locked=True)
        .filter(
            is_approved=True,
            is_available=True,
            is_busy=False,
            user__is_active=True,
        )
        .exclude(user_id=locked_order.user_id)
    )
    if exclude_courier_ids:
        candidates = candidates.exclude(id__in=exclude_courier_ids)

    candidates = list(candidates)
    if not candidates:
        return None

    ref_lat, ref_lon = _order_reference_coords(locked_order)

    chosen = None
    chosen_distance = None

    if ref_lat is not None and ref_lon is not None:
        with_coords = [
            (
                haversine_km(c.latitude, c.longitude, ref_lat, ref_lon),
                c,
            )
            for c in candidates
            if c.latitude is not None and c.longitude is not None
        ]
        if with_coords:
            with_coords.sort(key=lambda item: item[0])
            chosen_distance, chosen = with_coords[0]

    if chosen is None:
        chosen = candidates[0]

    chosen.is_busy = True
    chosen.save(update_fields=['is_busy'])

    return DeliveryAssignment.objects.create(
        order=locked_order,
        courier=chosen,
        stage=DeliveryAssignment.Stage.RESERVED,
        distance_km=(
            Decimal(str(chosen_distance)) if chosen_distance is not None else None
        ),
    )


@transaction.atomic
def assign_waiting_order_to_courier(courier):
    """Lock eligible waiting orders and assign the nearest one to a newly free courier."""
    from apps.delivery.models import Order
    from apps.delivery.realtime import notify_order_update

    locked_courier = Courier.objects.select_for_update().filter(pk=courier.pk).first()
    if (
        not locked_courier
        or not locked_courier.is_approved
        or not locked_courier.is_available
        or locked_courier.is_busy
    ):
        return None

    waiting_orders = list(
        Order.objects.select_for_update(of=('self',), skip_locked=True)
        .select_related('restaurant')
        .filter(
            payment_status=Order.PaymentStatus.PAID,
            status__in=(
                Order.Status.PENDING,
                Order.Status.CONFIRMED,
                Order.Status.PREPARING,
            ),
        )
        .exclude(user_id=locked_courier.user_id)
        .exclude(assignments__stage__in=ACTIVE_STAGES)
        .exclude(
            assignments__courier=locked_courier,
            assignments__stage=DeliveryAssignment.Stage.REJECTED,
        )
        .order_by('created_at', 'id')
    )
    if not waiting_orders:
        return None

    taken_order_ids = set(
        DeliveryAssignment.objects.filter(
            order_id__in=[o.id for o in waiting_orders],
            stage__in=ACTIVE_STAGES,
        ).values_list('order_id', flat=True)
    )
    waiting_orders = [o for o in waiting_orders if o.id not in taken_order_ids]
    if not waiting_orders:
        return None

    chosen_order = waiting_orders[0]
    chosen_distance = None
    if locked_courier.latitude is not None and locked_courier.longitude is not None:
        scored = []
        for ord_obj in waiting_orders:
            ref_lat, ref_lon = _order_reference_coords(ord_obj)
            dist = haversine_km(
                locked_courier.latitude,
                locked_courier.longitude,
                ref_lat,
                ref_lon,
            )
            if dist is not None:
                scored.append((dist, ord_obj))
        if scored:
            scored.sort(key=lambda item: item[0])
            chosen_distance, chosen_order = scored[0]

    locked_courier.is_busy = True
    locked_courier.save(update_fields=['is_busy'])

    assignment = DeliveryAssignment.objects.create(
        order=chosen_order,
        courier=locked_courier,
        stage=DeliveryAssignment.Stage.RESERVED,
        distance_km=(
            Decimal(str(chosen_distance)) if chosen_distance is not None else None
        ),
    )

    order_id = chosen_order.id
    order_status = chosen_order.status
    courier_id = locked_courier.id
    stage = assignment.stage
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
    return assignment


@transaction.atomic
def release_order_assignment(order):
    """Cancel any reserved assignment when an order is cancelled and free the courier."""
    from apps.delivery.realtime import disconnect_order_courier

    active = (
        DeliveryAssignment.objects.select_for_update()
        .filter(order=order, stage=DeliveryAssignment.Stage.RESERVED)
        .first()
    )
    if not active:
        return None
    courier = Courier.objects.select_for_update().get(pk=active.courier_id)
    active.stage = DeliveryAssignment.Stage.CANCELLED
    active.save(update_fields=['stage'])
    courier.is_busy = False
    courier.save(update_fields=['is_busy'])

    order_id = active.order_id
    courier_id = courier.id
    transaction.on_commit(lambda: disconnect_order_courier(order_id, courier_id))
    return active
