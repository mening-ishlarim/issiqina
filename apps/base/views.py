from django.conf import settings
from django.db import connection
from django.utils.translation import get_language
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView


class LanguageListView(APIView):
    """Return available API languages and their dedicated base endpoints."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        languages = [
            {
                'code': code,
                'name': name,
                'api_base': f'/{code}/api/',
                'endpoints': {
                    'accounts': f'/{code}/api/accounts/',
                    'restaurants': f'/{code}/api/restaurants/',
                    'products': f'/{code}/api/products/',
                    'delivery': f'/{code}/api/delivery/',
                    'couriers': f'/{code}/api/couriers/',
                },
            }
            for code, name in settings.LANGUAGES
        ]
        return Response(
            {
                'current_language': get_language(),
                'default_language': settings.LANGUAGE_CODE,
                'languages': languages,
            }
        )


class HealthCheckView(APIView):
    """Healthcheck endpoint verifying service and database connectivity."""

    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        try:
            connection.ensure_connection()
            db_ok = True
        except Exception:
            db_ok = False
        code = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(
            {
                'status': 'ok' if db_ok else 'error',
                'database': 'connected' if db_ok else 'disconnected',
            },
            status=code,
        )
