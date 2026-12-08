"""
Celery tasks for maintenance operations.
"""
import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task
def generate_scheduled_work_orders():
    """
    Periodic task: scan maintenance triggers and auto-generate work orders.
    Should run every hour via Celery Beat.
    """
    from .services import generate_work_orders_from_triggers

    try:
        count = generate_work_orders_from_triggers()
        logger.info(f'Auto-generated {count} work orders from maintenance triggers.')
        return {'created': count}
    except Exception as e:
        logger.error(f'Error generating work orders: {e}', exc_info=True)
        raise


@shared_task
def expire_pending_proposals():
    """Mark planning proposals whose `expires_at` is past as EXPIRED.

    Bulk update — does not emit per-row audit entries (the whole point of
    expiration is to clean up untouched rows). The proposal author still has
    the AuditLog entry from creation if they ever need to trace it back.
    Should run hourly via Celery Beat.
    """
    from django.utils import timezone

    from .models import PlanningProposal

    count = PlanningProposal.objects.filter(
        status=PlanningProposal.Status.PENDING,
        expires_at__lt=timezone.now(),
    ).update(status=PlanningProposal.Status.EXPIRED)
    logger.info(f'Expired {count} pending planning proposals.')
    return {'expired': count}
