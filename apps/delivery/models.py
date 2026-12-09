import uuid
from django.conf import settings
from django.db import models

from apps.base.models import BaseModel
from apps.prodacts.models import Product
from apps.restaurants.models import Restaurant


class Order(BaseModel):
    """Customer delivery order placed at a single restaurant."""

    class Status(models.TextChoices):
        AWAITING_PAYMENT = 'awaiting_payment', "To'lov kutilmoqda"
        PENDING = 'pending', 'Kutilmoqda'
        CONFIRMED = 'confirmed', 'Tasdiqlangan'
        PREPARING = 'preparing', 'Tayyorlanmoqda'
        ON_THE_WAY = 'on_the_way', "Yo'lda"
        DELIVERED = 'delivered', 'Yetkazib berildi'
        CANCELLED = 'cancelled', 'Bekor qilindi'

    class PaymentStatus(models.TextChoices):
        UNPAID = 'unpaid', "To'lanmagan"
        PAID = 'paid', "To'langan"
        REFUNDED = 'refunded', "Qaytarilgan"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='orders',
    )
    restaurant = models.ForeignKey(
        Restaurant,
        on_delete=models.PROTECT,
        related_name='orders',
    )
    address = models.CharField(max_length=255)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, blank=True, null=True)
    phone_number = models.CharField(max_length=20)
    note = models.TextField(blank=True, null=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.AWAITING_PAYMENT,
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )
    subtotal_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )
    delivery_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
    )
    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )

    def __str__(self):
        return f"Order #{self.pk} - {self.user.email} ({self.status})"

    class Meta:
        verbose_name = 'Order'
        verbose_name_plural = 'Orders'
        ordering = ('-created_at', '-id')
        indexes = [
            models.Index(
                fields=['user', '-created_at'],
                name='delivery_ord_user_crt_idx',
            ),
            models.Index(
                fields=['restaurant', 'payment_status', 'status'],
                name='delivery_ord_rest_pay_st_idx',
            ),
        ]


class OrderItem(BaseModel):
    """Single product line item within an Order."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items',
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='order_items',
    )
    quantity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    @property
    def subtotal(self):
        return self.price * self.quantity

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"

    class Meta:
        verbose_name = 'Order Item'
        verbose_name_plural = 'Order Items'


class Payment(BaseModel):
    """Demo payment transaction linked to a delivery order."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Kutilmoqda'
        PAID = 'paid', "To'langan"
        REFUNDED = 'refunded', "Qaytarilgan"

    class CardBrand(models.TextChoices):
        VISA = 'visa', 'Visa'
        UZCARD = 'uzcard', 'Uzcard'
        HUMO = 'humo', 'Humo'
        OTHER = 'other', 'Boshqa karta'

    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name='payment',
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    card_brand = models.CharField(
        max_length=20,
        choices=CardBrand.choices,
        blank=True,
        null=True,
    )
    card_last4 = models.CharField(max_length=4, blank=True, null=True)
    paid_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"Payment #{self.pk} for Order #{self.order_id} ({self.status})"

    class Meta:
        verbose_name = 'Payment'
        verbose_name_plural = 'Payments'
        ordering = ('-created_at', '-id')
