from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)


def health_check(request):
    """Lightweight health check for Docker / load balancers."""
    checks = {'status': 'ok'}
    try:
        connection.ensure_connection()
        checks['database'] = 'ok'
    except Exception:
        checks['database'] = 'error'
        checks['status'] = 'degraded'
    try:
        import redis
        redis.from_url(
            settings.CELERY_BROKER_URL,
            socket_connect_timeout=3,
        ).ping()
        checks['redis'] = 'ok'
    except Exception:
        checks['redis'] = 'unavailable'
    return JsonResponse(checks, status=200 if checks['status'] == 'ok' else 503)


urlpatterns = [
    path('api/v1/health/', health_check, name='health-check'),
    path(settings.ADMIN_URL, admin.site.urls),
    # API v1
    path('api/v1/auth/', include('accounts.urls')),
    path('api/v1/', include('core.urls')),
    path('api/v1/admin/', include('core.admin_urls')),
    path('api/v1/', include('assets.urls')),
    path('api/v1/', include('maintenance.urls')),
    path('api/v1/', include('inventory.urls')),
    path('api/v1/', include('sync.urls')),
    path('api/v1/', include('lubrication.urls')),
    path('api/v1/', include('predictive.urls')),
    path('api/v1/', include('shutdowns.urls')),
    path('api/v1/', include('sap_connector.urls')),
    path('api/v1/', include('notifications.urls')),
]

if settings.EXPOSE_API_DOCS:
    urlpatterns += [
        path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
        path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
        path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    ]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
