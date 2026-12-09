from django.contrib import admin

from .models import Order, OrderItem, Payment


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('price',)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'user',
        'restaurant',
        'status',
        'payment_status',
        'total_price',
        'created_at',
    )
    list_filter = ('status', 'payment_status', 'restaurant')
    search_fields = ('user__email', 'address', 'phone_number')
    inlines = (OrderItemInline,)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'order',
        'amount',
        'status',
        'card_brand',
        'card_last4',
        'paid_at',
    )
    list_filter = ('status', 'card_brand')
    search_fields = ('order__id', 'order__user__email', 'card_last4')
    readonly_fields = ('token', 'paid_at', 'created_at')
