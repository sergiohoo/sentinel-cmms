from django.urls import path

from . import views

urlpatterns = [
    path('sap/config/', views.sap_configuration_view, name='sap-config'),
    path('sap/test-connection/', views.sap_test_connection_view, name='sap-test-connection'),
    path('sap/run-sync/', views.sap_run_sync_view, name='sap-run-sync'),
    path('sap/sync-runs/', views.sap_sync_runs_view, name='sap-sync-runs'),
    path('sap/mappings/', views.sap_mappings_view, name='sap-mappings'),
]
