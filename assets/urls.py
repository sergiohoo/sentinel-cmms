from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ComponentViewSet,
    EquipmentDocumentViewSet,
    EquipmentViewSet,
    SystemCategoryViewSet,
)

router = DefaultRouter()
router.register(r'equipment', EquipmentViewSet, basename='equipment')
router.register(r'components', ComponentViewSet, basename='component')
router.register(r'system-categories', SystemCategoryViewSet, basename='system-category')
router.register(r'equipment-documents', EquipmentDocumentViewSet, basename='equipment-document')

urlpatterns = [
    path('', include(router.urls)),
]
