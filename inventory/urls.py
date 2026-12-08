from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    SparePartViewSet,
    StockLevelViewSet,
    StockMovementViewSet,
    WarehouseViewSet,
    cost_sync_view,
    stock_alerts_view,
)

router = DefaultRouter()
router.register(r'spare-parts', SparePartViewSet, basename='sparepart')
router.register(r'warehouses', WarehouseViewSet, basename='warehouse')
router.register(r'stock-levels', StockLevelViewSet, basename='stocklevel')
router.register(r'stock-movements', StockMovementViewSet, basename='stockmovement')

urlpatterns = [
    path('stock-alerts/', stock_alerts_view, name='stock-alerts'),
    path('cost-sync/', cost_sync_view, name='cost-sync'),
    path('', include(router.urls)),
]
