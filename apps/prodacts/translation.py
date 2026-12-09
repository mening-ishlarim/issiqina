from modeltranslation.translator import TranslationOptions, register

from .models import Product, ProductCategory


@register(ProductCategory)
class ProductCategoryTranslationOptions(TranslationOptions):
    fields = ('name',)


@register(Product)
class ProductTranslationOptions(TranslationOptions):
    fields = ('name', 'description')
