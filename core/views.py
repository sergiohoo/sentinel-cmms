from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from core.permissions import HasCompanyAccess, IsPlatformAdminOrHasCompany

from rest_framework import serializers as drf_serializers

from .models import Alert, Area, AuditLog, Company, Division
from .serializers import (
    AlertSerializer,
    AreaDetailSerializer,
    AreaListSerializer,
    CompanyDetailSerializer,
    CompanyListSerializer,
    DivisionDetailSerializer,
    DivisionListSerializer,
)


class AuditLogSerializer(drf_serializers.ModelSerializer):
    user_name = drf_serializers.CharField(source='user.get_full_name', read_only=True, default=None)
    user_username = drf_serializers.CharField(source='user.username', read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = [
            'id', 'action', 'entity_type', 'entity_id', 'entity_label',
            'changes', 'user', 'user_name', 'user_username',
            'ip_address', 'created_at',
        ]


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsPlatformAdminOrHasCompany]
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.none()
    filterset_fields = ['action', 'entity_type', 'user']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return AuditLog.objects.none()
        user = self.request.user
        qs = AuditLog.objects.select_related('user', 'company').all()
        if getattr(user, 'role', None) == 'PLATFORM_ADMIN':
            # Admin can optionally filter by a specific company via ?company=<id>
            company_filter = self.request.query_params.get('company')
            if company_filter:
                qs = qs.filter(company_id=company_filter)
        else:
            qs = qs.filter(company=user.company_id)
        entity_id = self.request.query_params.get('entity_id')
        if entity_id:
            qs = qs.filter(entity_id=entity_id)
        return qs[:500]


class CompanyViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = Company.objects.none()

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return CompanyDetailSerializer
        return CompanyListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Company.objects.none()
        return Company.objects.filter(id=self.request.user.company_id)


class DivisionViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = Division.objects.none()

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return DivisionDetailSerializer
        return DivisionListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Division.objects.none()
        qs = Division.objects.filter(company=self.request.user.company_id)
        # If the user is scoped to one or more divisions (primary + additional),
        # restrict to those. Users without any division (e.g. SUPERINTENDENT or
        # company-wide roles) see all divisions of their company.
        authorized = self.request.user.authorized_division_ids
        if authorized:
            qs = qs.filter(id__in=authorized)
        return qs.select_related('company')


class AreaViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [HasCompanyAccess]
    queryset = Area.objects.none()

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return AreaDetailSerializer
        return AreaListSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Area.objects.none()
        qs = Area.objects.filter(division__company=self.request.user.company_id)
        division_id = self.request.query_params.get('division')
        if division_id:
            qs = qs.filter(division_id=division_id)
        return qs.select_related('division')


class AlertViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [HasCompanyAccess]
    serializer_class = AlertSerializer
    queryset = Alert.objects.none()
    filterset_fields = ['category', 'severity', 'is_resolved']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Alert.objects.none()
        return Alert.objects.filter(
            company=self.request.user.company_id,
        ).select_related('equipment')

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        alert = self.get_object()
        alert.is_resolved = True
        alert.resolved_by = request.user
        alert.resolved_at = timezone.now()
        alert.save(update_fields=['is_resolved', 'resolved_by', 'resolved_at'])
        return Response(AlertSerializer(alert).data)

    @action(detail=True, methods=['post'])
    def read(self, request, pk=None):
        alert = self.get_object()
        alert.is_read = True
        alert.save(update_fields=['is_read'])
        return Response(AlertSerializer(alert).data)
