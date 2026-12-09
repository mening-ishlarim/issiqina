from modeltranslation.translator import TranslationOptions, register

from .models import Category, Restaurant


@register(Category)
class CategoryTranslationOptions(TranslationOptions):
    fields = ('name', 'description')


@register(Restaurant)
class RestaurantTranslationOptions(TranslationOptions):
    fields = ('name', 'description', 'address')
