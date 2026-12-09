import json
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from apps.couriers.models import Courier
from apps.restaurants.models import Restaurant
from .models import Order


class _BaseEventConsumer(AsyncWebsocketConsumer):
    group_name = None

    async def connect(self):
        user = self.scope.get('user')
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        if not await self.has_access(user):
            await self.close(code=4003)
            return

        self.group_name = self.get_group_name()
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if self.group_name:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def broadcast_event(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    'event': event['event'],
                    'data': event['data'],
                }
            )
        )


class OrderTrackingConsumer(_BaseEventConsumer):
    """Real-time order status & live courier location updates for order owner, courier, or staff."""

    def get_group_name(self):
        return f"order_{self.scope['url_route']['kwargs']['order_id']}"

    @database_sync_to_async
    def has_access(self, user):
        order_id = self.scope['url_route']['kwargs']['order_id']
        order = Order.objects.select_related('restaurant').filter(pk=order_id).first()
        if not order:
            return False
        if user.is_staff or order.user_id == user.id or order.restaurant.owner_id == user.id:
            return True
        courier = Courier.objects.filter(user=user).first()
        if courier:
            return order.assignments.filter(courier=courier).exists()
        return False


class RestaurantOrdersConsumer(_BaseEventConsumer):
    """Real-time incoming paid orders stream for restaurant owner or staff."""

    def get_group_name(self):
        return f"restaurant_{self.scope['url_route']['kwargs']['restaurant_id']}"

    @database_sync_to_async
    def has_access(self, user):
        restaurant_id = self.scope['url_route']['kwargs']['restaurant_id']
        restaurant = Restaurant.objects.filter(pk=restaurant_id).first()
        if not restaurant:
            return False
        return user.is_staff or restaurant.owner_id == user.id
