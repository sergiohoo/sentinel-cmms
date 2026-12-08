from django.urls import path

from .views import (
    ai_feedback_view,
    sync_documents_view,
    sync_download_view,
    sync_resolve_conflict_view,
    sync_status_view,
    sync_upload_view,
)

urlpatterns = [
    path('sync/download/', sync_download_view, name='sync-download'),
    path('sync/documents/', sync_documents_view, name='sync-documents'),
    path('sync/upload/', sync_upload_view, name='sync-upload'),
    path('sync/status/', sync_status_view, name='sync-status'),
    path('sync/ai-feedback/', ai_feedback_view, name='sync-ai-feedback'),
    path('sync/resolve-conflict/', sync_resolve_conflict_view, name='sync-resolve'),
]
