import uuid

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Specialty(models.Model):
    """Trade/oficio per company.

    Was a global enum (`Specialty.Name`); since 1.C.2 each tenant owns its
    own catalog of specialties so verticals like FACILITY_MANAGEMENT can
    add HVAC/ELEVATOR/BMS without polluting other tenants. The seed of
    base trades happens in `core.management.commands.seed_specialties`
    (or via the per-tenant demo seeders).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='specialties',
    )
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=100)
    description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'accounts_specialty'
        verbose_name_plural = 'specialties'
        unique_together = [('company', 'code')]
        ordering = ['company', 'code']

    def __str__(self):
        return f'{self.company.code}/{self.code}' if self.company_id else self.code


class User(AbstractUser):
    class Role(models.TextChoices):
        PLATFORM_ADMIN = 'PLATFORM_ADMIN', 'Platform Admin'
        SUPERINTENDENT = 'SUPERINTENDENT', 'Superintendent'
        SUPERVISOR = 'SUPERVISOR', 'Supervisor'
        TECHNICIAN = 'TECHNICIAN', 'Technician'
        PLANNER = 'PLANNER', 'Planner'
        VIEWER = 'VIEWER', 'Viewer'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        'core.Company', on_delete=models.CASCADE, related_name='users',
        null=True, blank=True,
    )
    division = models.ForeignKey(
        'core.Division', on_delete=models.SET_NULL, related_name='users',
        null=True, blank=True,
    )
    additional_divisions = models.ManyToManyField(
        'core.Division',
        through='UserDivisionMembership',
        through_fields=('user', 'division'),
        related_name='additional_users',
        blank=True,
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VIEWER)
    employee_code = models.CharField(max_length=20, blank=True, default='')
    phone = models.CharField(max_length=20, null=True, blank=True)
    specialties = models.ManyToManyField(Specialty, blank=True, related_name='users')
    is_field_worker = models.BooleanField(default=False)
    preferred_language = models.CharField(max_length=5, default='es')
    avatar = models.ImageField(upload_to='users/avatars/', null=True, blank=True)

    class Meta:
        db_table = 'accounts_user'

    def __str__(self):
        return f'{self.employee_code} - {self.get_full_name() or self.username}'

    @property
    def authorized_division_ids(self) -> set:
        """Set of division IDs this user can operate in.

        Combines the primary division (`self.division_id`) with all currently-
        active `UserDivisionMembership` rows. A membership is considered active
        when today is within `[valid_from, valid_until]` (either bound is
        optional). Used by every cross-division authorization check.
        """
        ids = set()
        if self.division_id:
            ids.add(self.division_id)
        today = timezone.localdate()
        active = (
            UserDivisionMembership.objects
            .filter(user_id=self.id)
            .filter(
                models.Q(valid_from__isnull=True) | models.Q(valid_from__lte=today),
            )
            .filter(
                models.Q(valid_until__isnull=True) | models.Q(valid_until__gte=today),
            )
            .values_list('division_id', flat=True)
        )
        ids.update(active)
        return ids

    @property
    def effective_roles(self) -> set[str]:
        """Set of role codes this user effectively holds today.

        Combines the primary `role` with every currently-active
        `UserRoleMembership`. A membership is active when today is within
        `[valid_from, valid_until]` (`valid_until` may be NULL for
        open-ended grants). Permission checks must use this set instead of
        `user.role` so that a user with primary role SUPERVISOR plus an
        additional PLANNER membership is recognized as both.
        """
        roles: set[str] = set()
        if self.role:
            roles.add(self.role)
        if not self.id:
            return roles
        today = timezone.localdate()
        active = (
            UserRoleMembership.objects
            .filter(user_id=self.id)
            .filter(
                models.Q(valid_from__isnull=True) | models.Q(valid_from__lte=today),
            )
            .filter(
                models.Q(valid_until__isnull=True) | models.Q(valid_until__gte=today),
            )
            .values_list('role', flat=True)
        )
        roles.update(active)
        return roles

    def has_effective_role(self, *role_codes: str) -> bool:
        """True if any of `role_codes` is part of the user's effective roles."""
        if not role_codes:
            return False
        return bool(self.effective_roles.intersection(role_codes))


class UserDivisionMembership(models.Model):
    """Authorizes a user to operate in a non-primary division.

    The primary division stays in `User.division`. This model only tracks
    *additional* divisions. The membership can be open-ended or scoped to a
    date range (volatile coverage assignments).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='division_memberships',
    )
    division = models.ForeignKey(
        'core.Division', on_delete=models.CASCADE, related_name='+',
    )
    granted_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    granted_at = models.DateTimeField(auto_now_add=True)
    valid_from = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default='')

    class Meta:
        db_table = 'accounts_user_division_membership'
        unique_together = [('user', 'division')]
        ordering = ['user__username', 'division__name']

    def __str__(self):
        return f'{self.user.username} ↔ {self.division.name}'

    def clean(self):
        errors = {}
        if self.user_id and self.division_id and self.user.division_id == self.division_id:
            errors['division'] = (
                'Esta es la división primaria del usuario; no se vincula como adicional.'
            )
        if self.user_id and self.division_id:
            user_company = self.user.company_id
            div_company = self.division.company_id
            if user_company and div_company and user_company != div_company:
                errors['division'] = 'La división y el usuario deben pertenecer a la misma empresa.'
        if self.valid_from and self.valid_until and self.valid_from > self.valid_until:
            errors['valid_until'] = 'Debe ser igual o posterior a valid_from.'
        if errors:
            raise ValidationError(errors)


class UserRoleMembership(models.Model):
    """Grants a user an additional role beyond their primary `User.role`.

    The primary role stays in `User.role`. This model only tracks *additional*
    role grants (multi-rol). A grant can be open-ended or scoped to a date
    range. Active grants contribute to `User.effective_roles`, which the
    permission layer checks instead of just `user.role`.

    Constraints:
    - A user may not have two simultaneously-open grants of the same role
      (DB-level partial unique index on `valid_until IS NULL`).
    - The granted role must differ from the user's primary `role` —
      enforced in `clean()`.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='role_memberships',
    )
    role = models.CharField(max_length=20, choices=User.Role.choices)
    granted_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='roles_granted',
    )
    granted_at = models.DateTimeField(auto_now_add=True)
    valid_from = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default='')

    class Meta:
        db_table = 'accounts_user_role_membership'
        ordering = ['user__username', 'role']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'role'],
                condition=models.Q(valid_until__isnull=True),
                name='unique_active_role_per_user',
            ),
        ]

    def __str__(self):
        return f'{self.user.username} ↔ {self.role}'

    @property
    def is_active(self) -> bool:
        today = timezone.localdate()
        if self.valid_from and self.valid_from > today:
            return False
        if self.valid_until is None:
            return True
        return self.valid_until >= today

    def clean(self):
        errors = {}
        if self.user_id and self.role and self.user.role == self.role:
            errors['role'] = (
                'Este es el rol primario del usuario; no se vincula como adicional.'
            )
        if self.role == User.Role.PLATFORM_ADMIN:
            errors['role'] = (
                'PLATFORM_ADMIN no puede otorgarse como rol adicional; debe ser el rol primario.'
            )
        if self.valid_from and self.valid_until and self.valid_from > self.valid_until:
            errors['valid_until'] = 'Debe ser igual o posterior a valid_from.'
        if errors:
            raise ValidationError(errors)


class Shift(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    division = models.ForeignKey(
        'core.Division', on_delete=models.CASCADE, related_name='shifts',
    )
    name = models.CharField(max_length=100)
    start_time = models.TimeField()
    end_time = models.TimeField()
    days_on = models.IntegerField()
    days_off = models.IntegerField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'accounts_shift'
        unique_together = [('division', 'name')]
        ordering = ['division', 'name']

    def __str__(self):
        return f'{self.name} ({self.days_on}x{self.days_off})'

    def clean(self):
        errors = {}
        if self.start_time and self.end_time and self.start_time == self.end_time:
            errors['end_time'] = 'La hora de término debe ser distinta a la de inicio.'
        if self.days_on is not None and self.days_on < 0:
            errors['days_on'] = 'Debe ser cero o positivo.'
        if self.days_off is not None and self.days_off < 0:
            errors['days_off'] = 'Debe ser cero o positivo.'
        if (self.days_on or 0) + (self.days_off or 0) < 1:
            errors['days_on'] = 'La suma de días on y días off debe ser al menos 1.'
        if errors:
            raise ValidationError(errors)


class CrewAssignment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='crew_assignments')
    shift = models.ForeignKey(Shift, on_delete=models.CASCADE, related_name='crew_assignments')
    supervisor = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='supervised_crew',
    )
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'accounts_crew_assignment'
        ordering = ['-start_date', 'user__username']

    def __str__(self):
        return f'{self.user} → {self.shift}'

    @property
    def is_active(self) -> bool:
        return self.end_date is None

    def clean(self):
        errors = {}
        if self.start_date and self.end_date and self.end_date < self.start_date:
            errors['end_date'] = 'La fecha fin no puede ser anterior a la fecha inicio.'
        if self.end_date is None and self.user_id:
            overlap = CrewAssignment.objects.filter(
                user_id=self.user_id, end_date__isnull=True,
            ).exclude(pk=self.pk)
            if overlap.exists():
                errors['user'] = 'El técnico ya tiene una cuadrilla activa; termínala antes de asignar otra.'
        if errors:
            raise ValidationError(errors)
