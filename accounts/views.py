import logging

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.response import Response
from core.audit import log_change
from core.permissions import (
    HasCompanyAccess,
    IsPlannerOrAbove,
    IsPlatformAdminOrHasCompany,
    IsSuperintendentOrAbove,
)
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .models import CrewAssignment, Shift, User, UserDivisionMembership, UserRoleMembership
from .serializers import (
    CrewAssignmentSerializer,
    ShiftSerializer,
    UserCreateUpdateSerializer,
    UserDetailSerializer,
    UserDivisionMembershipSerializer,
    UserListSerializer,
    UserMeSerializer,
    UserRoleMembershipSerializer,
    UserSetRoleSerializer,
)

logger = logging.getLogger(__name__)


class AuthBurstThrottle(AnonRateThrottle):
    scope = 'auth'


class AuthenticatedAuthThrottle(UserRateThrottle):
    scope = 'auth_user'


class SecureTokenObtainPairView(TokenObtainPairView):
    throttle_classes = [AuthBurstThrottle]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        username = request.data.get('username', '')
        if response.status_code == status.HTTP_200_OK:
            logger.info('JWT login succeeded for username=%s', username)
        else:
            logger.warning('JWT login failed for username=%s', username)
        return response


class SecureTokenRefreshView(TokenRefreshView):
    throttle_classes = [AuthBurstThrottle]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code != status.HTTP_200_OK:
            logger.warning('JWT refresh failed for remote request.')
        return response


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


@extend_schema(responses=UserMeSerializer)
@api_view(['GET'])
@permission_classes([IsPlatformAdminOrHasCompany])
def me_view(request):
    serializer = UserMeSerializer(request.user)
    return Response(serializer.data)


@extend_schema(
    request=LogoutSerializer,
    responses={200: {'type': 'object', 'properties': {'detail': {'type': 'string'}}}},
)
@api_view(['POST'])
@permission_classes([IsPlatformAdminOrHasCompany])
@throttle_classes([AuthenticatedAuthThrottle])
def logout_view(request):
    serializer = LogoutSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        RefreshToken(serializer.validated_data['refresh']).blacklist()
    except TokenError:
        logger.warning('Logout attempted with invalid refresh token for user_id=%s', request.user.id)
        return Response(
            {'detail': 'Invalid or expired refresh token.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    logger.info('Refresh token blacklisted for user_id=%s', request.user.id)
    return Response({'detail': 'Logged out successfully.'}, status=status.HTTP_200_OK)


class UserViewSet(viewsets.ModelViewSet):
    """Team management scoped to the authenticated user's company.

    Read actions (list/retrieve) require company membership. Mutations
    (create/update/destroy/set-role) require at least SUPERINTENDENT.
    Destroy is a soft-delete: the user is deactivated, not deleted, to
    preserve referential integrity across work orders, crew assignments,
    audit logs, etc.
    """

    queryset = User.objects.none()

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        # Listing additional divisions/roles is read; adding/removing is mutation.
        if self.action in ('divisions', 'roles') and self.request.method == 'GET':
            return [HasCompanyAccess()]
        return [IsSuperintendentOrAbove()]

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return UserDetailSerializer
        if self.action in ('create', 'update', 'partial_update'):
            return UserCreateUpdateSerializer
        if self.action == 'set_role':
            return UserSetRoleSerializer
        return UserListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return User.objects.none()
        company_id = self.request.user.company_id
        base = User.objects.filter(company=company_id)
        # List defaults to active users only to keep the tenant sidebar tidy;
        # mutations/detail views need to see inactive ones too for reactivation.
        if self.action == 'list':
            if self.request.query_params.get('include_inactive') != 'true':
                base = base.filter(is_active=True)
        role = self.request.query_params.get('role')
        if role:
            base = base.filter(role=role)
        division = self.request.query_params.get('division')
        if division:
            base = base.filter(division_id=division)
        return base.select_related('company', 'division').prefetch_related('specialties')

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)

    def perform_update(self, serializer):
        # `company` is not in the serializer's writable fields, but enforce
        # explicitly just in case a subclass ever exposes it.
        serializer.save(company=serializer.instance.company)

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise serializers.ValidationError(
                {'detail': 'No puedes desactivar tu propio usuario.'},
            )
        if not instance.is_active:
            return
        instance.is_active = False
        instance.save(update_fields=['is_active'])

    @action(detail=True, methods=['post'], url_path='set-role')
    def set_role(self, request, pk=None):
        target = self.get_object()
        serializer = UserSetRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_role = serializer.validated_data['role']
        old_role = target.role
        if new_role == old_role:
            return Response(UserDetailSerializer(target).data, status=status.HTTP_200_OK)
        target.role = new_role
        target.save(update_fields=['role'])
        log_change(
            target, 'UPDATE',
            changes={'role': {'from': old_role, 'to': new_role}},
        )
        return Response(UserDetailSerializer(target).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get', 'post'], url_path='divisions')
    def divisions(self, request, pk=None):
        """List or add additional-division memberships for a user.

        GET: anyone with company access; returns all memberships.
        POST: SUPERINTENDENT+ only (enforced by get_permissions). Body:
            {"division": <uuid>, "valid_from"?, "valid_until"?, "notes"?}.
        """
        target = self.get_object()
        if request.method == 'GET':
            memberships = target.division_memberships.select_related(
                'division', 'granted_by',
            ).all()
            return Response(
                UserDivisionMembershipSerializer(memberships, many=True).data,
            )

        # POST — add membership
        serializer = UserDivisionMembershipSerializer(
            data=request.data, context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        division = serializer.validated_data['division']
        if division.company_id != target.company_id:
            raise serializers.ValidationError({
                'division': 'La división y el usuario deben pertenecer a la misma empresa.',
            })
        if target.division_id == division.id:
            raise serializers.ValidationError({
                'division': 'Esta es la división primaria del usuario; no se vincula como adicional.',
            })
        if UserDivisionMembership.objects.filter(user=target, division=division).exists():
            raise serializers.ValidationError({
                'division': 'El usuario ya tiene esta división vinculada.',
            })
        membership = UserDivisionMembership.objects.create(
            user=target,
            division=division,
            granted_by=request.user,
            valid_from=serializer.validated_data.get('valid_from'),
            valid_until=serializer.validated_data.get('valid_until'),
            notes=serializer.validated_data.get('notes', '') or '',
        )
        log_change(target, 'UPDATE', changes={
            'additional_divisions:add': {'division': str(division.id)},
        })
        return Response(
            UserDivisionMembershipSerializer(membership).data,
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=True, methods=['delete'],
        url_path=r'divisions/(?P<membership_id>[0-9a-f-]{36})',
    )
    def remove_division(self, request, pk=None, membership_id=None):
        target = self.get_object()
        membership = UserDivisionMembership.objects.filter(
            user=target, id=membership_id,
        ).first()
        if not membership:
            return Response(
                {'detail': 'Vínculo no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        division_id = str(membership.division_id)
        membership.delete()
        log_change(target, 'UPDATE', changes={
            'additional_divisions:remove': {'division': division_id},
        })
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['get', 'post'], url_path='roles')
    def roles(self, request, pk=None):
        """List or add additional-role memberships for a user.

        GET: anyone with company access; returns all memberships.
        POST: SUPERINTENDENT+ only (enforced by get_permissions). Body:
            {"role": <code>, "valid_from"?, "valid_until"?, "notes"?}.
        """
        target = self.get_object()
        if request.method == 'GET':
            memberships = target.role_memberships.select_related(
                'granted_by',
            ).all()
            return Response(
                UserRoleMembershipSerializer(memberships, many=True).data,
            )

        # POST — add membership
        serializer = UserRoleMembershipSerializer(
            data=request.data, context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        role = serializer.validated_data['role']
        if role == target.role:
            raise serializers.ValidationError({
                'role': 'Este es el rol primario del usuario; no se vincula como adicional.',
            })
        # Reject overlapping open membership for the same role.
        if UserRoleMembership.objects.filter(
            user=target, role=role, valid_until__isnull=True,
        ).exists():
            raise serializers.ValidationError({
                'role': 'El usuario ya tiene este rol adicional vigente.',
            })
        membership = UserRoleMembership.objects.create(
            user=target,
            role=role,
            granted_by=request.user,
            valid_from=serializer.validated_data.get('valid_from')
                or timezone.localdate(),
            valid_until=serializer.validated_data.get('valid_until'),
            notes=serializer.validated_data.get('notes', '') or '',
        )
        log_change(target, 'UPDATE', changes={
            'additional_roles:add': {'role': role},
        })
        return Response(
            UserRoleMembershipSerializer(membership).data,
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=True, methods=['delete'],
        url_path=r'roles/(?P<membership_id>[0-9a-f-]{36})',
    )
    def remove_role(self, request, pk=None, membership_id=None):
        """Revoke an additional-role membership by setting `valid_until=today`.

        Hard-delete only when the membership has not yet started; otherwise
        we keep the row for audit and just close the validity window so
        `User.effective_roles` excludes it from today onward.
        """
        target = self.get_object()
        membership = UserRoleMembership.objects.filter(
            user=target, id=membership_id,
        ).first()
        if not membership:
            return Response(
                {'detail': 'Membership no encontrado.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        role_code = membership.role
        today = timezone.localdate()
        if membership.valid_from and membership.valid_from > today:
            # Not yet active — safe to hard-delete.
            membership.delete()
        else:
            membership.valid_until = today
            membership.save(update_fields=['valid_until'])
        log_change(target, 'UPDATE', changes={
            'additional_roles:remove': {'role': role_code},
        })
        return Response(status=status.HTTP_204_NO_CONTENT)


class ShiftViewSet(viewsets.ModelViewSet):
    """Shift catalog scoped to the authenticated user's company.

    Soft-delete semantics: DELETE sets `is_active=False` rather than
    removing the row, so CrewAssignments (stage 3) can still reference
    historical shifts without dangling FKs.
    """

    serializer_class = ShiftSerializer
    queryset = Shift.objects.none()

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsSuperintendentOrAbove()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Shift.objects.none()
        company_id = self.request.user.company_id
        qs = Shift.objects.filter(division__company_id=company_id)
        if self.action == 'list':
            if self.request.query_params.get('include_inactive') != 'true':
                qs = qs.filter(is_active=True)
        division = self.request.query_params.get('division')
        if division:
            qs = qs.filter(division_id=division)
        return qs.select_related('division')

    def perform_destroy(self, instance):
        if not instance.is_active:
            return
        instance.is_active = False
        instance.save(update_fields=['is_active', 'updated_at'])


class CrewAssignmentViewSet(viewsets.ModelViewSet):
    """Crew assignment matrix scoped to the authenticated user's company.

    DELETE is a soft-terminate: it sets `end_date` to today rather than
    removing the row, so the historical assignment remains auditable.
    """

    serializer_class = CrewAssignmentSerializer
    queryset = CrewAssignment.objects.none()

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [HasCompanyAccess()]
        return [IsPlannerOrAbove()]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return CrewAssignment.objects.none()
        company_id = self.request.user.company_id
        qs = CrewAssignment.objects.filter(user__company_id=company_id)

        is_active_param = self.request.query_params.get('is_active')
        if is_active_param == 'true':
            qs = qs.filter(end_date__isnull=True)
        elif is_active_param == 'false':
            qs = qs.filter(end_date__isnull=False)

        shift = self.request.query_params.get('shift')
        if shift:
            qs = qs.filter(shift_id=shift)
        supervisor = self.request.query_params.get('supervisor')
        if supervisor:
            qs = qs.filter(supervisor_id=supervisor)
        user = self.request.query_params.get('user')
        if user:
            qs = qs.filter(user_id=user)

        return qs.select_related('user', 'shift', 'shift__division', 'supervisor')

    def perform_destroy(self, instance):
        from django.utils import timezone
        if instance.end_date is not None:
            return
        instance.end_date = timezone.now().date()
        instance.save(update_fields=['end_date', 'updated_at'])
