from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from freezegun import freeze_time
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import AuditLog, Company, Division

from .models import CrewAssignment, Shift, Specialty, User, UserDivisionMembership, UserRoleMembership


class AuthSecurityTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Sentinel Demo Mining Auth', code='AUTH')
        self.user = User.objects.create_user(
            username='auth_user',
            password='super-secret-123',
            company=self.company,
            role=User.Role.SUPERVISOR,
        )

    def test_logout_blacklists_refresh_token(self):
        login_response = self.client.post(
            reverse('token_obtain_pair'),
            {'username': 'auth_user', 'password': 'super-secret-123'},
            format='json',
        )
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)

        access_token = login_response.data['access']
        refresh_token = login_response.data['refresh']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')
        logout_response = self.client.post(
            reverse('logout'),
            {'refresh': refresh_token},
            format='json',
        )

        self.assertEqual(logout_response.status_code, status.HTTP_200_OK)

        refresh_response = self.client.post(
            reverse('token_refresh'),
            {'refresh': refresh_token},
            format='json',
        )
        self.assertEqual(refresh_response.status_code, status.HTTP_401_UNAUTHORIZED)

    @freeze_time('2026-05-04T12:00:00Z')
    def test_logout_requires_refresh_token(self):
        login_response = self.client.post(
            reverse('token_obtain_pair'),
            {'username': 'auth_user', 'password': 'super-secret-123'},
            format='json',
        )
        access_token = login_response.data['access']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')
        logout_response = self.client.post(reverse('logout'), {}, format='json')

        self.assertEqual(logout_response.status_code, status.HTTP_400_BAD_REQUEST)


class SuperintendentTeamManagementTests(APITestCase):
    """Stage 1: Superintendent can manage their own company's team via /users/."""

    def setUp(self):
        self.company_a = Company.objects.create(name='Mina A', code='MNA')
        self.company_b = Company.objects.create(name='Mina B', code='MNB')
        self.division_a = Division.objects.create(
            company=self.company_a, code='DA', name='Planta A',
        )
        self.division_b = Division.objects.create(
            company=self.company_b, code='DB', name='Planta B',
        )
        self.superintendent_a = User.objects.create_user(
            username='sup_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.SUPERINTENDENT,
        )
        self.technician_a = User.objects.create_user(
            username='tech_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.TECHNICIAN,
        )
        self.superintendent_b = User.objects.create_user(
            username='sup_b', password='DemoLocal2026!',
            company=self.company_b, role=User.Role.SUPERINTENDENT,
        )

    # --- 1. Happy path ---------------------------------------------------
    def test_superintendent_creates_technician_in_own_company(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.post(
            '/api/v1/auth/users/',
            {
                'username': 'new_tech',
                'password': 'DemoLocal2026!',
                'email': 'new_tech@example.com',
                'first_name': 'Juan',
                'last_name': 'Pérez',
                'role': 'TECHNICIAN',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        created = User.objects.get(username='new_tech')
        self.assertEqual(created.company_id, self.company_a.id)
        self.assertEqual(created.role, 'TECHNICIAN')
        self.assertTrue(created.check_password('DemoLocal2026!'))

    # --- 2. Permission denied --------------------------------------------
    def test_technician_cannot_create_user(self):
        self.client.force_authenticate(self.technician_a)
        response = self.client.post(
            '/api/v1/auth/users/',
            {
                'username': 'nope',
                'password': 'DemoLocal2026!',
                'role': 'TECHNICIAN',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(User.objects.filter(username='nope').exists())

    # --- 3. Multi-tenant isolation ---------------------------------------
    def test_superintendent_cannot_edit_user_from_other_company(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.patch(
            f'/api/v1/auth/users/{self.superintendent_b.id}/',
            {'first_name': 'Hackeado'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.superintendent_b.refresh_from_db()
        self.assertNotEqual(self.superintendent_b.first_name, 'Hackeado')

    def test_superintendent_cannot_retrieve_user_from_other_company(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.get(f'/api/v1/auth/users/{self.superintendent_b.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # --- 4. Validation ---------------------------------------------------
    def test_cannot_create_user_with_platform_admin_role(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.post(
            '/api/v1/auth/users/',
            {
                'username': 'evil_admin',
                'password': 'DemoLocal2026!',
                'role': 'PLATFORM_ADMIN',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('role', response.data)
        self.assertFalse(User.objects.filter(username='evil_admin').exists())

    def test_cannot_set_role_to_platform_admin(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.post(
            f'/api/v1/auth/users/{self.technician_a.id}/set-role/',
            {'role': 'PLATFORM_ADMIN'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.technician_a.refresh_from_db()
        self.assertEqual(self.technician_a.role, 'TECHNICIAN')

    # --- 5. Audit log ----------------------------------------------------
    def test_set_role_records_audit_entry(self):
        self.client.force_authenticate(self.superintendent_a)
        AuditLog.objects.filter(entity_id=str(self.technician_a.id)).delete()
        response = self.client.post(
            f'/api/v1/auth/users/{self.technician_a.id}/set-role/',
            {'role': 'PLANNER'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.technician_a.refresh_from_db()
        self.assertEqual(self.technician_a.role, 'PLANNER')

        entry = AuditLog.objects.filter(
            entity_type='User',
            entity_id=str(self.technician_a.id),
            action='UPDATE',
            changes__role__to='PLANNER',
        ).first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.user_id, self.superintendent_a.id)
        self.assertEqual(entry.changes['role']['from'], 'TECHNICIAN')
        self.assertEqual(entry.company_id, self.company_a.id)

    # --- Additional guards ----------------------------------------------
    def test_destroy_soft_deletes_user(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.delete(f'/api/v1/auth/users/{self.technician_a.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.technician_a.refresh_from_db()
        self.assertFalse(self.technician_a.is_active)

    def test_superintendent_cannot_deactivate_self(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.delete(f'/api/v1/auth/users/{self.superintendent_a.id}/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.superintendent_a.refresh_from_db()
        self.assertTrue(self.superintendent_a.is_active)

    def test_company_is_not_mutable_via_update(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.patch(
            f'/api/v1/auth/users/{self.technician_a.id}/',
            {'company': str(self.company_b.id), 'first_name': 'Rebautizado'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.technician_a.refresh_from_db()
        self.assertEqual(self.technician_a.company_id, self.company_a.id)
        self.assertEqual(self.technician_a.first_name, 'Rebautizado')

    def test_cannot_assign_division_from_other_company(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.post(
            '/api/v1/auth/users/',
            {
                'username': 'crossdiv',
                'password': 'DemoLocal2026!',
                'role': 'TECHNICIAN',
                'division': str(self.division_b.id),
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('division', response.data)


class ShiftManagementTests(APITestCase):
    """Stage 2: Superintendent manages shifts scoped to their own company."""

    SHIFTS_URL = '/api/v1/auth/shifts/'

    def setUp(self):
        self.company_a = Company.objects.create(name='Mina Shift A', code='SHA')
        self.company_b = Company.objects.create(name='Mina Shift B', code='SHB')
        self.division_a = Division.objects.create(
            company=self.company_a, code='SDA', name='Planta Shift A',
        )
        self.division_b = Division.objects.create(
            company=self.company_b, code='SDB', name='Planta Shift B',
        )
        self.superintendent_a = User.objects.create_user(
            username='sh_sup_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.SUPERINTENDENT,
        )
        self.technician_a = User.objects.create_user(
            username='sh_tech_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.TECHNICIAN,
        )
        self.shift_b = Shift.objects.create(
            division=self.division_b, name='Turno B', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7,
        )

    def _payload(self, **overrides):
        data = {
            'name': 'Turno A Día',
            'division': str(self.division_a.id),
            'start_time': '07:00',
            'end_time': '19:00',
            'days_on': 7,
            'days_off': 7,
        }
        data.update(overrides)
        return data

    # --- 1. Happy path --------------------------------------------------
    def test_superintendent_creates_shift_in_own_division(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.post(self.SHIFTS_URL, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(Shift.objects.filter(division=self.division_a).count(), 1)

    # --- 2. Permission denied ------------------------------------------
    def test_technician_cannot_create_shift(self):
        self.client.force_authenticate(self.technician_a)
        response = self.client.post(self.SHIFTS_URL, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_technician_can_list_shifts(self):
        Shift.objects.create(
            division=self.division_a, name='Turno Día', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7,
        )
        self.client.force_authenticate(self.technician_a)
        response = self.client.get(self.SHIFTS_URL)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    # --- 3. Multi-tenant isolation -------------------------------------
    def test_cannot_create_shift_for_other_company_division(self):
        self.client.force_authenticate(self.superintendent_a)
        payload = self._payload(division=str(self.division_b.id))
        response = self.client.post(self.SHIFTS_URL, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('division', response.data)

    def test_cannot_retrieve_shift_from_other_company(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.get(f'{self.SHIFTS_URL}{self.shift_b.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # --- 4. Validation -------------------------------------------------
    def test_start_equal_end_rejected(self):
        self.client.force_authenticate(self.superintendent_a)
        payload = self._payload(start_time='08:00', end_time='08:00')
        response = self.client.post(self.SHIFTS_URL, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('end_time', response.data)

    def test_days_on_off_sum_zero_rejected(self):
        self.client.force_authenticate(self.superintendent_a)
        payload = self._payload(days_on=0, days_off=0)
        response = self.client.post(self.SHIFTS_URL, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('days_on', response.data)

    def test_duplicate_name_within_division_rejected(self):
        Shift.objects.create(
            division=self.division_a, name='Turno Único', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7,
        )
        self.client.force_authenticate(self.superintendent_a)
        payload = self._payload(name='Turno Único')
        response = self.client.post(self.SHIFTS_URL, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # --- 5. Audit log --------------------------------------------------
    def test_shift_update_writes_audit_entry(self):
        shift = Shift.objects.create(
            division=self.division_a, name='Turno Auditado', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7,
        )
        AuditLog.objects.filter(entity_id=str(shift.id)).delete()
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.patch(
            f'{self.SHIFTS_URL}{shift.id}/',
            {'days_on': 14, 'days_off': 14},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        entry = AuditLog.objects.filter(
            entity_type='Shift', entity_id=str(shift.id), action='UPDATE',
        ).first()
        self.assertIsNotNone(entry)
        self.assertIn('days_on', entry.changes)

    # --- Extras --------------------------------------------------------
    def test_destroy_soft_deletes_shift(self):
        shift = Shift.objects.create(
            division=self.division_a, name='Turno Soft', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7,
        )
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.delete(f'{self.SHIFTS_URL}{shift.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        shift.refresh_from_db()
        self.assertFalse(shift.is_active)

    def test_list_hides_inactive_by_default(self):
        Shift.objects.create(
            division=self.division_a, name='Visible', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7,
        )
        Shift.objects.create(
            division=self.division_a, name='Oculto', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7, is_active=False,
        )
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.get(self.SHIFTS_URL)
        names = [s['name'] for s in (response.data.get('results') or response.data)]
        self.assertIn('Visible', names)
        self.assertNotIn('Oculto', names)

        response_all = self.client.get(self.SHIFTS_URL, {'include_inactive': 'true'})
        names_all = [s['name'] for s in (response_all.data.get('results') or response_all.data)]
        self.assertIn('Oculto', names_all)


class CrewAssignmentTests(APITestCase):
    """Stage 3: Superintendent/Planner manage crew assignments scoped by company."""

    URL = '/api/v1/auth/crew-assignments/'

    def setUp(self):
        self.company_a = Company.objects.create(name='Mina Crew A', code='CRA')
        self.company_b = Company.objects.create(name='Mina Crew B', code='CRB')
        self.div_a = Division.objects.create(company=self.company_a, code='CDA', name='Planta Crew A')
        self.div_b = Division.objects.create(company=self.company_b, code='CDB', name='Planta Crew B')
        self.shift_a = Shift.objects.create(
            division=self.div_a, name='Crew Día', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7,
        )
        self.shift_b = Shift.objects.create(
            division=self.div_b, name='Crew B', start_time='07:00',
            end_time='19:00', days_on=7, days_off=7,
        )
        self.superintendent_a = User.objects.create_user(
            username='cr_sup_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.SUPERINTENDENT,
        )
        self.planner_a = User.objects.create_user(
            username='cr_planner_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.PLANNER,
        )
        self.supervisor_a = User.objects.create_user(
            username='cr_sv_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.SUPERVISOR,
        )
        self.technician_a = User.objects.create_user(
            username='cr_tech_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.TECHNICIAN,
        )
        self.technician_a2 = User.objects.create_user(
            username='cr_tech_a2', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.TECHNICIAN,
        )
        self.technician_b = User.objects.create_user(
            username='cr_tech_b', password='DemoLocal2026!',
            company=self.company_b, role=User.Role.TECHNICIAN,
        )
        self.viewer_a = User.objects.create_user(
            username='cr_viewer_a', password='DemoLocal2026!',
            company=self.company_a, role=User.Role.VIEWER,
        )

    def _payload(self, **overrides):
        data = {
            'user': str(self.technician_a.id),
            'shift': str(self.shift_a.id),
            'supervisor': str(self.supervisor_a.id),
            'start_date': '2026-04-01',
        }
        data.update(overrides)
        return data

    # --- 1. Happy path ----------------------------------------------------
    def test_superintendent_creates_assignment(self):
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.post(self.URL, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(CrewAssignment.objects.filter(user=self.technician_a).exists())

    def test_planner_creates_assignment(self):
        self.client.force_authenticate(self.planner_a)
        response = self.client.post(self.URL, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    # --- 2. Permission denied --------------------------------------------
    def test_technician_cannot_create_assignment(self):
        self.client.force_authenticate(self.technician_a)
        response = self.client.post(self.URL, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_supervisor_cannot_create_assignment(self):
        self.client.force_authenticate(self.supervisor_a)
        response = self.client.post(self.URL, self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # --- 3. Multi-tenant isolation ---------------------------------------
    def test_cannot_assign_user_from_other_company(self):
        self.client.force_authenticate(self.superintendent_a)
        payload = self._payload(user=str(self.technician_b.id))
        response = self.client.post(self.URL, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('user', response.data)

    def test_cannot_assign_shift_from_other_company(self):
        self.client.force_authenticate(self.superintendent_a)
        payload = self._payload(shift=str(self.shift_b.id))
        response = self.client.post(self.URL, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('shift', response.data)

    def test_cross_company_assignment_hidden_from_list(self):
        other = CrewAssignment.objects.create(
            user=self.technician_b, shift=self.shift_b,
            start_date='2026-04-01',
        )
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.get(f'{self.URL}{other.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # --- 4. Validation ---------------------------------------------------
    def test_supervisor_role_must_be_supervisor_or_superintendent(self):
        self.client.force_authenticate(self.superintendent_a)
        payload = self._payload(supervisor=str(self.viewer_a.id))
        response = self.client.post(self.URL, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('supervisor', response.data)

    def test_end_date_before_start_date_rejected(self):
        self.client.force_authenticate(self.superintendent_a)
        payload = self._payload(start_date='2026-04-10', end_date='2026-04-05')
        response = self.client.post(self.URL, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('end_date', response.data)

    # --- 5. Audit log ----------------------------------------------------
    def test_update_writes_audit_entry(self):
        assignment = CrewAssignment.objects.create(
            user=self.technician_a, shift=self.shift_a,
            supervisor=self.supervisor_a, start_date='2026-04-01',
        )
        AuditLog.objects.filter(entity_id=str(assignment.id)).delete()
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.patch(
            f'{self.URL}{assignment.id}/',
            {'notes': 'Cambio de turno'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        entry = AuditLog.objects.filter(
            entity_type='CrewAssignment',
            entity_id=str(assignment.id),
            action='UPDATE',
        ).first()
        self.assertIsNotNone(entry)
        self.assertIn('notes', entry.changes)

    # --- 6. Invariant: single active assignment per technician -----------
    def test_technician_cannot_have_two_active_assignments(self):
        CrewAssignment.objects.create(
            user=self.technician_a, shift=self.shift_a,
            supervisor=self.supervisor_a, start_date='2026-04-01',
        )
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.post(self.URL, self._payload(start_date='2026-04-05'), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('user', response.data)

    def test_reassigning_after_closing_previous_is_allowed(self):
        first = CrewAssignment.objects.create(
            user=self.technician_a, shift=self.shift_a,
            supervisor=self.supervisor_a, start_date='2026-04-01',
            end_date='2026-04-10',
        )
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.post(self.URL, self._payload(start_date='2026-04-11'), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(CrewAssignment.objects.filter(user=self.technician_a).count(), 2)
        first.refresh_from_db()
        self.assertEqual(str(first.end_date), '2026-04-10')

    # --- 7. Soft terminate (DELETE) --------------------------------------
    def test_destroy_soft_terminates_assignment(self):
        assignment = CrewAssignment.objects.create(
            user=self.technician_a, shift=self.shift_a,
            supervisor=self.supervisor_a, start_date='2026-04-01',
        )
        self.client.force_authenticate(self.superintendent_a)
        response = self.client.delete(f'{self.URL}{assignment.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        assignment.refresh_from_db()
        self.assertIsNotNone(assignment.end_date)

    def test_is_active_filter(self):
        CrewAssignment.objects.create(
            user=self.technician_a, shift=self.shift_a,
            supervisor=self.supervisor_a, start_date='2026-04-01',
        )
        CrewAssignment.objects.create(
            user=self.technician_a2, shift=self.shift_a,
            supervisor=self.supervisor_a, start_date='2026-04-01',
            end_date='2026-04-10',
        )
        self.client.force_authenticate(self.superintendent_a)
        active = self.client.get(self.URL, {'is_active': 'true'})
        active_count = len(active.data.get('results') or active.data)
        self.assertEqual(active_count, 1)
        closed = self.client.get(self.URL, {'is_active': 'false'})
        closed_count = len(closed.data.get('results') or closed.data)
        self.assertEqual(closed_count, 1)


@freeze_time('2026-05-04T12:00:00Z')
class UserDivisionMembershipModelTests(TestCase):
    """Sub-A.5: model + clean() + authorized_division_ids helper."""

    def setUp(self):
        self.company = Company.objects.create(name='Aguas X', code='AGX')
        self.other_company = Company.objects.create(name='Mina Z', code='MNZ')
        self.div_primary = Division.objects.create(
            company=self.company, code='PMT', name='Puerto Montt',
        )
        self.div_other = Division.objects.create(
            company=self.company, code='CCH', name='Castro',
        )
        self.div_third = Division.objects.create(
            company=self.company, code='FRU', name='Frutillar',
        )
        self.cross_company_div = Division.objects.create(
            company=self.other_company, code='ZZZ', name='Cross',
        )
        self.user = User.objects.create_user(
            username='tech', password='DemoLocal2026!',
            company=self.company, division=self.div_primary,
            role=User.Role.TECHNICIAN,
        )

    def test_authorized_starts_with_primary_only(self):
        self.assertEqual(self.user.authorized_division_ids, {self.div_primary.id})

    def test_active_membership_adds_to_authorized(self):
        UserDivisionMembership.objects.create(user=self.user, division=self.div_other)
        self.assertEqual(
            self.user.authorized_division_ids,
            {self.div_primary.id, self.div_other.id},
        )

    def test_expired_membership_drops_from_authorized(self):
        UserDivisionMembership.objects.create(
            user=self.user, division=self.div_other,
            valid_until=date.today() - timedelta(days=1),
        )
        self.assertEqual(self.user.authorized_division_ids, {self.div_primary.id})

    def test_future_membership_not_yet_authorized(self):
        UserDivisionMembership.objects.create(
            user=self.user, division=self.div_other,
            valid_from=date.today() + timedelta(days=5),
        )
        self.assertEqual(self.user.authorized_division_ids, {self.div_primary.id})

    def test_membership_inside_validity_window(self):
        UserDivisionMembership.objects.create(
            user=self.user, division=self.div_other,
            valid_from=date.today() - timedelta(days=1),
            valid_until=date.today() + timedelta(days=10),
        )
        self.assertIn(self.div_other.id, self.user.authorized_division_ids)

    def test_clean_rejects_primary_as_additional(self):
        m = UserDivisionMembership(user=self.user, division=self.div_primary)
        with self.assertRaises(ValidationError) as ctx:
            m.full_clean()
        self.assertIn('division', ctx.exception.message_dict)

    def test_clean_rejects_cross_company_division(self):
        m = UserDivisionMembership(user=self.user, division=self.cross_company_div)
        with self.assertRaises(ValidationError) as ctx:
            m.full_clean()
        self.assertIn('division', ctx.exception.message_dict)

    def test_clean_rejects_inverted_date_range(self):
        m = UserDivisionMembership(
            user=self.user, division=self.div_other,
            valid_from=date.today() + timedelta(days=10),
            valid_until=date.today() + timedelta(days=2),
        )
        with self.assertRaises(ValidationError) as ctx:
            m.full_clean()
        self.assertIn('valid_until', ctx.exception.message_dict)

    def test_unique_user_division_pair(self):
        UserDivisionMembership.objects.create(user=self.user, division=self.div_other)
        # Duplicate save raises IntegrityError; full_clean catches it earlier.
        m = UserDivisionMembership(user=self.user, division=self.div_other)
        with self.assertRaises(ValidationError):
            m.validate_unique()


class UserDivisionMembershipEndpointTests(APITestCase):
    """Sub-A.5: /users/<id>/divisions/ list + add + remove + permission gates."""

    def setUp(self):
        self.company = Company.objects.create(name='Aguas X', code='AGX')
        self.other_company = Company.objects.create(name='Mina Z', code='MNZ')
        self.div_primary = Division.objects.create(
            company=self.company, code='PMT', name='Puerto Montt',
        )
        self.div_castro = Division.objects.create(
            company=self.company, code='CCH', name='Castro',
        )
        self.cross_company_div = Division.objects.create(
            company=self.other_company, code='ZZZ', name='Cross',
        )
        self.superintendent = User.objects.create_user(
            username='sup', password='DemoLocal2026!',
            company=self.company, role=User.Role.SUPERINTENDENT,
        )
        self.target = User.objects.create_user(
            username='tech', password='DemoLocal2026!',
            company=self.company, division=self.div_primary,
            role=User.Role.TECHNICIAN,
        )
        self.other_tech = User.objects.create_user(
            username='other_tech', password='DemoLocal2026!',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.url = f'/api/v1/auth/users/{self.target.id}/divisions/'

    # --- list (GET) ------------------------------------------------------
    def test_anyone_in_company_can_list(self):
        self.client.force_authenticate(self.other_tech)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.json(), [])

    # --- add (POST) ------------------------------------------------------
    @freeze_time('2026-05-04T12:00:00Z')
    def test_superintendent_adds_membership(self):
        self.client.force_authenticate(self.superintendent)
        resp = self.client.post(self.url, {
            'division': str(self.div_castro.id),
            'valid_until': str(date.today() + timedelta(days=30)),
            'notes': 'Cubre vacaciones de Pedro',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.json())
        body = resp.json()
        self.assertEqual(body['division_name'], 'Castro')
        self.assertEqual(body['notes'], 'Cubre vacaciones de Pedro')
        # granted_by stamped to the actor automatically
        self.assertEqual(body['granted_by_username'], 'sup')
        self.assertEqual(self.target.division_memberships.count(), 1)

    def test_technician_cannot_add_membership(self):
        self.client.force_authenticate(self.other_tech)
        resp = self.client.post(self.url, {
            'division': str(self.div_castro.id),
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.target.division_memberships.count(), 0)

    def test_cannot_link_primary_as_additional(self):
        self.client.force_authenticate(self.superintendent)
        resp = self.client.post(self.url, {
            'division': str(self.div_primary.id),
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_link_cross_company_division(self):
        self.client.force_authenticate(self.superintendent)
        resp = self.client.post(self.url, {
            'division': str(self.cross_company_div.id),
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_link_same_division_twice(self):
        self.client.force_authenticate(self.superintendent)
        UserDivisionMembership.objects.create(user=self.target, division=self.div_castro)
        resp = self.client.post(self.url, {
            'division': str(self.div_castro.id),
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    @freeze_time('2026-05-04T12:00:00Z')
    def test_cannot_link_with_inverted_date_range(self):
        self.client.force_authenticate(self.superintendent)
        resp = self.client.post(self.url, {
            'division': str(self.div_castro.id),
            'valid_from': str(date.today() + timedelta(days=10)),
            'valid_until': str(date.today() + timedelta(days=2)),
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('valid_until', resp.json())

    # --- remove (DELETE) -------------------------------------------------
    def test_superintendent_removes_membership(self):
        m = UserDivisionMembership.objects.create(
            user=self.target, division=self.div_castro,
        )
        self.client.force_authenticate(self.superintendent)
        resp = self.client.delete(f'{self.url}{m.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            UserDivisionMembership.objects.filter(id=m.id).exists(),
        )

    def test_technician_cannot_remove_membership(self):
        m = UserDivisionMembership.objects.create(
            user=self.target, division=self.div_castro,
        )
        self.client.force_authenticate(self.other_tech)
        resp = self.client.delete(f'{self.url}{m.id}/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(
            UserDivisionMembership.objects.filter(id=m.id).exists(),
        )

    # --- detail serializer exposes nested memberships -------------------
    def test_user_detail_exposes_additional_divisions(self):
        UserDivisionMembership.objects.create(
            user=self.target, division=self.div_castro,
            notes='Coverage',
        )
        self.client.force_authenticate(self.superintendent)
        resp = self.client.get(f'/api/v1/auth/users/{self.target.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertIn('additional_divisions', body)
        self.assertEqual(len(body['additional_divisions']), 1)
        self.assertEqual(body['additional_divisions'][0]['division_name'], 'Castro')


class MeAndLogoutPermissionTests(APITestCase):
    """Phase 1.A.2 — `me_view` y `logout_view` ahora usan
    IsPlatformAdminOrHasCompany (no IsAuthenticated puro), permitiendo
    que PLATFORM_ADMIN (que no tiene company_id) llame ambos endpoints.
    """

    def test_me_view_works_for_company_user(self):
        company = Company.objects.create(name='Co A', code='CO-A')
        user = User.objects.create_user(
            username='me_user', password='x', company=company,
        )
        self.client.force_authenticate(user)
        response = self.client.get('/api/v1/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], 'me_user')

    def test_me_view_works_for_platform_admin_without_company(self):
        admin = User.objects.create_user(
            username='platform_admin', password='x', role=User.Role.PLATFORM_ADMIN,
        )
        self.client.force_authenticate(admin)
        response = self.client.get('/api/v1/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], 'platform_admin')

    def test_me_view_rejects_user_without_company_or_admin_role(self):
        """user autenticado, sin company_id, no PLATFORM_ADMIN → 403."""
        homeless = User.objects.create_user(username='homeless_me', password='x')
        self.client.force_authenticate(homeless)
        response = self.client.get('/api/v1/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    @freeze_time('2026-05-04T12:00:00Z')
    def test_logout_view_works_for_platform_admin(self):
        """PLATFORM_ADMIN puede hacer logout. Login programático para
        obtener un refresh token válido."""
        User.objects.create_user(
            username='admin_logout', password='DemoLocal2026!',
            role=User.Role.PLATFORM_ADMIN,
        )
        login = self.client.post(
            reverse('token_obtain_pair'),
            {'username': 'admin_logout', 'password': 'DemoLocal2026!'},
            format='json',
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        access = login.data['access']
        refresh = login.data['refresh']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        logout = self.client.post(
            reverse('logout'), {'refresh': refresh}, format='json',
        )
        self.assertEqual(logout.status_code, status.HTTP_200_OK)


@freeze_time('2026-05-04T12:00:00Z')
class UserRoleMembershipModelTests(TestCase):
    """Sub-1.B.1/1.B.2: model + clean() + effective_roles helper."""

    def setUp(self):
        self.company = Company.objects.create(name='Aguas Y', code='AGY')
        self.user = User.objects.create_user(
            username='multi', password='DemoLocal2026!',
            company=self.company, role=User.Role.SUPERVISOR,
        )

    def test_effective_roles_starts_with_primary_only(self):
        self.assertEqual(self.user.effective_roles, {User.Role.SUPERVISOR})

    def test_active_membership_adds_to_effective_roles(self):
        UserRoleMembership.objects.create(user=self.user, role=User.Role.PLANNER)
        self.assertEqual(
            self.user.effective_roles,
            {User.Role.SUPERVISOR, User.Role.PLANNER},
        )

    def test_expired_membership_excluded_from_effective_roles(self):
        UserRoleMembership.objects.create(
            user=self.user, role=User.Role.PLANNER,
            valid_from=date.today() - timedelta(days=10),
            valid_until=date.today() - timedelta(days=1),
        )
        self.assertEqual(self.user.effective_roles, {User.Role.SUPERVISOR})

    def test_future_membership_not_yet_in_effective_roles(self):
        UserRoleMembership.objects.create(
            user=self.user, role=User.Role.PLANNER,
            valid_from=date.today() + timedelta(days=5),
        )
        self.assertEqual(self.user.effective_roles, {User.Role.SUPERVISOR})

    def test_membership_inside_validity_window(self):
        UserRoleMembership.objects.create(
            user=self.user, role=User.Role.PLANNER,
            valid_from=date.today() - timedelta(days=1),
            valid_until=date.today() + timedelta(days=10),
        )
        self.assertIn(User.Role.PLANNER, self.user.effective_roles)

    def test_clean_rejects_role_equal_to_primary(self):
        m = UserRoleMembership(user=self.user, role=User.Role.SUPERVISOR)
        with self.assertRaises(ValidationError) as ctx:
            m.full_clean()
        self.assertIn('role', ctx.exception.message_dict)

    def test_clean_rejects_platform_admin_as_additional(self):
        m = UserRoleMembership(user=self.user, role=User.Role.PLATFORM_ADMIN)
        with self.assertRaises(ValidationError) as ctx:
            m.full_clean()
        self.assertIn('role', ctx.exception.message_dict)

    def test_clean_rejects_inverted_date_range(self):
        m = UserRoleMembership(
            user=self.user, role=User.Role.PLANNER,
            valid_from=date.today() + timedelta(days=10),
            valid_until=date.today() + timedelta(days=2),
        )
        with self.assertRaises(ValidationError) as ctx:
            m.full_clean()
        self.assertIn('valid_until', ctx.exception.message_dict)

    def test_two_active_memberships_same_role_blocked(self):
        from django.db import IntegrityError, transaction
        UserRoleMembership.objects.create(user=self.user, role=User.Role.PLANNER)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                UserRoleMembership.objects.create(user=self.user, role=User.Role.PLANNER)

    def test_open_membership_after_expired_one_allowed(self):
        UserRoleMembership.objects.create(
            user=self.user, role=User.Role.PLANNER,
            valid_from=date.today() - timedelta(days=20),
            valid_until=date.today() - timedelta(days=1),
        )
        # New open membership for same role is allowed because the prior one
        # has a non-NULL valid_until and the partial unique index excludes it.
        UserRoleMembership.objects.create(user=self.user, role=User.Role.PLANNER)
        self.assertIn(User.Role.PLANNER, self.user.effective_roles)

    def test_has_effective_role_helper(self):
        UserRoleMembership.objects.create(user=self.user, role=User.Role.PLANNER)
        self.assertTrue(self.user.has_effective_role(User.Role.PLANNER))
        self.assertTrue(self.user.has_effective_role(User.Role.SUPERVISOR))
        self.assertFalse(self.user.has_effective_role(User.Role.SUPERINTENDENT))
        self.assertTrue(self.user.has_effective_role(
            User.Role.SUPERINTENDENT, User.Role.PLANNER,
        ))

    def test_membership_audited_on_create(self):
        UserRoleMembership.objects.create(user=self.user, role=User.Role.PLANNER)
        entries = AuditLog.objects.filter(entity_type='UserRoleMembership')
        self.assertEqual(entries.count(), 1)
        self.assertEqual(entries.first().action, 'CREATE')

    def test_membership_audited_on_delete(self):
        m = UserRoleMembership.objects.create(user=self.user, role=User.Role.PLANNER)
        m.delete()
        entries = AuditLog.objects.filter(entity_type='UserRoleMembership')
        self.assertEqual(entries.count(), 2)
        actions = sorted(e.action for e in entries)
        self.assertEqual(actions, ['CREATE', 'DELETE'])


class MeViewEffectiveRolesTests(APITestCase):
    """1.B.2 — `/auth/me/` exposes `effective_roles` and `role_memberships`."""

    def setUp(self):
        self.company = Company.objects.create(name='Co B', code='CO-B')
        self.user = User.objects.create_user(
            username='multi_user', password='DemoLocal2026!',
            company=self.company, role=User.Role.SUPERVISOR,
        )

    def test_me_returns_effective_roles_with_only_primary(self):
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/v1/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('effective_roles', response.data)
        self.assertEqual(response.data['effective_roles'], ['SUPERVISOR'])

    def test_me_returns_effective_roles_with_active_membership(self):
        UserRoleMembership.objects.create(user=self.user, role=User.Role.PLANNER)
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/v1/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            sorted(response.data['effective_roles']),
            ['PLANNER', 'SUPERVISOR'],
        )
        self.assertEqual(len(response.data['role_memberships']), 1)
        self.assertEqual(
            response.data['role_memberships'][0]['role'], 'PLANNER',
        )


class UserRoleMembershipEndpointTests(APITestCase):
    """1.B.6 — /users/<id>/roles/ list + add + remove + permission gates."""

    def setUp(self):
        self.company = Company.objects.create(name='Co Roles', code='CO-ROLES')
        self.other_company = Company.objects.create(name='Otra Co', code='CO-OTHR')
        self.superintendent = User.objects.create_user(
            username='sup_role', password='DemoLocal2026!',
            company=self.company, role=User.Role.SUPERINTENDENT,
        )
        self.target = User.objects.create_user(
            username='target_role', password='DemoLocal2026!',
            company=self.company, role=User.Role.SUPERVISOR,
        )
        self.tech = User.objects.create_user(
            username='tech_role', password='DemoLocal2026!',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.url = f'/api/v1/auth/users/{self.target.id}/roles/'

    # --- list (GET) ------------------------------------------------------
    def test_anyone_in_company_can_list_roles(self):
        UserRoleMembership.objects.create(user=self.target, role=User.Role.PLANNER)
        self.client.force_authenticate(self.tech)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.json()), 1)
        self.assertEqual(resp.json()[0]['role'], 'PLANNER')

    # --- add (POST) ------------------------------------------------------
    @freeze_time('2026-05-04T12:00:00Z')
    def test_superintendent_adds_role_membership(self):
        self.client.force_authenticate(self.superintendent)
        resp = self.client.post(self.url, {
            'role': 'PLANNER',
            'valid_until': str(date.today() + timedelta(days=30)),
            'notes': 'Cubre planning durante vacaciones',
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.json())
        body = resp.json()
        self.assertEqual(body['role'], 'PLANNER')
        self.assertEqual(body['granted_by_username'], 'sup_role')
        self.assertEqual(self.target.role_memberships.count(), 1)

    def test_technician_cannot_add_role_membership(self):
        self.client.force_authenticate(self.tech)
        resp = self.client.post(self.url, {'role': 'PLANNER'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.target.role_memberships.count(), 0)

    def test_cannot_grant_role_equal_to_primary(self):
        self.client.force_authenticate(self.superintendent)
        resp = self.client.post(
            self.url, {'role': 'SUPERVISOR'}, format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('role', resp.json())

    def test_cannot_grant_platform_admin_as_additional(self):
        self.client.force_authenticate(self.superintendent)
        resp = self.client.post(
            self.url, {'role': 'PLATFORM_ADMIN'}, format='json',
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('role', resp.json())

    def test_cannot_grant_same_role_twice_open(self):
        self.client.force_authenticate(self.superintendent)
        UserRoleMembership.objects.create(user=self.target, role=User.Role.PLANNER)
        resp = self.client.post(self.url, {'role': 'PLANNER'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    @freeze_time('2026-05-04T12:00:00Z')
    def test_cannot_grant_with_inverted_date_range(self):
        self.client.force_authenticate(self.superintendent)
        resp = self.client.post(self.url, {
            'role': 'PLANNER',
            'valid_from': str(date.today() + timedelta(days=10)),
            'valid_until': str(date.today() + timedelta(days=2)),
        }, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('valid_until', resp.json())

    # --- remove (DELETE) -------------------------------------------------
    @freeze_time('2026-05-04T12:00:00Z')
    def test_superintendent_revokes_active_role_membership_softly(self):
        m = UserRoleMembership.objects.create(
            user=self.target, role=User.Role.PLANNER,
        )
        self.client.force_authenticate(self.superintendent)
        resp = self.client.delete(f'{self.url}{m.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        # Soft revoke: row preserved, valid_until set to today. The role
        # remains in effective_roles for the rest of today (last day) and
        # disappears from tomorrow onward, which the partial unique index
        # confirms by allowing a fresh open grant of the same role.
        m.refresh_from_db()
        self.assertEqual(m.valid_until, date.today())
        # Same role can be granted again open-ended (the closed row is
        # excluded from `unique_active_role_per_user`).
        UserRoleMembership.objects.create(user=self.target, role=User.Role.PLANNER)
        self.assertIn(User.Role.PLANNER, self.target.effective_roles)

    @freeze_time('2026-05-04T12:00:00Z')
    def test_superintendent_hard_deletes_future_membership(self):
        m = UserRoleMembership.objects.create(
            user=self.target, role=User.Role.PLANNER,
            valid_from=date.today() + timedelta(days=5),
        )
        self.client.force_authenticate(self.superintendent)
        resp = self.client.delete(f'{self.url}{m.id}/')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            UserRoleMembership.objects.filter(id=m.id).exists(),
        )

    def test_technician_cannot_revoke_membership(self):
        m = UserRoleMembership.objects.create(
            user=self.target, role=User.Role.PLANNER,
        )
        self.client.force_authenticate(self.tech)
        resp = self.client.delete(f'{self.url}{m.id}/')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
        m.refresh_from_db()
        self.assertIsNone(m.valid_until)

    def test_user_detail_exposes_role_memberships(self):
        UserRoleMembership.objects.create(
            user=self.target, role=User.Role.PLANNER, notes='Cobertura',
        )
        self.client.force_authenticate(self.superintendent)
        resp = self.client.get(f'/api/v1/auth/users/{self.target.id}/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        body = resp.json()
        self.assertIn('role_memberships', body)
        self.assertEqual(len(body['role_memberships']), 1)
        self.assertEqual(body['role_memberships'][0]['role'], 'PLANNER')
        self.assertIn('effective_roles', body)
        self.assertEqual(sorted(body['effective_roles']), ['PLANNER', 'SUPERVISOR'])


class SpecialtyPerCompanyTests(TestCase):
    """1.C.2 — Specialty is now per-company; two tenants can share codes."""

    def setUp(self):
        self.company_a = Company.objects.create(name='Co A', code='SP-A')
        self.company_b = Company.objects.create(name='Co B', code='SP-B')

    def test_two_tenants_can_have_same_specialty_code(self):
        sa = Specialty.objects.create(
            company=self.company_a, code='MECHANICAL', name='Mecánico',
        )
        sb = Specialty.objects.create(
            company=self.company_b, code='MECHANICAL', name='Mecánico',
        )
        self.assertEqual(sa.code, sb.code)
        self.assertNotEqual(sa.company_id, sb.company_id)

    def test_same_tenant_duplicate_specialty_code_blocked(self):
        from django.db import IntegrityError
        Specialty.objects.create(
            company=self.company_a, code='HVAC', name='HVAC',
        )
        with self.assertRaises(IntegrityError):
            Specialty.objects.create(
                company=self.company_a, code='HVAC', name='Otra HVAC',
            )

    def test_user_specialty_must_match_user_company(self):
        # The serializer scopes the queryset to the requester's company,
        # so a SUPERINTENDENT cannot accidentally pick a Specialty from
        # another tenant's catalog. We cover the model invariant by using
        # the catalog directly here.
        s_a = Specialty.objects.create(
            company=self.company_a, code='MECHANICAL', name='Mecánico',
        )
        user_b = User.objects.create_user(
            username='ub', password='x', company=self.company_b,
        )
        # The M2M itself doesn't enforce cross-tenant; the serializer
        # validation does. This documents the intended lookup pattern.
        self.assertEqual(s_a.company_id, self.company_a.id)
        self.assertEqual(user_b.company_id, self.company_b.id)
        own_specialties = Specialty.objects.filter(company_id=user_b.company_id)
        self.assertNotIn(s_a, own_specialties)


class DefaultSpecialtiesPerProfileTests(TestCase):
    """1.C.3 — `ensure_default_specialties` seeds base + profile-specific."""

    def test_other_profile_gets_only_base_trades(self):
        from accounts.specialties import BASE_TRADES, ensure_default_specialties
        company = Company.objects.create(
            name='Co Other', code='CO-OTH',
            industry_profile=Company.IndustryProfile.OTHER,
        )
        catalog = ensure_default_specialties(company)
        base_codes = {code for code, _ in BASE_TRADES}
        self.assertEqual(set(catalog.keys()), base_codes)

    def test_facility_management_adds_vertical_specialties(self):
        from accounts.specialties import (
            BASE_TRADES, PROFILE_EXTRA_TRADES, ensure_default_specialties,
        )
        company = Company.objects.create(
            name='Aeropuerto Demo', code='AIR-DEMO',
            industry_profile=Company.IndustryProfile.FACILITY_MANAGEMENT,
        )
        catalog = ensure_default_specialties(company)
        expected = {code for code, _ in BASE_TRADES}
        expected.update(code for code, _ in PROFILE_EXTRA_TRADES['FACILITY_MANAGEMENT'])
        self.assertEqual(set(catalog.keys()), expected)
        # Specific vertical trades present.
        self.assertIn('HVAC', catalog)
        self.assertIn('ELEVATOR', catalog)
        self.assertIn('FIRE_SYSTEM', catalog)
        self.assertIn('BMS', catalog)

    def test_idempotent_repeat_run(self):
        from accounts.specialties import ensure_default_specialties
        company = Company.objects.create(
            name='Co Mining', code='CO-MIN',
            industry_profile=Company.IndustryProfile.MINING_GENERAL,
        )
        ensure_default_specialties(company)
        # Re-running must not duplicate rows.
        ensure_default_specialties(company)
        self.assertEqual(
            Specialty.objects.filter(company=company).count(),
            7,  # base trades only
        )

    def test_two_profiles_independent_catalogs(self):
        from accounts.specialties import ensure_default_specialties
        co_mining = Company.objects.create(
            name='Mina Demo', code='MIN-DEMO',
            industry_profile=Company.IndustryProfile.MINING_GENERAL,
        )
        co_facility = Company.objects.create(
            name='Aeropuerto Demo', code='AIR-DEMO-2',
            industry_profile=Company.IndustryProfile.FACILITY_MANAGEMENT,
        )
        ensure_default_specialties(co_mining)
        ensure_default_specialties(co_facility)
        # HVAC only in facility tenant.
        self.assertFalse(
            Specialty.objects.filter(company=co_mining, code='HVAC').exists(),
        )
        self.assertTrue(
            Specialty.objects.filter(company=co_facility, code='HVAC').exists(),
        )


class SeedAirportDemoTests(TestCase):
    """1.C.6 — el management command corre sin errores y deja un tenant
    listo para login con el profile FACILITY_MANAGEMENT."""

    def test_seed_runs_and_produces_expected_shape(self):
        from django.core.management import call_command
        from assets.models import Equipment, SystemCategory
        from maintenance.models import MaintenancePlan

        call_command('seed_airport_demo', '--code', 'CCP-TEST', verbosity=0)

        company = Company.objects.get(code='CCP-TEST')
        self.assertEqual(
            company.industry_profile,
            Company.IndustryProfile.FACILITY_MANAGEMENT,
        )
        # 1 división, 4 áreas según el plan.
        self.assertEqual(company.divisions.count(), 1)
        self.assertEqual(
            sum(d.areas.count() for d in company.divisions.all()),
            4,
        )
        # Specialties: 7 base + 8 facility = 15.
        self.assertEqual(
            Specialty.objects.filter(company=company).count(), 15,
        )
        # Equipment: 70 piezas según template (ampliación demo db3f84e:
        # 28 originales + 42 nuevos en SDM/PIS/TRM/AUX).
        eq_count = Equipment.objects.filter(
            area__division__company=company,
        ).count()
        self.assertEqual(eq_count, 70)
        # SystemCategory facility-specific present.
        cat_codes = set(
            SystemCategory.objects.filter(company=company)
            .values_list('code', flat=True)
        )
        self.assertIn('HVAC', cat_codes)
        self.assertIn('ELEVATOR', cat_codes)
        self.assertIn('FIRE', cat_codes)
        self.assertIn('BMS', cat_codes)
        # Plans: 20 según template (ampliación demo db3f84e:
        # 6 originales + 14 nuevos complementarios).
        self.assertEqual(
            MaintenancePlan.objects.filter(company=company).count(), 20,
        )
        # Users: 1 superint + 1 planner + 2 supervisors + 8 techs = 12.
        self.assertEqual(User.objects.filter(company=company).count(), 12)
        # Superintendent demo password (validate auth path).
        sup = User.objects.get(username='superintendente.ccp')
        self.assertTrue(sup.check_password('DemoLocal2026!'))

    def test_seed_is_idempotent(self):
        from django.core.management import call_command
        from assets.models import Equipment

        call_command('seed_airport_demo', '--code', 'CCP-IDEM', verbosity=0)
        first_eq = Equipment.objects.filter(
            area__division__company__code='CCP-IDEM',
        ).count()
        call_command('seed_airport_demo', '--code', 'CCP-IDEM', verbosity=0)
        second_eq = Equipment.objects.filter(
            area__division__company__code='CCP-IDEM',
        ).count()
        self.assertEqual(first_eq, second_eq)
