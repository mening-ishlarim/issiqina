from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import CategoryViewSet, RestaurantViewSet

app_name = 'restaurants'

router = DefaultRouter()
router.register('categories', CategoryViewSet, basename='category')
router.register('', RestaurantViewSet, basename='restaurant')

urlpatterns = [
    path('', include(router.urls)),
]
