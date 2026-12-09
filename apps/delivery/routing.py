from django.urls import path

from .consumers import OrderTrackingConsumer, RestaurantOrdersConsumer

websocket_urlpatterns = [
    path('ws/orders/<int:order_id>/', OrderTrackingConsumer.as_asgi()),
    path(
        'ws/restaurants/<int:restaurant_id>/orders/',
        RestaurantOrdersConsumer.as_asgi(),
    ),
]
