from django.contrib import admin

from .models import Courier, DeliveryAssignment


@admin.action(description="Tanlangan kuryerlarni tasdiqlash (is_approved=True)")
def approve_couriers(modeladmin, request, queryset):
    queryset.update(is_approved=True)


@admin.action(description="Tanlangan kuryerlar tasdig'ini bekor qilish")
def disapprove_couriers(modeladmin, request, queryset):
    queryset.update(is_approved=False)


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
