from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ExternalProviderViewSet,
    PlannedShutdownViewSet,
    ShutdownPhaseViewSet,
)

router = DefaultRouter()
router.register(r'shutdowns', PlannedShutdownViewSet, basename='shutdown')
router.register(r'shutdown-phases', ShutdownPhaseViewSet, basename='shutdown-phase')
router.register(r'providers', ExternalProviderViewSet, basename='provider')

urlpatterns = [
    path('', include(router.urls)),
]
