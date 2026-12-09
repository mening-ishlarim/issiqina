from django.contrib import admin
from modeltranslation.admin import TranslationAdmin

from .models import Product, ProductCategory


@admin.register(ProductCategory)
class ProductCategoryAdmin(TranslationAdmin):
    list_display = ('id', 'name', 'restaurant', 'created_at')
    list_filter = ('restaurant',)
    search_fields = ('name',)


@admin.register(Product)
class ProductAdmin(TranslationAdmin):
    list_display = ('id', 'name', 'restaurant', 'category', 'price', 'is_available')
    list_filter = ('restaurant', 'category', 'is_available')
    search_fields = ('name', 'description')
