from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .admin_views import (
    AdminAreaViewSet,
    AdminCompanyViewSet,
    AdminDivisionViewSet,
    AdminUserViewSet,
    admin_export_tenant_view,
    admin_import_equipment_csv_view,
    admin_impersonate_view,
    admin_overview_view,
    admin_tenant_bootstrap_view,
    admin_tenant_detail_view,
)

router = DefaultRouter()
router.register(r'companies', AdminCompanyViewSet, basename='admin-company')
router.register(r'divisions', AdminDivisionViewSet, basename='admin-division')
router.register(r'areas', AdminAreaViewSet, basename='admin-area')
router.register(r'users', AdminUserViewSet, basename='admin-user')

urlpatterns = [
    path('overview/', admin_overview_view, name='admin-overview'),
    path('tenants/bootstrap/', admin_tenant_bootstrap_view, name='admin-tenant-bootstrap'),
    path('tenants/<uuid:pk>/', admin_tenant_detail_view, name='admin-tenant-detail'),
    path('tenants/<uuid:pk>/import/equipment/', admin_import_equipment_csv_view, name='admin-tenant-import-equipment'),
    path('tenants/<uuid:pk>/export/', admin_export_tenant_view, name='admin-tenant-export'),
    path('users/<uuid:pk>/impersonate/', admin_impersonate_view, name='admin-user-impersonate'),
    path('', include(router.urls)),
]
