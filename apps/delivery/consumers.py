import json
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from apps.couriers.models import Courier, DeliveryAssignment
from apps.restaurants.models import Restaurant
from .models import Order

ACTIVE_COURIER_STAGES = (
    DeliveryAssignment.Stage.RESERVED,
    DeliveryAssignment.Stage.PICKED_UP,
)


class _BaseEventConsumer(AsyncWebsocketConsumer):
    group_name = None
    extra_groups = ()

    async def connect(self):
        user = self.scope.get('user')
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        allowed, extra_groups = await self.authorize_connection(user)
        if not allowed:
            await self.close(code=4003)
            return

        self.group_name = self.get_group_name()
        self.extra_groups = tuple(extra_groups)
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        for grp in self.extra_groups:
            await self.channel_layer.group_add(grp, self.channel_name)
        await self.accept(subprotocol=self.scope.get('ws_subprotocol'))

    async def disconnect(self, close_code):
        if self.group_name:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        for grp in self.extra_groups:
            await self.channel_layer.group_discard(grp, self.channel_name)

    async def force_disconnect(self, event):
        await self.close(code=4003)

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
    """Real-time order status & live courier location updates for order owner, active courier, or staff."""

    def get_group_name(self):
        return f"order_{self.scope['url_route']['kwargs']['order_id']}"

    @database_sync_to_async
    def authorize_connection(self, user):
        order_id = self.scope['url_route']['kwargs']['order_id']
        order = Order.objects.select_related('restaurant').filter(pk=order_id).first()
        if not order:
            return False, ()
        if user.is_staff or order.user_id == user.id or order.restaurant.owner_id == user.id:
            return True, ()
        courier = Courier.objects.filter(
            user=user,
            is_approved=True,
            user__is_active=True,
        ).first()
        if courier and order.assignments.filter(
            courier=courier,
            stage__in=ACTIVE_COURIER_STAGES,
        ).exists():
            return True, (
                f"order_{order_id}_courier_{courier.id}",
                f"courier_{courier.id}",
            )
        return False, ()

    async def broadcast_event(self, event):
        user = self.scope.get('user')
        if user and self.extra_groups:
            allowed, _ = await self.authorize_connection(user)
            if not allowed:
                await self.close(code=4003)
                return
        await super().broadcast_event(event)


class RestaurantOrdersConsumer(_BaseEventConsumer):
    """Real-time incoming paid orders stream for restaurant owner or staff."""

    def get_group_name(self):
        return f"restaurant_{self.scope['url_route']['kwargs']['restaurant_id']}"

    @database_sync_to_async
    def authorize_connection(self, user):
        restaurant_id = self.scope['url_route']['kwargs']['restaurant_id']
        restaurant = Restaurant.objects.filter(pk=restaurant_id).first()
        if not restaurant:
            return False, ()
        return bool(
            user.is_staff
            or (
                getattr(user, 'is_restaurant_owner', False)
                and restaurant.owner_id == user.id
            )
        ), ()
