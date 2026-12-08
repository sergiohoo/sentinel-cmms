"""Data migration for 1.B.7 — establish post-conditions for multi-rol.

Design note (full rationale in ADR-001):

  The `User.effective_roles` property unions `[user.role]` with all
  active `UserRoleMembership.role` rows. The primary role is therefore
  *always* part of `effective_roles`, regardless of whether a parallel
  membership row exists.

  Creating a UserRoleMembership(role=user.role) for every existing user
  was considered (mirrors how some systems normalize all roles into a
  single table). We rejected it because:
    1. UserRoleMembership.clean() rejects `role == user.role` to prevent
       a class of footguns (double-grant, drift between primary and
       primary-as-additional, two sources of truth for the same fact).
    2. The same shape is used for UserDivisionMembership: `User.division`
       holds the primary, the membership table holds *only* additional
       divisions. Sub-A.5 deliberately did not seed primary-as-membership
       rows; mirroring that here keeps the two relations parallel.
    3. `effective_roles` already produces the correct set without any
       data migration, by reading both sources at query time.

  This migration therefore performs no write. It is kept as an explicit
  marker so the post-1.B.7 baseline is clearly documented in the
  migration history (and reviewers reading the chain see the decision).
"""
from __future__ import annotations

from django.db import migrations


def noop_forward(apps, schema_editor):
    # Intentional no-op. See module docstring.
    return


def noop_reverse(apps, schema_editor):
    return


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0007_userrolemembership'),
    ]

    operations = [
        migrations.RunPython(noop_forward, noop_reverse),
    ]
