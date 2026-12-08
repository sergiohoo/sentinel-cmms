from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import (
    CrewAssignment,
    Shift,
    Specialty,
    User,
    UserDivisionMembership,
    UserRoleMembership,
)


ASSIGNABLE_ROLES = (
    User.Role.SUPERINTENDENT,
    User.Role.PLANNER,
    User.Role.SUPERVISOR,
    User.Role.TECHNICIAN,
    User.Role.VIEWER,
)


class SpecialtySerializer(serializers.ModelSerializer):
    class Meta:
        model = Specialty
        fields = ['id', 'code', 'name', 'description']
        read_only_fields = ['id']


class UserDivisionMembershipSerializer(serializers.ModelSerializer):
    """Read+create payload for a user↔division additional-membership row."""
    division_code = serializers.CharField(source='division.code', read_only=True)
    division_name = serializers.CharField(source='division.name', read_only=True)
    granted_by_username = serializers.CharField(
        source='granted_by.username', read_only=True, default=None,
    )

    class Meta:
        model = UserDivisionMembership
        fields = [
            'id', 'division', 'division_code', 'division_name',
            'granted_by', 'granted_by_username', 'granted_at',
            'valid_from', 'valid_until', 'notes',
        ]
        read_only_fields = ['id', 'granted_by', 'granted_at']

    def validate_division(self, value):
        request = self.context.get('request')
        if request is None or value is None:
            return value
        user_company_id = getattr(request.user, 'company_id', None)
        if user_company_id and value.company_id != user_company_id:
            raise serializers.ValidationError('La división debe pertenecer a tu empresa.')
        return value

    def validate(self, attrs):
        valid_from = attrs.get('valid_from')
        valid_until = attrs.get('valid_until')
        if valid_from and valid_until and valid_from > valid_until:
            raise serializers.ValidationError({
                'valid_until': 'Debe ser igual o posterior a valid_from.',
            })
        return attrs


class UserRoleMembershipSerializer(serializers.ModelSerializer):
    """Read+create payload for a user↔additional-role membership row."""
    granted_by_username = serializers.CharField(
        source='granted_by.username', read_only=True, default=None,
    )

    class Meta:
        model = UserRoleMembership
        fields = [
            'id', 'role', 'granted_by', 'granted_by_username', 'granted_at',
            'valid_from', 'valid_until', 'notes',
        ]
        read_only_fields = ['id', 'granted_by', 'granted_at']

    def validate_role(self, value):
        if value == User.Role.PLATFORM_ADMIN:
            raise serializers.ValidationError(
                'PLATFORM_ADMIN no puede otorgarse como rol adicional.',
            )
        if value not in [r for r, _ in User.Role.choices]:
            raise serializers.ValidationError('Rol no válido.')
        return value

    def validate(self, attrs):
        valid_from = attrs.get('valid_from')
        valid_until = attrs.get('valid_until')
        if valid_from and valid_until and valid_from > valid_until:
            raise serializers.ValidationError({
                'valid_until': 'Debe ser igual o posterior a valid_from.',
            })
        return attrs


class UserListSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    division_name = serializers.CharField(source='division.name', read_only=True, default=None)
    additional_divisions_count = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'full_name', 'employee_code', 'role',
            'division', 'division_name', 'additional_divisions_count',
            'is_field_worker', 'is_active',
        ]

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.username

    def get_additional_divisions_count(self, obj):
        # Number of memberships, regardless of validity window. The detail
        # serializer exposes the per-row data needed to filter by validity.
        return obj.division_memberships.count()


class UserDetailSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    specialties = SpecialtySerializer(many=True, read_only=True)
    company_name = serializers.CharField(source='company.name', read_only=True, default=None)
    company_industry_profile = serializers.CharField(
        source='company.industry_profile', read_only=True, default=None,
    )
    division_name = serializers.CharField(source='division.name', read_only=True, default=None)
    additional_divisions = UserDivisionMembershipSerializer(
        source='division_memberships', many=True, read_only=True,
    )
    role_memberships = UserRoleMembershipSerializer(many=True, read_only=True)
    effective_roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'first_name', 'last_name', 'full_name', 'email',
            'employee_code', 'role', 'effective_roles', 'phone',
            'company', 'company_name', 'company_industry_profile',
            'division', 'division_name', 'additional_divisions',
            'role_memberships',
            'specialties', 'is_field_worker',
            'preferred_language', 'avatar', 'is_active',
        ]

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.username

    def get_effective_roles(self, obj):
        return sorted(obj.effective_roles)


class UserMeSerializer(UserDetailSerializer):
    """Extended serializer for the /auth/me/ endpoint."""
    pass


class UserCreateUpdateSerializer(serializers.ModelSerializer):
    """Create/update users scoped to the requester's company.

    The Superintendent of a company uses this serializer to invite/edit their
    team. `company` is NOT writable — the viewset forces it to
    `request.user.company`. `role` cannot be PLATFORM_ADMIN.
    """

    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    specialties = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Specialty.objects.all(), required=False,
    )
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'password', 'email', 'first_name', 'last_name',
            'full_name', 'employee_code', 'role', 'division', 'phone',
            'specialties', 'is_field_worker', 'preferred_language', 'is_active',
        ]
        read_only_fields = ['id']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Scope `specialties` choices to the requester's company catalog.
        request = self.context.get('request')
        company_id = getattr(getattr(request, 'user', None), 'company_id', None)
        if company_id and 'specialties' in self.fields:
            self.fields['specialties'].child_relation.queryset = (
                Specialty.objects.filter(company_id=company_id)
            )

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.username

    def validate_password(self, value):
        if value:
            validate_password(value)
        return value

    def validate_role(self, value):
        if value == User.Role.PLATFORM_ADMIN:
            raise serializers.ValidationError(
                'El rol PLATFORM_ADMIN solo puede asignarlo un administrador de plataforma.',
            )
        if value not in ASSIGNABLE_ROLES:
            raise serializers.ValidationError('Rol no válido.')
        return value

    def validate_division(self, value):
        request = self.context.get('request')
        if value is None or request is None:
            return value
        user_company_id = getattr(request.user, 'company_id', None)
        if value.company_id != user_company_id:
            raise serializers.ValidationError(
                'La división debe pertenecer a tu empresa.',
            )
        return value

    def create(self, validated_data):
        password = validated_data.pop('password', None) or User.objects.make_random_password()
        specialties = validated_data.pop('specialties', [])
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        if specialties:
            user.specialties.set(specialties)
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        specialties = validated_data.pop('specialties', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        if specialties is not None:
            instance.specialties.set(specialties)
        return instance


class UserSetRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=User.Role.choices)

    def validate_role(self, value):
        if value == User.Role.PLATFORM_ADMIN:
            raise serializers.ValidationError(
                'El rol PLATFORM_ADMIN solo puede asignarlo un administrador de plataforma.',
            )
        if value not in ASSIGNABLE_ROLES:
            raise serializers.ValidationError('Rol no válido.')
        return value


class ShiftSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)

    class Meta:
        model = Shift
        fields = [
            'id', 'name', 'division', 'division_name',
            'start_time', 'end_time', 'days_on', 'days_off',
            'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_division(self, value):
        request = self.context.get('request')
        if request is None:
            return value
        user_company_id = getattr(request.user, 'company_id', None)
        if user_company_id and value.company_id != user_company_id:
            raise serializers.ValidationError(
                'La división debe pertenecer a tu empresa.',
            )
        return value

    def validate(self, attrs):
        start = attrs.get('start_time') or getattr(self.instance, 'start_time', None)
        end = attrs.get('end_time') or getattr(self.instance, 'end_time', None)
        if start is not None and end is not None and start == end:
            raise serializers.ValidationError({
                'end_time': 'La hora de término debe ser distinta a la de inicio.',
            })
        days_on = attrs.get('days_on', getattr(self.instance, 'days_on', 0))
        days_off = attrs.get('days_off', getattr(self.instance, 'days_off', 0))
        if days_on is not None and days_on < 0:
            raise serializers.ValidationError({'days_on': 'Debe ser cero o positivo.'})
        if days_off is not None and days_off < 0:
            raise serializers.ValidationError({'days_off': 'Debe ser cero o positivo.'})
        if (days_on or 0) + (days_off or 0) < 1:
            raise serializers.ValidationError({
                'days_on': 'La suma de días on y días off debe ser al menos 1.',
            })
        return attrs


# Kept for backward compatibility with any existing import; now an alias.
ShiftListSerializer = ShiftSerializer


SUPERVISOR_ROLES = (User.Role.SUPERVISOR, User.Role.SUPERINTENDENT)


class CrewAssignmentSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source='user.get_full_name', read_only=True)
    user_username = serializers.CharField(source='user.username', read_only=True)
    user_role = serializers.CharField(source='user.role', read_only=True)
    supervisor_name = serializers.CharField(source='supervisor.get_full_name', read_only=True, default=None)
    supervisor_username = serializers.CharField(source='supervisor.username', read_only=True, default=None)
    shift_name = serializers.CharField(source='shift.name', read_only=True)
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = CrewAssignment
        fields = [
            'id', 'user', 'user_name', 'user_username', 'user_role',
            'shift', 'shift_name',
            'supervisor', 'supervisor_name', 'supervisor_username',
            'start_date', 'end_date', 'notes', 'is_active',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def _user_company_id(self):
        request = self.context.get('request')
        return getattr(getattr(request, 'user', None), 'company_id', None)

    def validate_user(self, value):
        company_id = self._user_company_id()
        if company_id and value.company_id != company_id:
            raise serializers.ValidationError('El usuario debe pertenecer a tu empresa.')
        return value

    def validate_shift(self, value):
        company_id = self._user_company_id()
        if company_id and value.division.company_id != company_id:
            raise serializers.ValidationError('El turno debe pertenecer a tu empresa.')
        return value

    def validate_supervisor(self, value):
        if value is None:
            return value
        company_id = self._user_company_id()
        if company_id and value.company_id != company_id:
            raise serializers.ValidationError('El supervisor debe pertenecer a tu empresa.')
        if value.role not in SUPERVISOR_ROLES:
            raise serializers.ValidationError(
                'El supervisor debe tener rol SUPERVISOR o SUPERINTENDENT.',
            )
        return value

    def validate(self, attrs):
        start = attrs.get('start_date') or getattr(self.instance, 'start_date', None)
        end = attrs.get('end_date', getattr(self.instance, 'end_date', None))
        if start and end and end < start:
            raise serializers.ValidationError({
                'end_date': 'La fecha fin no puede ser anterior a la fecha inicio.',
            })

        # Invariant: a technician cannot hold two active crew assignments.
        user = attrs.get('user') or getattr(self.instance, 'user', None)
        if user is not None and end is None:
            overlap = CrewAssignment.objects.filter(
                user=user, end_date__isnull=True,
            )
            if self.instance is not None:
                overlap = overlap.exclude(pk=self.instance.pk)
            if overlap.exists():
                raise serializers.ValidationError({
                    'user': 'El técnico ya tiene una cuadrilla activa; termínala antes de asignar otra.',
                })
        return attrs
