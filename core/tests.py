from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from freezegun import freeze_time
from rest_framework import status
from rest_framework.test import APIRequestFactory, APITestCase, force_authenticate

from accounts.models import CrewAssignment, Shift, User
from assets.models import EquipmentDocument
from core.audit import clear_request, log_change, set_request
from core.models import Area, AuditLog, Company, Division
from core.permissions import IsPlannerOrAbove, IsSuperintendentOrAbove
from lubrication.models import OilAnalysisThreshold
from maintenance.models import MaintenanceType, WorkOrder
from predictive.models import (
    MeasurementPoint,
    PredictiveRouteExecution,
    ScadaAlarmConfig,
    ScadaReading,
)
from shutdowns.models import ExternalProvider


class PlatformAdminEndpointTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Seed Co', code='SEED')
        self.admin = User.objects.create_user(
            username='padmin',
            password='super-secret-123',
            role=User.Role.PLATFORM_ADMIN,
        )
        self.superintendent = User.objects.create_user(
            username='super',
            password='super-secret-123',
            company=self.company,
            role=User.Role.SUPERINTENDENT,
        )

    # --- happy path -------------------------------------------------------
    def test_platform_admin_can_create_company(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/v1/admin/companies/',
            {
                'code': 'NEWCO',
                'name': 'New Mining Co',
                'industry': 'MINING',
                'industry_profile': 'MINING_CRUSHING',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(Company.objects.filter(code='NEWCO').exists())

    def test_platform_admin_can_create_division_area_user(self):
        self.client.force_authenticate(self.admin)
        division = Division.objects.create(company=self.company, code='D1', name='Div 1')
        area_resp = self.client.post(
            '/api/v1/admin/areas/',
            {'division': str(division.id), 'code': 'A1', 'name': 'Area 1'},
            format='json',
        )
        self.assertEqual(area_resp.status_code, status.HTTP_201_CREATED, area_resp.data)
        self.assertTrue(Area.objects.filter(code='A1').exists())

        user_resp = self.client.post(
            '/api/v1/admin/users/',
            {
                'username': 'new_super',
                'password': 'DemoLocal2026!',
                'email': 'ns@example.com',
                'role': 'SUPERINTENDENT',
                'company': str(self.company.id),
            },
            format='json',
        )
        self.assertEqual(user_resp.status_code, status.HTTP_201_CREATED, user_resp.data)
        created = User.objects.get(username='new_super')
        self.assertTrue(created.check_password('DemoLocal2026!'))
        self.assertEqual(created.role, 'SUPERINTENDENT')

    def test_reset_password_action(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            f'/api/v1/admin/users/{self.superintendent.id}/reset-password/',
            {'password': 'BrandNew2026!'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.superintendent.refresh_from_db()
        self.assertTrue(self.superintendent.check_password('BrandNew2026!'))

    # --- permission denial ------------------------------------------------
    def test_superintendent_cannot_access_admin_endpoints(self):
        self.client.force_authenticate(self.superintendent)
        for url in (
            '/api/v1/admin/companies/',
            '/api/v1/admin/divisions/',
            '/api/v1/admin/areas/',
            '/api/v1/admin/users/',
        ):
            response = self.client.get(url)
            self.assertEqual(
                response.status_code,
                status.HTTP_403_FORBIDDEN,
                f'{url} should be forbidden for non-platform-admin (got {response.status_code})',
            )

    def test_anonymous_cannot_access_admin_endpoints(self):
        response = self.client.get('/api/v1/admin/companies/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class HealthCheckEndpointTests(APITestCase):
    """Endpoint público /api/v1/health/ usado por Docker / load balancers."""

    # settings_test uses CELERY_BROKER_URL='memory://', which redis.from_url rejects
    # before the ping mock applies; force a redis:// URL for this test.
    @override_settings(CELERY_BROKER_URL='redis://localhost:6379/0')
    def test_health_reports_redis_ok_when_ping_succeeds(self):
        with mock.patch('redis.Redis.ping', return_value=True):
            response = self.client.get('/api/v1/health/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['database'], 'ok')
        self.assertEqual(data['redis'], 'ok')

    def test_health_reports_redis_unavailable_when_ping_fails(self):
        import redis as redis_pkg
        with mock.patch(
            'redis.Redis.ping',
            side_effect=redis_pkg.ConnectionError('broker down'),
        ):
            response = self.client.get('/api/v1/health/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['redis'], 'unavailable')


class AuditLogTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Audit Co', code='AUDIT')
        self.superintendent = User.objects.create_user(
            username='audit_sup',
            password='super-secret-123',
            company=self.company,
            role=User.Role.SUPERINTENDENT,
        )
        self.client.force_authenticate(self.superintendent)

    def test_create_company_writes_audit_entry(self):
        pre = AuditLog.objects.filter(entity_type='Company').count()
        Company.objects.create(name='New Tenant', code='NEWT')
        post = AuditLog.objects.filter(entity_type='Company').count()
        self.assertEqual(post, pre + 1)

    def test_update_records_diff(self):
        division = Division.objects.create(company=self.company, name='Orig', code='O1')
        AuditLog.objects.filter(entity_id=str(division.id)).delete()
        division.name = 'Renombrada'
        division.save()
        entry = AuditLog.objects.filter(entity_type='Division', entity_id=str(division.id), action='UPDATE').first()
        self.assertIsNotNone(entry)
        self.assertIn('name', entry.changes)
        self.assertEqual(entry.changes['name']['to'], 'Renombrada')

    def test_admin_overview_endpoint(self):
        admin = User.objects.create_user(
            username='ov_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.get('/api/v1/admin/overview/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('counts', response.data)
        self.assertIn('tenants', response.data)
        self.assertIn('health', response.data)
        self.assertIn('activity', response.data)
        self.assertGreaterEqual(response.data['counts']['companies'], 1)

    def test_admin_overview_denied_for_non_admin(self):
        response = self.client.get('/api/v1/admin/overview/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_tenant_detail_endpoint(self):
        admin = User.objects.create_user(
            username='td_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.get(f'/api/v1/admin/tenants/{self.company.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['code'], self.company.code)
        self.assertIn('stats', response.data)
        self.assertIn('users', response.data)

    def test_tenant_bootstrap_creates_company_division_and_admin(self):
        admin = User.objects.create_user(
            username='boot_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.post(
            '/api/v1/admin/tenants/bootstrap/',
            {
                'company_code': 'NEW01',
                'company_name': 'Nuevo Cliente Minera',
                'industry': 'MINING',
                'industry_profile': 'MINING_CRUSHING',
                'division_code': 'PLT01',
                'division_name': 'Planta Principal',
                'area_codes': [
                    {'code': 'CHP', 'name': 'Chancado Primario'},
                    {'code': 'CHS', 'name': 'Chancado Secundario'},
                ],
                'admin_username': 'new_super',
                'admin_email': 'super@example.com',
                'admin_first_name': 'Super',
                'admin_last_name': 'Nuevo',
                'admin_password': 'TempPass2026!',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(Company.objects.filter(code='NEW01').exists())
        self.assertTrue(Division.objects.filter(code='PLT01').exists())
        self.assertEqual(Area.objects.filter(division__code='PLT01').count(), 2)
        new_user = User.objects.get(username='new_super')
        self.assertEqual(new_user.role, User.Role.SUPERINTENDENT)
        self.assertTrue(new_user.check_password('TempPass2026!'))

    def test_tenant_bootstrap_rolls_back_on_duplicate_code(self):
        Company.objects.create(code='DUPBT', name='Existing')
        admin = User.objects.create_user(
            username='boot_admin2', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        initial_users = User.objects.count()
        response = self.client.post(
            '/api/v1/admin/tenants/bootstrap/',
            {
                'company_code': 'DUPBT', 'company_name': 'x',
                'division_code': 'D', 'division_name': 'D',
                'admin_username': 'boot_user', 'admin_email': 'x@example.com',
                'admin_password': 'TempPass2026!',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(User.objects.count(), initial_users)

    def test_impersonate_endpoint_returns_tokens(self):
        admin = User.objects.create_user(
            username='imp_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.post(f'/api/v1/admin/users/{self.superintendent.id}/impersonate/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertEqual(response.data['target_user']['username'], self.superintendent.username)

    def test_impersonate_rejects_other_admin(self):
        admin1 = User.objects.create_user(
            username='imp_a1', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        admin2 = User.objects.create_user(
            username='imp_a2', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin1)
        response = self.client.post(f'/api/v1/admin/users/{admin2.id}/impersonate/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_export_tenant_returns_zip(self):
        admin = User.objects.create_user(
            username='exp_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.get(f'/api/v1/admin/tenants/{self.company.id}/export/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'application/zip')
        self.assertTrue(response.content.startswith(b'PK'))  # ZIP magic bytes

    def test_audit_endpoint_scoped_to_company(self):
        other = Company.objects.create(name='Other', code='OTHER')
        Division.objects.create(company=self.company, name='Mia', code='MIA')
        Division.objects.create(company=other, name='Ajena', code='AJE')
        response = self.client.get('/api/v1/audit-log/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        labels = [row['entity_label'] for row in response.data['results']]
        # Our division should appear, other company's should not
        mine = any('MIA' in label for label in labels)
        theirs = any('AJE' in label for label in labels)
        self.assertTrue(mine)
        self.assertFalse(theirs)


class RoleTierPermissionTests(TestCase):
    """Unit tests for IsSuperintendentOrAbove / IsPlannerOrAbove."""

    def setUp(self):
        self.factory = APIRequestFactory()
        self.company = Company.objects.create(name='Perm Co', code='PERMC')

        def make(role, *, is_superuser=False, company=None):
            return User.objects.create_user(
                username=f'perm_{role.lower()}{"_su" if is_superuser else ""}',
                password='DemoLocal2026!',
                role=role,
                company=company,
                is_superuser=is_superuser,
            )

        self.superuser = make('PLATFORM_ADMIN', is_superuser=True)
        self.platform_admin = make('PLATFORM_ADMIN', company=self.company)
        self.superintendent = make('SUPERINTENDENT', company=self.company)
        self.planner = make('PLANNER', company=self.company)
        self.supervisor = make('SUPERVISOR', company=self.company)
        self.technician = make('TECHNICIAN', company=self.company)
        self.viewer = make('VIEWER', company=self.company)

    def _has_permission(self, permission_cls, user):
        from django.contrib.auth.models import AnonymousUser
        request = self.factory.get('/')
        request.user = user if user is not None else AnonymousUser()
        return permission_cls().has_permission(request, view=None)

    def test_superintendent_or_above_allows_expected_roles(self):
        perm = IsSuperintendentOrAbove
        self.assertTrue(self._has_permission(perm, self.superuser))
        self.assertTrue(self._has_permission(perm, self.platform_admin))
        self.assertTrue(self._has_permission(perm, self.superintendent))

    def test_superintendent_or_above_blocks_lower_roles(self):
        perm = IsSuperintendentOrAbove
        for user in (self.planner, self.supervisor, self.technician, self.viewer):
            self.assertFalse(
                self._has_permission(perm, user),
                f'{user.role} should be blocked by IsSuperintendentOrAbove',
            )

    def test_superintendent_or_above_blocks_anonymous(self):
        self.assertFalse(self._has_permission(IsSuperintendentOrAbove, None))

    def test_planner_or_above_allows_expected_roles(self):
        perm = IsPlannerOrAbove
        self.assertTrue(self._has_permission(perm, self.superuser))
        self.assertTrue(self._has_permission(perm, self.platform_admin))
        self.assertTrue(self._has_permission(perm, self.superintendent))
        self.assertTrue(self._has_permission(perm, self.planner))

    def test_planner_or_above_blocks_lower_roles(self):
        perm = IsPlannerOrAbove
        for user in (self.supervisor, self.technician, self.viewer):
            self.assertFalse(
                self._has_permission(perm, user),
                f'{user.role} should be blocked by IsPlannerOrAbove',
            )

    def test_planner_or_above_blocks_anonymous(self):
        self.assertFalse(self._has_permission(IsPlannerOrAbove, None))


class MultiRolePermissionTests(TestCase):
    """1.B.3 — IsSuperintendentOrAbove / IsPlannerOrAbove / IsSupervisorOrAbove
    must consult `User.effective_roles`, not just `user.role`.
    """

    def setUp(self):
        from accounts.models import UserRoleMembership
        self.factory = APIRequestFactory()
        self.company = Company.objects.create(name='Multi Co', code='MULTI')
        self.UserRoleMembership = UserRoleMembership

        # Primary SUPERVISOR — would not pass IsPlannerOrAbove on its own.
        self.user = User.objects.create_user(
            username='multi_sup', password='DemoLocal2026!',
            role=User.Role.SUPERVISOR, company=self.company,
        )

    def _has_permission(self, permission_cls, user):
        request = self.factory.get('/')
        request.user = user
        return permission_cls().has_permission(request, view=None)

    def test_user_with_additional_role_passes_permission_check(self):
        # Without membership: SUPERVISOR cannot pass IsPlannerOrAbove.
        self.assertFalse(self._has_permission(IsPlannerOrAbove, self.user))

        # Grant active PLANNER membership — now must pass.
        self.UserRoleMembership.objects.create(
            user=self.user, role=User.Role.PLANNER,
        )
        self.assertTrue(self._has_permission(IsPlannerOrAbove, self.user))

    @freeze_time('2026-05-04T12:00:00Z')
    def test_expired_membership_does_not_grant_access(self):
        from datetime import date, timedelta
        self.UserRoleMembership.objects.create(
            user=self.user, role=User.Role.PLANNER,
            valid_from=date.today() - timedelta(days=10),
            valid_until=date.today() - timedelta(days=1),
        )
        self.assertFalse(self._has_permission(IsPlannerOrAbove, self.user))

    def test_membership_grants_superintendent_tier(self):
        # SUPERVISOR with SUPERINTENDENT additional role passes
        # IsSuperintendentOrAbove (the highest tier below PLATFORM_ADMIN).
        self.UserRoleMembership.objects.create(
            user=self.user, role=User.Role.SUPERINTENDENT,
        )
        self.assertTrue(
            self._has_permission(IsSuperintendentOrAbove, self.user),
        )


class LogChangeHelperTests(TestCase):
    """Unit tests for core.audit.log_change."""

    def setUp(self):
        self.company = Company.objects.create(name='Audit Helper Co', code='AUDHLP')
        self.user = User.objects.create_user(
            username='audit_helper_user',
            password='DemoLocal2026!',
            company=self.company,
            role=User.Role.SUPERINTENDENT,
        )
        self.division = Division.objects.create(
            company=self.company, code='LCD', name='Log Change Division',
        )
        # Drop signal-generated entries so the helper's contribution is isolated.
        AuditLog.objects.filter(entity_id=str(self.division.id)).delete()

    def tearDown(self):
        clear_request()

    def test_log_change_creates_audit_entry_without_request(self):
        log_change(self.division, 'UPDATE', changes={'name': {'from': 'X', 'to': 'Y'}})

        entry = AuditLog.objects.get(
            entity_id=str(self.division.id), action='UPDATE',
        )
        self.assertEqual(entry.entity_type, 'Division')
        self.assertEqual(entry.changes, {'name': {'from': 'X', 'to': 'Y'}})
        self.assertEqual(entry.company_id, self.company.id)
        self.assertIsNone(entry.user)
        self.assertIsNone(entry.ip_address)

    def test_log_change_uses_threadlocal_request_for_user_and_ip(self):
        factory = APIRequestFactory()
        request = factory.post('/', HTTP_X_FORWARDED_FOR='203.0.113.42, 10.0.0.1')
        request.user = self.user
        set_request(request)
        try:
            log_change(
                self.division, 'UPDATE',
                changes={'role': {'from': 'VIEWER', 'to': 'PLANNER'}},
            )
        finally:
            clear_request()

        entry = AuditLog.objects.filter(
            entity_id=str(self.division.id),
            action='UPDATE',
            changes__role__to='PLANNER',
        ).get()
        self.assertEqual(entry.user_id, self.user.id)
        self.assertEqual(entry.ip_address, '203.0.113.42')


class SeedChancadoSmokeTest(TestCase):
    """Stage D upgrade — smoke-tests the extended demo seed.

    Running the seed is expensive (creates ~1k rows across all apps) but it
    is the only way to guarantee that --reset stays idempotent and that every
    entity block Etapa D requires is actually populated. Kept in a single test
    so the cost is paid once.
    """

    def test_reset_completes_cleanly_and_populates_stages_2_to_8(self):
        call_command('seed_chancado_demo', reset=True, verbosity=0)

        company = Company.objects.get(code='MDN')

        # Stage 2 — shifts.
        self.assertGreaterEqual(
            Shift.objects.filter(division__company=company).count(), 2,
            'seed must create at least 2 shifts for the demo.',
        )
        # Stage 3 — crews.
        self.assertGreaterEqual(
            CrewAssignment.objects.filter(user__company=company).count(), 3,
            'seed must create at least 3 crew assignments.',
        )
        # Stage 4 — oil analysis thresholds (Etapa D additive).
        self.assertGreaterEqual(
            OilAnalysisThreshold.objects.filter(lubricant__company=company).count(), 3,
            'seed must create oil analysis thresholds for the main lubricant.',
        )
        # Stage 5 — at least one RANGE measurement point + HIGH_HIGH SCADA config.
        self.assertTrue(
            MeasurementPoint.objects.filter(
                equipment__area__division__company=company,
                alarm_type=MeasurementPoint.AlarmType.RANGE,
            ).exists(),
            'seed must create a RANGE measurement point.',
        )
        self.assertTrue(
            ScadaAlarmConfig.objects.filter(
                equipment__area__division__company=company,
                alarm_type=ScadaAlarmConfig.AlarmType.HIGH_HIGH,
            ).exists(),
            'seed must create a HIGH_HIGH SCADA alarm config.',
        )
        # Stage 6 — extra catalog entries.
        self.assertGreaterEqual(
            ExternalProvider.objects.filter(company=company).count(), 6,
            'seed must create the extra hydraulic provider.',
        )
        # Stage 8 — documents + predictive executions.
        self.assertGreaterEqual(
            EquipmentDocument.objects.filter(
                equipment__area__division__company=company,
            ).count(), 4,
            'seed must attach a manual PDF stub to each critical asset.',
        )
        self.assertGreaterEqual(
            PredictiveRouteExecution.objects.filter(
                route__division__company=company,
                status=PredictiveRouteExecution.Status.COMPLETED,
            ).count(), 3,
            'seed must record at least 3 completed predictive executions.',
        )
        # Etapa B upgrade — enough corrective closed WOs to populate the Pareto.
        corrective_closed = WorkOrder.objects.filter(
            company=company,
            status=WorkOrder.Status.CLOSED,
            maintenance_type__startswith='CM_',
            failure_code__isnull=False,
        )
        self.assertGreaterEqual(
            corrective_closed.count(), 15,
            'seed must create at least 15 corrective CLOSED WOs with failure_code '
            'so the failure-mode Pareto is not empty in the demo.',
        )
        # Etapa C upgrade — sample SCADA readings so the tab is not empty on load.
        self.assertGreaterEqual(
            ScadaReading.objects.filter(
                equipment__area__division__company=company,
                source='SEED',
            ).count(), 20,
            'seed must create sample SCADA readings for the demo.',
        )


class WaterUtilityProfileTests(TestCase):
    """Etapa SAN — perfil sanitaria + tenant Aguas del Valle Demo."""

    def test_company_can_be_created_with_water_utility_profile(self):
        company = Company.objects.create(
            name='Aguas del Valle Demo Test',
            code='AUS-TEST',
            industry=Company.Industry.WATER_SANITATION,
            industry_profile=Company.IndustryProfile.WATER_UTILITY,
        )
        self.assertEqual(company.industry, 'WATER_SANITATION')
        self.assertEqual(company.industry_profile, 'WATER_UTILITY')

    def test_water_utility_is_in_industry_profile_choices(self):
        choices = dict(Company.IndustryProfile.choices)
        self.assertIn('WATER_UTILITY', choices)

    def test_water_sanitation_is_in_industry_choices(self):
        choices = dict(Company.Industry.choices)
        self.assertIn('WATER_SANITATION', choices)


class SeedSanitariaSmokeTests(TestCase):
    """Etapa SAN — smoke test del comando seed_sanitaria_demo."""

    def test_seed_sanitaria_demo_runs_clean(self):
        from assets.models import Equipment
        call_command('seed_sanitaria_demo', '--reset', '--code', 'AUS-SMOKE')
        company = Company.objects.get(code='AUS-SMOKE')
        self.assertEqual(company.industry_profile, 'WATER_UTILITY')
        self.assertEqual(company.industry, 'WATER_SANITATION')
        # 4 localidades como Divisions.
        self.assertEqual(Division.objects.filter(company=company).count(), 4)
        # ≥100 equipos (template × 4 localidades).
        eq_count = Equipment.objects.filter(area__division__company=company).count()
        self.assertGreaterEqual(eq_count, 100,
            f'Seed sanitaria debe crear ≥100 equipos, encontrados: {eq_count}')
        # 5 alertas storyline.
        from core.models import Alert
        self.assertEqual(
            Alert.objects.filter(company=company, is_resolved=False).count(),
            5,
        )
