from __future__ import annotations

from typing import Any

from rest_framework.permissions import BasePermission


def _safe_attr(obj: Any, path: list[str]):
    current = obj
    for attr in path:
        current = getattr(current, attr, None)
        if current is None:
            return None
    return current


def _user_has_role(user, *role_codes: str) -> bool:
    """True if any of `role_codes` is in the user's effective_roles.

    Falls back to `user.role` when `effective_roles` is unavailable (e.g.,
    AnonymousUser or a non-Sentinel User). The fallback keeps the
    permission layer compatible with edge cases where the multi-rol
    machinery has not run yet (admin scripts, anonymous request paths).
    """
    if not user or not user.is_authenticated:
        return False
    effective = getattr(user, 'effective_roles', None)
    if effective is None:
        primary = getattr(user, 'role', None)
        return primary in role_codes if primary else False
    return any(role in effective for role in role_codes)


def _extract_scope(obj: Any) -> tuple[Any, Any]:
    company_id = getattr(obj, 'company_id', None)
    division_id = getattr(obj, 'division_id', None)

    if company_id is None:
        company_id = _safe_attr(obj, ['company', 'id'])
    if company_id is None:
        company_id = _safe_attr(obj, ['division', 'company_id'])
    if company_id is None:
        company_id = _safe_attr(obj, ['area', 'division', 'company_id'])
    if company_id is None:
        company_id = _safe_attr(obj, ['equipment', 'area', 'division', 'company_id'])
    if company_id is None:
        company_id = _safe_attr(obj, ['point', 'equipment', 'area', 'division', 'company_id'])
    if company_id is None:
        company_id = _safe_attr(obj, ['lubrication_point', 'equipment', 'area', 'division', 'company_id'])

    if division_id is None:
        division_id = _safe_attr(obj, ['division', 'id'])
    if division_id is None:
        division_id = _safe_attr(obj, ['area', 'division_id'])
    if division_id is None:
        division_id = _safe_attr(obj, ['equipment', 'area', 'division_id'])
    if division_id is None:
        division_id = _safe_attr(obj, ['point', 'equipment', 'area', 'division_id'])
    if division_id is None:
        division_id = _safe_attr(obj, ['lubrication_point', 'equipment', 'area', 'division_id'])

    return company_id, division_id


class IsPlatformAdmin(BasePermission):
    """Restrict access to PLATFORM_ADMIN users (cross-tenant bootstrap).

    PLATFORM_ADMIN is intentionally checked against the *primary* role
    (`user.role`), not `effective_roles`: it must never be granted as an
    additional role (`UserRoleMembership.clean()` enforces this), so the
    only legitimate way to hold it is as the primary role.
    """

    message = 'Requires PLATFORM_ADMIN role.'

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, 'is_superuser', False):
            return True
        return getattr(user, 'role', None) == 'PLATFORM_ADMIN'


class IsPlatformAdminOrHasCompany(BasePermission):
    """Allow either PLATFORM_ADMIN (cross-tenant) or a regular company-scoped user.

    Used on endpoints that need to be available from the admin panel AND the
    normal tenant flow — for example the SAP integration or the audit log.
    Individual views are expected to branch on `user.role == 'PLATFORM_ADMIN'`
    in `get_queryset()` to decide whether to read the `?company=<id>` query
    param or to use the authenticated user's `company_id`.
    """

    message = 'Your user is not assigned to an active company context.'

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, 'is_superuser', False):
            return True
        if getattr(user, 'role', None) == 'PLATFORM_ADMIN':
            return True
        return bool(getattr(user, 'company_id', None))


class HasCompanyAccess(BasePermission):
    """Require an authenticated user bound to a company and, when possible, enforce object scope."""

    message = 'Your user is not assigned to an active company context.'

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, 'is_superuser', False):
            return True
        return bool(getattr(user, 'company_id', None))

    def has_object_permission(self, request, view, obj):
        user = request.user
        if getattr(user, 'is_superuser', False):
            return True

        company_id, division_id = _extract_scope(obj)
        user_company_id = getattr(user, 'company_id', None)
        user_division_id = getattr(user, 'division_id', None)

        if company_id and company_id != user_company_id:
            return False

        if (
            division_id
            and user_division_id
            and not _user_has_role(user, 'PLATFORM_ADMIN', 'SUPERINTENDENT')
            and division_id != user_division_id
        ):
            return False

        return True


class IsSuperintendentOrAbove(HasCompanyAccess):
    """Require at least SUPERINTENDENT role (PLATFORM_ADMIN also passes).

    Checks against `User.effective_roles` so that a user with primary role
    SUPERVISOR + an active SUPERINTENDENT membership passes.
    """

    message = 'Requires SUPERINTENDENT role or higher.'

    _allowed_roles = ('PLATFORM_ADMIN', 'SUPERINTENDENT')

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        user = request.user
        if getattr(user, 'is_superuser', False):
            return True
        return _user_has_role(user, *self._allowed_roles)


class IsPlannerOrAbove(HasCompanyAccess):
    """Require at least PLANNER role (SUPERINTENDENT and PLATFORM_ADMIN also pass)."""

    message = 'Requires PLANNER role or higher.'

    _allowed_roles = ('PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER')

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        user = request.user
        if getattr(user, 'is_superuser', False):
            return True
        return _user_has_role(user, *self._allowed_roles)


class IsSupervisorOrAbove(HasCompanyAccess):
    """Require at least SUPERVISOR role.

    Used by Etapa PLAN endpoints: SUPERVISORs need to plan and reassign work
    inside their division. Defense-in-depth on division-scope is enforced
    in serializers/services (the permission only opens the gate by role).
    """

    message = 'Requires SUPERVISOR role or higher.'

    _allowed_roles = ('PLATFORM_ADMIN', 'SUPERINTENDENT', 'PLANNER', 'SUPERVISOR')

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        user = request.user
        if getattr(user, 'is_superuser', False):
            return True
        return _user_has_role(user, *self._allowed_roles)
