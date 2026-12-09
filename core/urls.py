import re
from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

api_apps = [
    ('', 'apps.base.urls', 'base'),
    ('accounts/', 'apps.accunts.urls', 'accunts'),
    ('products/', 'apps.prodacts.urls', 'prodacts'),
    ('restaurants/', 'apps.restaurants.urls', 'restaurants'),
    ('delivery/', 'apps.delivery.urls', 'delivery'),
    ('couriers/', 'apps.couriers.urls', 'couriers'),
]

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api-auth/', include('rest_framework.urls')),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path(
        'api/docs/',
        SpectacularSwaggerView.as_view(url_name='schema'),
        name='swagger-ui',
    ),
    path(
        'api/redoc/',
        SpectacularRedocView.as_view(url_name='schema'),
        name='redoc',
    ),
    # Unprefixed API (uses Accept-Language header or default 'uz')
    path(
        'api/',
        include(
            [
                path(prefix, include((module, app_name), namespace=f'api-{app_name}'))
                for prefix, module, app_name in api_apps
            ]
        ),
    ),
]

# Dedicated language-prefixed APIs: /uz/api/..., /ru/api/..., /en/api/...
urlpatterns += i18n_patterns(
    path(
        'api/',
        include([path(prefix, include(module)) for prefix, module, _ in api_apps]),
    ),
    prefix_default_language=True,
)

if settings.DEBUG or settings.SERVE_MEDIA:
    media_prefix = re.escape(settings.MEDIA_URL.lstrip('/'))
    urlpatterns += [
        re_path(
            rf'^{media_prefix}(?P<path>.*)$',
            serve,
            {'document_root': settings.MEDIA_ROOT},
        ),
    ]
