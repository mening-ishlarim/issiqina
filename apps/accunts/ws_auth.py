from urllib.parse import parse_qs
from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

User = get_user_model()


@database_sync_to_async
def _get_user_from_token(raw_token):
    try:
        token = AccessToken(raw_token)
        user_id = token.get('user_id')
        return User.objects.filter(pk=user_id, is_active=True).first() or AnonymousUser()
    except (TokenError, Exception):
        return AnonymousUser()


class JWTAuthMiddleware(BaseMiddleware):
    """Authenticate WebSocket connections via Authorization header, subprotocol, or ?token=<jwt>."""

    async def __call__(self, scope, receive, send):
        token = None
        headers = dict(scope.get('headers', []))
        auth_header = headers.get(b'authorization', b'').decode()
        if auth_header.lower().startswith('bearer '):
            token = auth_header.split(' ', 1)[1].strip()

        used_subprotocol = None
        if not token:
            subprotocols = scope.get('subprotocols', [])
            bearer_proto = next(
                (proto for proto in subprotocols if proto and proto.lower() == 'bearer'),
                None,
            )
            if bearer_proto is not None:
                for proto in subprotocols:
                    if proto and proto.lower() != 'bearer':
                        token = proto.strip()
                        used_subprotocol = bearer_proto
                        break

        if not token:
            query_params = parse_qs(scope.get('query_string', b'').decode())
            if 'token' in query_params and query_params['token']:
                token = query_params['token'][0]

        if token:
            user = await _get_user_from_token(token)
            scope['user'] = user
            if used_subprotocol and user.is_authenticated:
                scope['ws_subprotocol'] = used_subprotocol
        elif 'user' not in scope:
            scope['user'] = AnonymousUser()

        return await super().__call__(scope, receive, send)
