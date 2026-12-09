import django_filters

from .models import Product


class ProductFilter(django_filters.FilterSet):
    """FilterSet for products supporting exact relations, availability, and price range."""

    class Meta:
        model = Product
        fields = {
            'restaurant': ['exact'],
            'category': ['exact'],
            'is_available': ['exact'],
            'price': ['gte', 'lte'],
        }
