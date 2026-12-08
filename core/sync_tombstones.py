"""Hard-delete propagation for offline delta sync.

When a registered model is deleted, record a SyncTombstone row on commit
so that /sync/download/ can tell offline clients to purge the id from
their local Dexie cache. Uses ``transaction.on_commit`` so a rollback
never leaves a phantom tombstone.

Register models from each app's ``AppConfig.ready()``:

    from core.sync_tombstones import register_tombstoned_model
    register_tombstoned_model(FailureCode)
"""
from __future__ import annotations

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .audit import _infer_company_id

_REGISTERED: set[type] = set()


def register_tombstoned_model(model) -> None:
    """Wire a post_delete signal that writes a SyncTombstone row."""
    if model in _REGISTERED:
        return
    _REGISTERED.add(model)

    @receiver(post_delete, sender=model, weak=False)
    def _on_delete(sender, instance, **kwargs):
        company_id = _infer_company_id(instance)
        object_id = str(instance.pk)
        model_name = sender.__name__

        def _write():
            # Lazy import to avoid app-registry timing issues.
            from .models import Company, SyncTombstone
            # The tombstone FKs company. When a Company is hard-deleted (seed
            # --reset, admin shell, TransactionTestCase teardown), its
            # tombstoned children run their post_delete in the same
            # transaction and queue this callback — but by the time the
            # commit hook fires, the Company row is gone, so the INSERT
            # would raise IntegrityError. There is no offline client to
            # notify for a tenant that no longer exists; skip silently.
            if company_id and not Company.objects.filter(id=company_id).exists():
                return
            SyncTombstone.objects.create(
                company_id=company_id,
                model_name=model_name,
                object_id=object_id,
            )

        # Deferred to on_commit so a rollback discards the tombstone too.
        transaction.on_commit(_write)
