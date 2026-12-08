"""Audit-log signal wiring and request-context middleware."""
from __future__ import annotations

import threading
from typing import Any

from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

_local = threading.local()


def set_request(request) -> None:
    _local.request = request


def clear_request() -> None:
    _local.request = None


def current_request():
    return getattr(_local, 'request', None)


class AuditContextMiddleware:
    """Stash the authenticated request in thread-local storage so signals
    can attach user + IP to the audit log entries they create."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        set_request(request)
        try:
            return self.get_response(request)
        finally:
            clear_request()


def _infer_company_id(instance) -> Any:
    for attr in ('company_id', 'company'):
        value = getattr(instance, attr, None)
        if value is not None:
            return value.id if hasattr(value, 'id') else value
    division = getattr(instance, 'division', None)
    if division and hasattr(division, 'company_id'):
        return division.company_id
    area = getattr(instance, 'area', None)
    if area and hasattr(area, 'division'):
        return area.division.company_id
    equipment = getattr(instance, 'equipment', None)
    if equipment and hasattr(equipment, 'area'):
        return equipment.area.division.company_id
    # inventory: StockLevel / StockMovement / SparePartUsage
    spare_part = getattr(instance, 'spare_part', None)
    if spare_part and getattr(spare_part, 'company_id', None):
        return spare_part.company_id
    warehouse = getattr(instance, 'warehouse', None)
    if warehouse and getattr(warehouse, 'division', None):
        return warehouse.division.company_id
    # maintenance: PlanProcedure → plan → company (Phase 2 Bloque 2.A).
    plan = getattr(instance, 'plan', None)
    if plan and getattr(plan, 'company_id', None):
        return plan.company_id
    # maintenance: WorkOrderProcedureSnapshot → work_order → company.
    work_order = getattr(instance, 'work_order', None)
    if work_order and getattr(work_order, 'company_id', None):
        return work_order.company_id
    return None


def _label(instance) -> str:
    try:
        return str(instance)[:300]
    except Exception:
        return instance.__class__.__name__


def _client_ip(request) -> str | None:
    if not request:
        return None
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def _write_entry(instance, action: str, changes: dict | None = None) -> None:
    from .models import AuditLog

    request = current_request()
    user = getattr(request, 'user', None) if request else None
    AuditLog.objects.create(
        company_id=_infer_company_id(instance),
        user=user if (user and getattr(user, 'is_authenticated', False)) else None,
        action=action,
        entity_type=instance.__class__.__name__,
        entity_id=str(instance.pk),
        entity_label=_label(instance),
        changes=changes or {},
        ip_address=_client_ip(request),
    )


def log_change(instance, action: str, changes: dict | None = None) -> None:
    """Public helper for ViewSets to record semantic audit entries.

    Uses the thread-local request to attach user and IP, and infers
    company_id from the instance. Intended for cases the generic signals
    cannot capture (e.g. role changes, password resets).
    """
    _write_entry(instance, action, changes=changes)


def register_audit_model(model) -> None:
    """Register save/delete signals for a model so its mutations are audited."""
    _register(model)


def _register(sender) -> None:
    @receiver(pre_save, sender=sender, weak=False)
    def _track_old_state(sender, instance, **kwargs):
        if not instance.pk:
            instance._audit_is_create = True
            return
        try:
            old = sender.objects.get(pk=instance.pk)
        except sender.DoesNotExist:
            instance._audit_is_create = True
            return
        diff: dict = {}
        for field in sender._meta.concrete_fields:
            name = field.attname
            old_val = getattr(old, name, None)
            new_val = getattr(instance, name, None)
            if old_val != new_val:
                diff[name] = {'from': _serialize(old_val), 'to': _serialize(new_val)}
        instance._audit_diff = diff
        instance._audit_is_create = False

    @receiver(post_save, sender=sender, weak=False)
    def _on_save(sender, instance, created, **kwargs):
        if created or getattr(instance, '_audit_is_create', False):
            _write_entry(instance, 'CREATE')
            return
        diff = getattr(instance, '_audit_diff', {})
        if diff:
            _write_entry(instance, 'UPDATE', changes=diff)

    @receiver(post_delete, sender=sender, weak=False)
    def _on_delete(sender, instance, **kwargs):
        _write_entry(instance, 'DELETE')


def _serialize(value) -> Any:
    from datetime import date, datetime
    from decimal import Decimal
    from uuid import UUID

    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (Decimal, UUID, datetime, date)):
        return str(value)
    return str(value)


def install_audit_signals() -> None:
    """Wire post-save / post-delete signals for the critical models."""
    from assets.models import Equipment
    from core.models import Area, Company, Division
    from maintenance.models import MaintenancePlan, WorkOrder

    for model in (Company, Division, Area, Equipment, WorkOrder, MaintenancePlan):
        _register(model)

    # User audit (lazy import to avoid circular)
    from accounts.models import User
    _register(User)
