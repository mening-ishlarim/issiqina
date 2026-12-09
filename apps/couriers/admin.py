from django.contrib import admin
from django.db import transaction

from apps.delivery.realtime import disconnect_courier
from .models import Courier, DeliveryAssignment


@admin.action(description="Tanlangan kuryerlarni tasdiqlash (is_approved=True)")
def approve_couriers(modeladmin, request, queryset):
    queryset.update(is_approved=True)


@admin.action(description="Tanlangan kuryerlar tasdig'ini bekor qilish")
def disapprove_couriers(modeladmin, request, queryset):
    courier_ids = list(queryset.values_list('id', flat=True))
    queryset.update(is_approved=False)
    for courier_id in courier_ids:
        transaction.on_commit(lambda cid=courier_id: disconnect_courier(cid))


@admin.register(Courier)
class CourierAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'user',
        'phone_number',
        'vehicle_type',
        'is_approved',
        'is_available',
        'is_busy',
        'latitude',
        'longitude',
    )
    list_filter = ('is_approved', 'vehicle_type', 'is_available', 'is_busy')
    list_editable = ('is_approved',)
    search_fields = ('user__email', 'user__first_name', 'phone_number')
    actions = (approve_couriers, disapprove_couriers)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not obj.is_approved:
            courier_id = obj.id
            transaction.on_commit(lambda cid=courier_id: disconnect_courier(cid))


@admin.register(DeliveryAssignment)
class DeliveryAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'order',
        'courier',
        'stage',
        'distance_km',
        'reserved_at',
        'picked_up_at',
        'delivered_at',
    )
    list_filter = ('stage',)
    search_fields = ('order__id', 'courier__user__email')
