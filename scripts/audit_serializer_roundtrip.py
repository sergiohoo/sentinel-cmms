"""
Audit that detail/retrieve serializers expose every field required by the
matching write serializer. Catches bugs where the frontend does GET → edit →
PUT and loses a required field on the round-trip (e.g. plan on
MaintenanceProcedure, equipment on Component).

Run from the repo root:

    python scripts/audit_serializer_roundtrip.py

Exits non-zero if any mismatches are found, so it can be wired into CI.
"""
from __future__ import annotations

import importlib
import inspect
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import django

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'sentinel_cmms.settings')
django.setup()

from rest_framework import viewsets  # noqa: E402

APPS = [
    'accounts', 'assets', 'core', 'inventory',
    'lubrication', 'predictive', 'shutdowns', 'maintenance',
]


def fields_of(scls):
    meta = getattr(scls, 'Meta', None)
    if not meta:
        return None
    f = getattr(meta, 'fields', None)
    if f == '__all__' or f is None:
        return None
    return set(f)


def main() -> int:
    issues = 0
    for app in APPS:
        try:
            mod = importlib.import_module(f'{app}.views')
        except ModuleNotFoundError:
            continue
        for _, cls in inspect.getmembers(mod, inspect.isclass):
            if not issubclass(cls, viewsets.GenericViewSet):
                continue
            if cls.__module__ != mod.__name__:
                continue

            vs = cls()
            vs.request = MagicMock(method='GET', user=MagicMock(company_id=1))
            vs.format_kwarg = None

            try:
                vs.action = 'retrieve'
                retrieve_scls = vs.get_serializer_class()
                vs.action = 'update'
                update_scls = vs.get_serializer_class()
            except Exception:
                continue

            if retrieve_scls is update_scls:
                continue
            r_fields = fields_of(retrieve_scls)
            w_fields = fields_of(update_scls)
            if not r_fields or not w_fields:
                continue

            declared = update_scls._declared_fields
            missing = w_fields - r_fields - {'id'}
            missing = {
                f for f in missing
                if not (f in declared and getattr(declared[f], 'write_only', False))
            }
            if missing:
                issues += 1
                print(f'[{app}] {cls.__name__}')
                print(f'  retrieve -> {retrieve_scls.__name__}')
                print(f'  update   -> {update_scls.__name__}')
                print(f'  MISSING from retrieve: {sorted(missing)}')
                print()

    if issues:
        print(f'FAIL: {issues} round-trip mismatch(es) found.')
        return 1
    print('OK: no round-trip mismatches found.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
