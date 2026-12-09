from django.contrib import admin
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
        'open_time',
        'close_time',
        'phone_number',
        'created_at',
    )
    list_filter = ('category', 'is_open')
    search_fields = ('name', 'address', 'phone_number', 'owner__email')
