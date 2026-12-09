from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ProductCategoryViewSet, ProductViewSet

app_name = 'prodacts'

router = DefaultRouter()
router.register('categories', ProductCategoryViewSet, basename='product-category')
router.register('', ProductViewSet, basename='product')

urlpatterns = [
    path('', include(router.urls)),
]
