"""Inventory and ERP-facing service helpers."""
from decimal import Decimal

from django.db.models import F, Sum
from django.utils import timezone

from maintenance.models import WorkOrder

from .models import StockLevel


def get_low_stock_alerts(company):
    """Return low stock rows scoped to a single company."""
    return StockLevel.objects.filter(
        spare_part__company=company,
        quantity_on_hand__lt=F('min_stock'),
    ).select_related('spare_part', 'warehouse').order_by('spare_part__criticality')


def calculate_total_work_order_cost(work_order):
    """Aggregate labor hours and consumed spare parts for ERP export."""
    parts_total = work_order.spare_part_usages.aggregate(
        total=Sum(F('quantity_used') * F('unit_cost_at_usage')),
    )['total'] or Decimal('0')

    labor_hours = work_order.actual_hours or work_order.estimated_hours or Decimal('0')

    return {
        'labor_hours': labor_hours,
        'labor_cost': Decimal('0'),  # placeholder until hourly rates are configured
        'parts_cost': parts_total,
        'total_cost': labor_hours * Decimal('0') + parts_total,
    }


def build_cost_sync_payload(company, date_from=None, date_to=None):
    """Build a standard ERP-friendly payload for work-order cost synchronization."""
    queryset = WorkOrder.objects.filter(
        company=company,
        status__in=[WorkOrder.Status.COMPLETED, WorkOrder.Status.CLOSED],
    ).select_related('division', 'equipment').prefetch_related('spare_part_usages__spare_part')

    if date_from:
        queryset = queryset.filter(created_at__date__gte=date_from)
    if date_to:
        queryset = queryset.filter(created_at__date__lte=date_to)

    records = []
    for work_order in queryset.order_by('created_at'):
        summary = calculate_total_work_order_cost(work_order)
        records.append({
            'work_order_id': str(work_order.id),
            'work_order_number': work_order.number,
            'maintenance_type': work_order.maintenance_type,
            'status': work_order.status,
            'division': {
                'id': str(work_order.division_id),
                'name': work_order.division.name,
            },
            'equipment': {
                'id': str(work_order.equipment_id),
                'code': work_order.equipment.code,
                'name': work_order.equipment.name,
            },
            'labor_hours': float(summary['labor_hours']),
            'labor_cost': float(summary['labor_cost']),
            'parts_cost': float(summary['parts_cost']),
            'total_cost': float(summary['total_cost']),
            'parts': [
                {
                    'spare_part_id': str(usage.spare_part_id),
                    'sku': usage.spare_part.sku,
                    'external_id': usage.spare_part.external_id,
                    'sku_erp': usage.spare_part.sku_erp,
                    'quantity_used': float(usage.quantity_used),
                    'unit_cost_at_usage': float(usage.unit_cost_at_usage),
                }
                for usage in work_order.spare_part_usages.all()
            ],
        })

    return {
        'generated_at': timezone.now().isoformat(),
        'company': {
            'id': str(company.id),
            'code': company.code,
            'name': company.name,
        },
        'record_count': len(records),
        'records': records,
    }
