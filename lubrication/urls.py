from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    LubricantCatalogViewSet,
    LubricationExecutionViewSet,
    LubricationPointViewSet,
    LubricationRouteViewSet,
    OilAnalysisSampleViewSet,
    OilAnalysisThresholdViewSet,
    lubrication_compliance_view,
    lubrication_overdue_view,
    oil_analysis_alerts_view,
    oil_analysis_trends_view,
    oil_analysis_results_view,
)

router = DefaultRouter()
router.register(r'lubrication/lubricants', LubricantCatalogViewSet, basename='lubricant')
router.register(r'lubrication/oil-thresholds', OilAnalysisThresholdViewSet, basename='oil-threshold')
router.register(r'lubrication/routes', LubricationRouteViewSet, basename='lubrication-route')
router.register(r'lubrication/points', LubricationPointViewSet, basename='lubrication-point')
router.register(r'lubrication/executions', LubricationExecutionViewSet, basename='lubrication-execution')
router.register(r'oil-analysis', OilAnalysisSampleViewSet, basename='oil-analysis')

urlpatterns = [
    path('lubrication/compliance/', lubrication_compliance_view, name='lubrication-compliance'),
    path('lubrication/overdue/', lubrication_overdue_view, name='lubrication-overdue'),
    path('oil-analysis/<uuid:pk>/results/', oil_analysis_results_view, name='oil-analysis-results'),
    path('oil-analysis/trends/', oil_analysis_trends_view, name='oil-analysis-trends'),
    path('oil-analysis/alerts/', oil_analysis_alerts_view, name='oil-analysis-alerts'),
    path('', include(router.urls)),
]
