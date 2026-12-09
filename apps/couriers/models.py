from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.base.models import BaseModel
from apps.delivery.models import Order


class Courier(BaseModel):
    """Courier profile with live availability and GPS coordinates."""

    class VehicleType(models.TextChoices):
        FOOT = 'foot', 'Piyoda'
        BICYCLE = 'bicycle', 'Velosiped'
        SCOOTER = 'scooter', 'Skuter'
        CAR = 'car', 'Avtomobil'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='courier_profile',
    )
    phone_number = models.CharField(max_length=20)
    vehicle_type = models.CharField(
        max_length=20,
        choices=VehicleType.choices,
        default=VehicleType.SCOOTER,
    )
    is_approved = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)
    is_busy = models.BooleanField(default=False)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    location_updated_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Courier: {self.user.first_name} {self.user.last_name} ({self.phone_number})"

    class Meta:
        verbose_name = 'Courier'
        verbose_name_plural = 'Couriers'
        indexes = [
            models.Index(
                fields=['is_approved', 'is_available', 'is_busy'],
                name='couriers_avail_idx',
            ),
        ]


class DeliveryAssignment(BaseModel):
    """Tracks reservation and two-stage delivery (to restaurant -> to customer) for an order."""

    class Stage(models.TextChoices):
        RESERVED = 'reserved', 'Kuryerga bron qilingan (restoranga borish)'
        PICKED_UP = 'picked_up', 'Zakaz olindi (mijozga borish)'
        DELIVERED = 'delivered', 'Yetkazib berildi'
        REJECTED = 'rejected', 'Rad etilgan'
        CANCELLED = 'cancelled', 'Bekor qilingan'

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='assignments',
    )
    courier = models.ForeignKey(
        Courier,
        on_delete=models.CASCADE,
        related_name='deliveries',
    )
    stage = models.CharField(
        max_length=20,
        choices=Stage.choices,
        default=Stage.RESERVED,
    )
    distance_km = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        blank=True,
        null=True,
    )
    reserved_at = models.DateTimeField(auto_now_add=True)
    picked_up_at = models.DateTimeField(blank=True, null=True)
    delivered_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Order #{self.order_id} -> {self.courier.user.email} ({self.stage})"

    class Meta:
        verbose_name = 'Delivery Assignment'
        verbose_name_plural = 'Delivery Assignments'
        ordering = ('-created_at', '-id')
        indexes = [
            models.Index(fields=['order', 'stage'], name='couriers_da_ord_stg_idx'),
            models.Index(fields=['courier', 'stage'], name='couriers_da_cour_stg_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['order'],
                condition=Q(stage__in=('reserved', 'picked_up')),
                name='unique_active_assignment_per_order',
            ),
            models.UniqueConstraint(
                fields=['courier'],
                condition=Q(stage__in=('reserved', 'picked_up')),
                name='unique_active_assignment_per_courier',
            ),
        ]
