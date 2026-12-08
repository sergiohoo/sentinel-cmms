from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .ai_views import process_command_view
from .dashboard_views import (
    compliance_report,
    compliance_report_export,
    cost_report,
    division_kpis_view,
    equipment_kpis_view,
    failure_modes_report,
    superintendent_dashboard,
    supervisor_dashboard,
    technician_dashboard,
)
from .planning_views import (
    assignable_tasks_view,
    availability_view,
    calendar_view,
    proposal_apply_view,
    proposal_detail_view,
    proposal_reject_view,
    proposals_list_create_view,
    schedule_work_order,
)
from .views import (
    CauseCodeViewSet,
    ChecklistResponseHistoryViewSet,
    ChecklistTemplateViewSet,
    FailureCodeViewSet,
    MaintenancePlanViewSet,
    MaintenanceProcedureViewSet,
    RemedyCodeViewSet,
    WorkOrderStatusLogViewSet,
    WorkOrderViewSet,
)

router = DefaultRouter()
router.register(r'work-orders', WorkOrderViewSet, basename='workorder')
router.register(r'maintenance-plans', MaintenancePlanViewSet, basename='maintenanceplan')
router.register(r'maintenance-procedures', MaintenanceProcedureViewSet, basename='maintenanceprocedure')
router.register(r'checklist-templates', ChecklistTemplateViewSet, basename='checklisttemplate')
router.register(r'failure-codes', FailureCodeViewSet, basename='failurecode')
router.register(r'cause-codes', CauseCodeViewSet, basename='causecode')
router.register(r'remedy-codes', RemedyCodeViewSet, basename='remedycode')
router.register(r'checklist-responses', ChecklistResponseHistoryViewSet, basename='checklistresponse-history')
router.register(r'work-order-status-logs', WorkOrderStatusLogViewSet, basename='workorderstatuslog')

urlpatterns = [
    # Dashboards
    path('dashboard/superintendent/', superintendent_dashboard, name='dashboard-superintendent'),
    path('dashboard/supervisor/', supervisor_dashboard, name='dashboard-supervisor'),
    path('dashboard/technician/', technician_dashboard, name='dashboard-technician'),
    # KPIs
    path('kpis/equipment/<uuid:equipment_id>/', equipment_kpis_view, name='kpis-equipment'),
    path('kpis/division/<uuid:division_id>/', division_kpis_view, name='kpis-division'),
    path('kpis/failure-modes/', failure_modes_report, name='kpis-failure-modes'),
    # Reports
    path('reports/compliance/', compliance_report, name='report-compliance'),
    path('reports/compliance/export/', compliance_report_export, name='report-compliance-export'),
    path('reports/costs/', cost_report, name='report-costs'),
    # AI Agent
    path('ai/process-command/', process_command_view, name='ai-process-command'),
    # Etapa PLAN — read endpoints (Sub-A2)
    path('planning/calendar/', calendar_view, name='planning-calendar'),
    path('planning/availability/', availability_view, name='planning-availability'),
    path('planning/assignable-tasks/', assignable_tasks_view, name='planning-assignable-tasks'),
    path('planning/work-orders/<uuid:pk>/schedule/', schedule_work_order, name='planning-schedule'),
    path('planning/proposals/', proposals_list_create_view, name='planning-proposals'),
    path('planning/proposals/<uuid:pk>/', proposal_detail_view, name='planning-proposal-detail'),
    path('planning/proposals/<uuid:pk>/apply/', proposal_apply_view, name='planning-proposal-apply'),
    path('planning/proposals/<uuid:pk>/reject/', proposal_reject_view, name='planning-proposal-reject'),
    # Router
    path('', include(router.urls)),
]
