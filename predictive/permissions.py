"""SCADA ingestion auth — token-based, separate from JWT."""
from __future__ import annotations

from django.utils import timezone
from rest_framework import exceptions
from rest_framework.permissions import BasePermission
from rest_framework.throttling import SimpleRateThrottle

from .models import ScadaIngestionToken


class ScadaIngestionPermission(BasePermission):
    """Authenticate SCADA bridges via the `X-Scada-Token` header.

    Resolves the token to a company and attaches it to the request as
    `request.scada_company` + `request.scada_token`. The serializer must
    still validate that the target `equipment` belongs to that company
    (defense in depth).
    """

    message = 'Invalid or missing X-Scada-Token header.'

    def has_permission(self, request, view):
        raw = request.META.get('HTTP_X_SCADA_TOKEN') or request.headers.get('X-Scada-Token')
        if not raw:
            raise exceptions.NotAuthenticated(self.message)

        try:
            token = ScadaIngestionToken.objects.select_related('company').get(token=raw, is_active=True)
        except ScadaIngestionToken.DoesNotExist:
            raise exceptions.AuthenticationFailed(self.message)

        request.scada_token = token
        request.scada_company = token.company
        ScadaIngestionToken.objects.filter(pk=token.pk).update(last_used_at=timezone.now())
        return True


class ScadaIngestionThrottle(SimpleRateThrottle):
    """Per-token rate limit on /scada/readings/ POSTs."""

    scope = 'scada-ingest'

    def get_cache_key(self, request, view):
        raw = request.META.get('HTTP_X_SCADA_TOKEN') or request.headers.get('X-Scada-Token')
        if not raw:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': raw}
