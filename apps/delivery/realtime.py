import logging
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def _send_group(group_name, event_type, data):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            group_name,
            {
                'type': 'broadcast.event',
                'event': event_type,
                'data': data,
            },
        )
    except Exception as exc:
        logger.warning("WebSocket broadcast failed for %s: %s", group_name, exc)


def notify_order_update(order_id, event_type, payload):
    """Push a real-time order/courier update to clients subscribed to order_<id>."""
    _send_group(f'order_{order_id}', event_type, payload)


def notify_restaurant_order(restaurant_id, event_type, payload):
    """Push a real-time paid order notification to restaurant_<id>."""
    _send_group(f'restaurant_{restaurant_id}', event_type, payload)
