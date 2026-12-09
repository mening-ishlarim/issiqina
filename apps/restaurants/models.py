from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.base.models import BaseModel


class Category(BaseModel):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Categories"
        verbose_name = "Category"


class Restaurant(BaseModel):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='restaurants',
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    logo = models.ImageField(upload_to='restaurant_logos/', blank=True, null=True)
    address = models.CharField(max_length=255)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    phone_number = models.CharField(max_length=20)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='restaurants',
    )
    is_open = models.BooleanField(default=True)
    open_time = models.TimeField(blank=True, null=True)
    close_time = models.TimeField(blank=True, null=True)
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(blank=True, null=True)

    ACTIVE_ORDER_STATUSES = ('pending', 'confirmed', 'preparing', 'on_the_way')

    def has_active_orders(self):
        return self.orders.filter(status__in=self.ACTIVE_ORDER_STATUSES).exists()

    def soft_delete(self):
        """Soft-delete restaurant along with its products and categories."""
        now = timezone.now()
        self.is_deleted = True
        self.deleted_at = now
        self.is_open = False
        self.save(update_fields=['is_deleted', 'deleted_at', 'is_open'])
        self.products.filter(is_deleted=False).update(
            is_deleted=True,
            deleted_at=now,
            is_available=False,
        )
        self.product_categories.filter(is_deleted=False).update(
            is_deleted=True,
            deleted_at=now,
        )

    @property
    def is_currently_open(self):
        if not self.is_open:
            return False
        if self.open_time and self.close_time:
            now = timezone.localtime().time()
            if self.open_time <= self.close_time:
                return self.open_time <= now <= self.close_time
            return now >= self.open_time or now <= self.close_time
        return True

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Restaurants"
        verbose_name = "Restaurant"
