from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    MeasurementPointViewSet,
    PredictiveReadingViewSet,
    PredictiveRouteExecutionViewSet,
    PredictiveRouteViewSet,
    PredictiveTechniqueViewSet,
    ScadaAlarmConfigViewSet,
    ScadaReadingViewSet,
    ScadaSourceSystemViewSet,
    ScadaTagViewSet,
    UnitOfMeasureViewSet,
    predictive_alerts_view,
    predictive_dashboard_view,
    predictive_trends_view,
)

router = DefaultRouter()
router.register(r'predictive/techniques', PredictiveTechniqueViewSet, basename='predictive-technique')
router.register(r'predictive/routes', PredictiveRouteViewSet, basename='predictive-route')
router.register(r'predictive/points', MeasurementPointViewSet, basename='measurement-point')
router.register(r'predictive/readings', PredictiveReadingViewSet, basename='predictive-reading')
router.register(r'predictive/scada-alarms', ScadaAlarmConfigViewSet, basename='scada-alarm')
router.register(r'predictive/scada-sources', ScadaSourceSystemViewSet, basename='scada-source')
router.register(r'predictive/scada-tags', ScadaTagViewSet, basename='scada-tag')
router.register(r'predictive/route-executions', PredictiveRouteExecutionViewSet, basename='predictive-route-execution')
router.register(r'units-of-measure', UnitOfMeasureViewSet, basename='unit-of-measure')
router.register(r'scada/readings', ScadaReadingViewSet, basename='scada-reading')

urlpatterns = [
    path('predictive/trends/', predictive_trends_view, name='predictive-trends'),
    path('predictive/alerts/', predictive_alerts_view, name='predictive-alerts'),
    path('predictive/dashboard/', predictive_dashboard_view, name='predictive-dashboard'),
    path('', include(router.urls)),
]
