"""Platform-admin CRUD endpoints (bootstrap for multi-tenant setup).

Protected by `IsPlatformAdmin`. These endpoints are cross-tenant: they let a
platform admin create/edit companies, divisions, areas and users without being
scoped to a specific company.
"""
from __future__ import annotations

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import connection
from django.db.models import Count, Q
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Specialty, User
from core.models import Area, AuditLog, Company, Division
from core.permissions import IsPlatformAdmin


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------

class AdminCompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = [
            'id', 'code', 'name', 'industry', 'industry_profile',
            'timezone', 'language', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class AdminDivisionSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source='company.name', read_only=True)

    class Meta:
        model = Division
        fields = [
            'id', 'company', 'company_name', 'code', 'name',
            'location_description', 'latitude', 'longitude', 'is_active',
        ]
        read_only_fields = ['id']


class AdminAreaSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)

    class Meta:
        model = Area
        fields = [
            'id', 'division', 'division_name', 'code', 'name', 'description',
        ]
        read_only_fields = ['id']


class AdminUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    specialties = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Specialty.objects.all(), required=False,
    )
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'password', 'email', 'first_name', 'last_name',
            'full_name', 'employee_code', 'role', 'company', 'division',
            'specialties', 'phone', 'is_field_worker', 'preferred_language',
            'is_active',
        ]
        read_only_fields = ['id']

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.username

    def validate(self, attrs):
        # Specialties must belong to the user's target company; PLATFORM_ADMIN
        # cannot mix catalogs across tenants.
        specialties = attrs.get('specialties') or []
        company = attrs.get('company') or getattr(self.instance, 'company', None)
        if specialties and company is not None:
            mismatched = [s for s in specialties if s.company_id != company.id]
            if mismatched:
                raise serializers.ValidationError({
                    'specialties': 'All specialties must belong to the user’s company.',
                })
        return attrs

    def validate_password(self, value):
        if value:
            validate_password(value)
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


class PasswordResetSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)

    def validate_password(self, value):
        validate_password(value)
        return value


# ---------------------------------------------------------------------------
# ViewSets
# ---------------------------------------------------------------------------

class AdminCompanyViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsPlatformAdmin]
    serializer_class = AdminCompanySerializer
    queryset = Company.objects.all().order_by('name')


class AdminDivisionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsPlatformAdmin]
    serializer_class = AdminDivisionSerializer
    queryset = Division.objects.select_related('company').all().order_by('name')
    filterset_fields = ['company']


class AdminAreaViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsPlatformAdmin]
    serializer_class = AdminAreaSerializer
    queryset = Area.objects.select_related('division', 'division__company').all().order_by('name')
    filterset_fields = ['division', 'division__company']

    def get_queryset(self):
        qs = super().get_queryset()
        company_id = self.request.query_params.get('company')
        if company_id:
            qs = qs.filter(division__company_id=company_id)
        return qs


class AdminUserViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsPlatformAdmin]
    serializer_class = AdminUserSerializer
    queryset = User.objects.select_related('company', 'division').prefetch_related('specialties').all().order_by('username')
    filterset_fields = ['company', 'role', 'is_active']

    @action(detail=True, methods=['post'], url_path='reset-password')
    def reset_password(self, request, pk=None):
        user = self.get_object()
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data['password'])
        user.save(update_fields=['password'])
        return Response({'status': 'ok'}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Overview endpoint (platform-wide stats + health + recent activity)
# ---------------------------------------------------------------------------

def _check_database() -> bool:
    try:
        connection.ensure_connection()
        return True
    except Exception:
        return False


def _check_redis() -> bool:
    try:
        import redis
        redis.from_url(
            settings.CELERY_BROKER_URL,
            socket_connect_timeout=3,
        ).ping()
        return True
    except Exception:
        return False


def _check_celery() -> bool:
    try:
        from sentinel_cmms.celery import app as celery_app
        stats = celery_app.control.inspect(timeout=1).stats() or {}
        return bool(stats)
    except Exception:
        return False


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsPlatformAdmin])
def admin_overview_view(request):
    """Cross-tenant counters + system health + recent activity feed."""
    from assets.models import Equipment
    from inventory.models import SparePart
    from maintenance.models import MaintenancePlan, WorkOrder
    from sap_connector.models import SapConfiguration

    # Global counts
    companies_total = Company.objects.count()
    users_total = User.objects.filter(is_active=True).count()
    equipment_total = Equipment.objects.count()
    wo_in_progress = WorkOrder.objects.filter(
        status__in=['REQUESTED', 'PLANNED', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
    ).count()

    # Per-company breakdown
    tenants = []
    for company in Company.objects.annotate(
        users_count=Count('users', distinct=True),
        divisions_count=Count('divisions', distinct=True),
    ).order_by('name'):
        tenants.append({
            'id': str(company.id),
            'code': company.code,
            'name': company.name,
            'industry_profile': company.industry_profile,
            'users_count': company.users_count,
            'divisions_count': company.divisions_count,
            'equipment_count': Equipment.objects.filter(
                area__division__company_id=company.id,
            ).count(),
            'work_orders_open': WorkOrder.objects.filter(
                company_id=company.id,
                status__in=['REQUESTED', 'PLANNED', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
            ).count(),
            'spare_parts_count': SparePart.objects.filter(company_id=company.id).count(),
            'plans_count': MaintenancePlan.objects.filter(company_id=company.id).count(),
        })

    # System health
    health = {
        'database': 'ok' if _check_database() else 'error',
        'redis': 'ok' if _check_redis() else 'error',
        'celery': 'ok' if _check_celery() else 'warning',
        'sap_mode': 'mock' if SapConfiguration.objects.filter(enabled=False).count() == SapConfiguration.objects.count() else 'real',
        'sap_configs': SapConfiguration.objects.count(),
    }

    # Recent activity (audit log feed)
    recent_logs = AuditLog.objects.select_related('user', 'company').order_by('-created_at')[:15]
    activity = [
        {
            'id': str(log.id),
            'action': log.action,
            'entity_type': log.entity_type,
            'entity_label': log.entity_label,
            'user': log.user.username if log.user else None,
            'company_code': log.company.code if log.company else None,
            'created_at': log.created_at.isoformat(),
        }
        for log in recent_logs
    ]

    return Response({
        'counts': {
            'companies': companies_total,
            'users': users_total,
            'equipment': equipment_total,
            'work_orders_open': wo_in_progress,
        },
        'tenants': tenants,
        'health': health,
        'activity': activity,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated, IsPlatformAdmin])
def admin_tenant_detail_view(request, pk):
    """Read-only view of a single tenant's data (for admin debugging/support)."""
    from assets.models import Equipment
    from inventory.models import SparePart
    from maintenance.models import MaintenancePlan, WorkOrder

    try:
        company = Company.objects.get(pk=pk)
    except Company.DoesNotExist:
        return Response({'detail': 'Empresa no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

    users = User.objects.filter(company=company).order_by('username').values(
        'id', 'username', 'first_name', 'last_name', 'role', 'is_active',
    )
    users_data = [
        {
            'id': str(u['id']),
            'username': u['username'],
            'full_name': f"{u['first_name']} {u['last_name']}".strip() or u['username'],
            'role': u['role'],
            'is_active': u['is_active'],
        }
        for u in users
    ]

    divisions = list(
        Division.objects.filter(company=company).values('id', 'code', 'name', 'is_active')
    )
    for d in divisions:
        d['id'] = str(d['id'])

    equipment_qs = Equipment.objects.filter(
        area__division__company=company,
    ).select_related('area').order_by('code')
    equipment_data = [
        {
            'id': str(eq.id),
            'code': eq.code,
            'name': eq.name,
            'criticality': eq.criticality,
            'status': eq.status,
            'area_name': eq.area.name if eq.area else None,
        }
        for eq in equipment_qs
    ]

    wos_open_qs = WorkOrder.objects.filter(
        company=company,
        status__in=['REQUESTED', 'PLANNED', 'SCHEDULED', 'IN_PROGRESS', 'ON_HOLD'],
    ).order_by('-created_at')[:100]
    wos_data = [
        {
            'id': str(wo.id),
            'number': wo.number,
            'title': wo.title,
            'status': wo.status,
            'priority': wo.priority,
        }
        for wo in wos_open_qs
    ]

    plans_qs = MaintenancePlan.objects.filter(company=company).order_by('code')
    plans_data = [
        {
            'id': str(p.id),
            'code': p.code,
            'name': p.name,
            'maintenance_type': p.maintenance_type,
            'is_active': p.is_active,
        }
        for p in plans_qs
    ]

    stats = {
        'users_count': len(users_data),
        'divisions_count': len(divisions),
        'areas_count': Area.objects.filter(division__company=company).count(),
        'equipment_count': len(equipment_data),
        'work_orders_total': WorkOrder.objects.filter(company=company).count(),
        'work_orders_open': len(wos_data),
        'plans_count': len(plans_data),
        'spare_parts_count': SparePart.objects.filter(company=company).count(),
    }

    return Response({
        'id': str(company.id),
        'code': company.code,
        'name': company.name,
        'industry': company.industry,
        'industry_profile': company.industry_profile,
        'timezone': company.timezone,
        'language': company.language,
        'users': users_data,
        'divisions': divisions,
        'equipment': equipment_data,
        'work_orders_open': wos_data,
        'plans': plans_data,
        'stats': stats,
    })


# ---------------------------------------------------------------------------
# Tenant bootstrap wizard + CSV import
# ---------------------------------------------------------------------------

class TenantBootstrapSerializer(serializers.Serializer):
    company_code = serializers.CharField(max_length=20)
    company_name = serializers.CharField(max_length=200)
    industry = serializers.ChoiceField(choices=Company.Industry.choices, default='MINING')
    industry_profile = serializers.ChoiceField(
        choices=Company.IndustryProfile.choices, default='MINING_CRUSHING',
    )
    timezone = serializers.CharField(max_length=50, default='America/Santiago')
    language = serializers.CharField(max_length=5, default='es')
    division_code = serializers.CharField(max_length=20)
    division_name = serializers.CharField(max_length=200)
    area_codes = serializers.ListField(
        child=serializers.DictField(), required=False, default=list,
    )
    admin_username = serializers.CharField(max_length=150)
    admin_email = serializers.EmailField()
    admin_first_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    admin_last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    admin_password = serializers.CharField(min_length=8)

    def validate_company_code(self, code):
        if Company.objects.filter(code=code).exists():
            raise serializers.ValidationError('Ya existe una empresa con este código.')
        return code

    def validate_admin_username(self, username):
        if User.objects.filter(username=username).exists():
            raise serializers.ValidationError('Ya existe un usuario con este nombre.')
        return username


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsPlatformAdmin])
def admin_tenant_bootstrap_view(request):
    """Create a company, one default division, its areas and the first
    SUPERINTENDENT user in a single atomic request."""
    from django.db import transaction

    serializer = TenantBootstrapSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    with transaction.atomic():
        company = Company.objects.create(
            code=data['company_code'],
            name=data['company_name'],
            industry=data['industry'],
            industry_profile=data['industry_profile'],
            timezone=data['timezone'],
            language=data['language'],
        )
        division = Division.objects.create(
            company=company,
            code=data['division_code'],
            name=data['division_name'],
        )
        created_areas = []
        for area_spec in data.get('area_codes') or []:
            code = area_spec.get('code') or area_spec.get('area_code')
            name = area_spec.get('name') or area_spec.get('area_name')
            if not code or not name:
                continue
            area = Area.objects.create(division=division, code=code, name=name)
            created_areas.append(area)

        admin_user = User.objects.create_user(
            username=data['admin_username'],
            email=data['admin_email'],
            password=data['admin_password'],
            first_name=data['admin_first_name'],
            last_name=data['admin_last_name'],
            company=company,
            division=division,
            role=User.Role.SUPERINTENDENT,
        )

    return Response({
        'company': {'id': str(company.id), 'code': company.code, 'name': company.name},
        'division': {'id': str(division.id), 'code': division.code, 'name': division.name},
        'areas': [{'id': str(a.id), 'code': a.code, 'name': a.name} for a in created_areas],
        'admin_user': {'id': str(admin_user.id), 'username': admin_user.username},
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsPlatformAdmin])
def admin_import_equipment_csv_view(request, pk):
    """Bulk import equipment for a tenant from a CSV file.

    Expected columns: code, name, area_code, brand, model, criticality, system_category (optional)
    Runs inside a single transaction — any error rolls back the whole batch.
    """
    from django.db import transaction
    from assets.models import Equipment, SystemCategory
    import csv
    import io

    try:
        company = Company.objects.get(pk=pk)
    except Company.DoesNotExist:
        return Response({'detail': 'Empresa no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

    upload = request.FILES.get('file')
    if not upload:
        return Response({'detail': 'No se recibió archivo CSV.'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        content = upload.read().decode('utf-8-sig')
    except UnicodeDecodeError:
        return Response({'detail': 'El archivo debe estar codificado en UTF-8.'}, status=status.HTTP_400_BAD_REQUEST)

    reader = csv.DictReader(io.StringIO(content))
    required = {'code', 'name', 'area_code'}
    if not required.issubset(set(reader.fieldnames or [])):
        return Response(
            {'detail': f'Columnas requeridas faltantes. Esperado: {", ".join(required)}'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    areas_by_code = {
        a.code: a for a in Area.objects.filter(division__company=company)
    }
    categories_by_name = {
        c.name: c for c in SystemCategory.objects.filter(company=company)
    }

    errors: list[dict] = []
    rows_to_create: list[Equipment] = []
    seen_codes: set[str] = set()

    for line_num, row in enumerate(reader, start=2):
        row = {k: (v or '').strip() for k, v in row.items()}
        code = row.get('code')
        name = row.get('name')
        area_code = row.get('area_code')

        if not code or not name or not area_code:
            errors.append({'line': line_num, 'error': 'code, name y area_code son obligatorios'})
            continue
        if code in seen_codes:
            errors.append({'line': line_num, 'error': f'código duplicado en el archivo: {code}'})
            continue
        if Equipment.objects.filter(code=code).exists():
            errors.append({'line': line_num, 'error': f'código ya existe en la base: {code}'})
            continue
        if area_code not in areas_by_code:
            errors.append({'line': line_num, 'error': f'área {area_code} no pertenece a la empresa'})
            continue

        criticality = (row.get('criticality') or 'C_GENERAL').upper()
        if criticality not in [c.value for c in Equipment.Criticality]:
            criticality = Equipment.Criticality.C_GENERAL

        system_cat_name = row.get('system_category') or ''
        system_category = categories_by_name.get(system_cat_name) if system_cat_name else None

        rows_to_create.append(Equipment(
            area=areas_by_code[area_code],
            name=name,
            code=code,
            brand=row.get('brand', ''),
            model=row.get('model', ''),
            criticality=criticality,
            status='OPERATIONAL',
            system_category=system_category,
            qr_code=f'QR-{code}',
        ))
        seen_codes.add(code)

    if errors:
        return Response(
            {'errors': errors, 'would_create': len(rows_to_create)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        Equipment.objects.bulk_create(rows_to_create)

    return Response({'created': len(rows_to_create)}, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Impersonation (support tool)
# ---------------------------------------------------------------------------

@api_view(['POST'])
@permission_classes([IsAuthenticated, IsPlatformAdmin])
def admin_impersonate_view(request, pk):
    """Issue a JWT pair for the target user on behalf of a PLATFORM_ADMIN.

    The refresh token carries an `impersonated_by` claim so the audit trail
    can always tell it's not a regular login. TTL is short (15 min) on the
    access token for safety.
    """
    from datetime import timedelta
    from rest_framework_simplejwt.tokens import RefreshToken

    try:
        target = User.objects.get(pk=pk)
    except User.DoesNotExist:
        return Response({'detail': 'Usuario no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

    if target.role == 'PLATFORM_ADMIN':
        return Response(
            {'detail': 'No se puede impersonar otro administrador de plataforma.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not target.is_active:
        return Response({'detail': 'El usuario está inactivo.'}, status=status.HTTP_400_BAD_REQUEST)

    refresh = RefreshToken.for_user(target)
    refresh['impersonated_by'] = str(request.user.id)
    refresh['impersonated_by_username'] = request.user.username
    # Shorten access token TTL to 15 minutes for the impersonation session.
    access = refresh.access_token
    access.set_exp(lifetime=timedelta(minutes=15))
    access['impersonated_by'] = str(request.user.id)
    access['impersonated_by_username'] = request.user.username

    # Record in audit log
    from .models import AuditLog
    AuditLog.objects.create(
        company_id=target.company_id,
        user=request.user,
        action='UPDATE',
        entity_type='User',
        entity_id=str(target.id),
        entity_label=f'IMPERSONATE {target.username}',
        changes={'impersonated': {'from': request.user.username, 'to': target.username}},
    )

    return Response({
        'access': str(access),
        'refresh': str(refresh),
        'target_user': {
            'id': str(target.id),
            'username': target.username,
            'full_name': target.get_full_name() or target.username,
            'role': target.role,
            'company_id': str(target.company_id) if target.company_id else None,
        },
    })


# ---------------------------------------------------------------------------
# Tenant export (ZIP with JSON data + README)
# ---------------------------------------------------------------------------

@api_view(['GET'])
@permission_classes([IsAuthenticated, IsPlatformAdmin])
def admin_export_tenant_view(request, pk):
    """Return a ZIP containing all the tenant's operational data as JSON.

    Useful for GDPR-like requests, manual backups and tenant offboarding.
    """
    from django.http import HttpResponse
    from django.core.serializers.json import DjangoJSONEncoder
    from assets.models import Equipment
    from inventory.models import SparePart, StockLevel, StockMovement, Warehouse
    from maintenance.models import MaintenancePlan, WorkOrder
    import io
    import json
    import zipfile
    from datetime import datetime

    try:
        company = Company.objects.get(pk=pk)
    except Company.DoesNotExist:
        return Response({'detail': 'Empresa no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

    def dump(queryset, fields: list[str]):
        return [
            {f: getattr(obj, f, None) for f in fields}
            for obj in queryset
        ]

    manifest = {
        'exported_at': datetime.utcnow().isoformat() + 'Z',
        'exported_by': request.user.username,
        'company_code': company.code,
        'company_name': company.name,
        'sentinel_version': '2026.04',
    }

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('manifest.json', json.dumps(manifest, indent=2))
        zf.writestr('README.txt', (
            f'Export for {company.code} — {company.name}\n'
            f'Generated {manifest["exported_at"]} by {request.user.username}\n\n'
            'This archive contains a JSON dump of the tenant operational data. '
            'Import it back with `python manage.py loaddata` after adjusting '
            'FK references, or use it for compliance / backup purposes.\n'
        ))

        # Core
        zf.writestr('company.json', json.dumps({
            'id': str(company.id), 'code': company.code, 'name': company.name,
            'industry': company.industry, 'industry_profile': company.industry_profile,
            'timezone': company.timezone, 'language': company.language,
        }, indent=2))

        divisions = list(Division.objects.filter(company=company).values())
        zf.writestr('divisions.json', json.dumps(divisions, indent=2, cls=DjangoJSONEncoder))

        areas = list(Area.objects.filter(division__company=company).values())
        zf.writestr('areas.json', json.dumps(areas, indent=2, cls=DjangoJSONEncoder))

        users = list(User.objects.filter(company=company).values(
            'id', 'username', 'email', 'first_name', 'last_name', 'role', 'is_active',
        ))
        zf.writestr('users.json', json.dumps(users, indent=2, cls=DjangoJSONEncoder))

        # Assets
        equipment = list(Equipment.objects.filter(area__division__company=company).values())
        zf.writestr('equipment.json', json.dumps(equipment, indent=2, cls=DjangoJSONEncoder))

        # Maintenance
        plans = list(MaintenancePlan.objects.filter(company=company).values())
        zf.writestr('maintenance_plans.json', json.dumps(plans, indent=2, cls=DjangoJSONEncoder))

        wos = list(WorkOrder.objects.filter(company=company).values())
        zf.writestr('work_orders.json', json.dumps(wos, indent=2, cls=DjangoJSONEncoder))

        # Inventory
        parts = list(SparePart.objects.filter(company=company).values())
        zf.writestr('spare_parts.json', json.dumps(parts, indent=2, cls=DjangoJSONEncoder))

        warehouses = list(Warehouse.objects.filter(division__company=company).values())
        zf.writestr('warehouses.json', json.dumps(warehouses, indent=2, cls=DjangoJSONEncoder))

        stock = list(StockLevel.objects.filter(spare_part__company=company).values())
        zf.writestr('stock_levels.json', json.dumps(stock, indent=2, cls=DjangoJSONEncoder))

        movements = list(StockMovement.objects.filter(spare_part__company=company).values())
        zf.writestr('stock_movements.json', json.dumps(movements, indent=2, cls=DjangoJSONEncoder))

        # Audit
        audit = list(AuditLog.objects.filter(company=company).values(
            'action', 'entity_type', 'entity_id', 'entity_label', 'changes', 'created_at',
        ))
        zf.writestr('audit_log.json', json.dumps(audit, indent=2, cls=DjangoJSONEncoder))

    response = HttpResponse(buffer.getvalue(), content_type='application/zip')
    response['Content-Disposition'] = f'attachment; filename="{company.code}_export_{datetime.utcnow().strftime("%Y%m%d")}.zip"'
    return response
