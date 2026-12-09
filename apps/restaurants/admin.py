from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from modeltranslation.admin import TranslationAdmin

from .models import Category, Restaurant


@admin.register(Category)
class CategoryAdmin(TranslationAdmin):
    list_display = ('id', 'name', 'created_at')
    search_fields = ('name',)


@admin.register(Restaurant)
class RestaurantAdmin(TranslationAdmin):
    list_display = (
        'id',
        'name',
        'owner',
        'category',
        'is_open',
        'is_deleted',
        'open_time',
        'close_time',
        'phone_number',
        'created_at',
    )
    list_filter = ('category', 'is_open', 'is_deleted')
    search_fields = ('name', 'address', 'phone_number', 'owner__email')

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.has_active_orders():
            return False
        return super().has_delete_permission(request, obj)

    @transaction.atomic
    def delete_model(self, request, obj):
        locked = Restaurant.objects.select_for_update().get(pk=obj.pk)
        if locked.has_active_orders():
            raise PermissionDenied("Faol buyurtmalari bor restoranni o'chirib bo'lmaydi.")
        locked.soft_delete()

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        locked_qs = list(queryset.select_for_update())
        for obj in locked_qs:
            if obj.has_active_orders():
                raise PermissionDenied("Faol buyurtmalari bor restoranlarni o'chirib bo'lmaydi.")
        for obj in locked_qs:
            obj.soft_delete()
