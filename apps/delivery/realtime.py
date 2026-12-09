import logging
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def _send_channel_message(group_name, message):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(group_name, message)
    except Exception as exc:
        logger.warning("WebSocket broadcast failed for %s: %s", group_name, exc)


def _send_group(group_name, event_type, data):
    _send_channel_message(
        group_name,
        {
            'type': 'broadcast.event',
            'event': event_type,
            'data': data,
        },
    )


def notify_order_update(order_id, event_type, payload):
    """Push a real-time order/courier update to clients subscribed to order_<id>."""
    _send_group(f'order_{order_id}', event_type, payload)


def notify_restaurant_order(restaurant_id, event_type, payload):
    """Push a real-time paid order notification to restaurant_<id>."""
    _send_group(f'restaurant_{restaurant_id}', event_type, payload)


def disconnect_order_courier(order_id, courier_id):
    """Force-close open WebSockets for a courier removed from an order."""
    _send_channel_message(
        f'order_{order_id}_courier_{courier_id}',
        {'type': 'force.disconnect'},
    )


def disconnect_courier(courier_id):
    """Force-close all open order WebSockets for a disapproved courier."""
    _send_channel_message(
        f'courier_{courier_id}',
        {'type': 'force.disconnect'},
    )
