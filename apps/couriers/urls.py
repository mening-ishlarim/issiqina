from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CourierDeliveryViewSet,
    CourierLocationUpdateView,
    CourierProfileView,
    CourierRegisterView,
)

app_name = 'couriers'

router = DefaultRouter()
router.register('deliveries', CourierDeliveryViewSet, basename='delivery')

urlpatterns = [
    path('register/', CourierRegisterView.as_view(), name='register'),
    path('me/', CourierProfileView.as_view(), name='profile'),
    path('me/location/', CourierLocationUpdateView.as_view(), name='location'),
    path('', include(router.urls)),
]
