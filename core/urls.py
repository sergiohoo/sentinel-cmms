from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AlertViewSet, AreaViewSet, AuditLogViewSet, CompanyViewSet, DivisionViewSet

router = DefaultRouter()
router.register(r'companies', CompanyViewSet, basename='company')
router.register(r'divisions', DivisionViewSet, basename='division')
router.register(r'areas', AreaViewSet, basename='area')
router.register(r'alerts', AlertViewSet, basename='alert')
router.register(r'audit-log', AuditLogViewSet, basename='audit-log')

urlpatterns = [
    path('', include(router.urls)),
]
