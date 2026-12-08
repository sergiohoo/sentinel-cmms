from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from assets.models import Equipment
from core.models import Area, AuditLog, Company, Division
from maintenance.models import WorkOrder

from .models import SparePart, SparePartUsage, StockLevel, StockMovement, Warehouse
from .services import build_cost_sync_payload


class InventoryCostSyncTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Sentinel Demo Mining', code='SEN-INV')
        self.division = Division.objects.create(company=self.company, name='Bodega', code='BOD')
        self.area = Area.objects.create(division=self.division, name='Patio', code='PAT')
        self.user = User.objects.create_user(username='inventory_user', password='secret', company=self.company)
        self.equipment = Equipment.objects.create(
            area=self.area,
            name='Compresor',
            code='COMP-001',
            brand='Atlas',
            model='GA',
        )
        now = timezone.now()
        self.work_order = WorkOrder.objects.create(
            number='WO-2026-900001',
            company=self.company,
            division=self.division,
            equipment=self.equipment,
            maintenance_type='CM_PLANNED',
            priority='HIGH',
            status='COMPLETED',
            title='Cambio de sello',
            description='OT correctiva',
            window_start=now - timedelta(days=1),
            window_ideal=now - timedelta(hours=12),
            window_end=now,
            actual_hours=Decimal('2.50'),
            requested_by=self.user,
        )
        self.spare_part = SparePart.objects.create(
            company=self.company,
            sku='SP-001',
            external_id='ERP-1001',
            sku_erp='SAP-7788',
            part_number='PN-001',
            name='Sello mecánico',
            category='SEALS',
            unit_cost=Decimal('50.00'),
        )
        SparePartUsage.objects.create(
            work_order=self.work_order,
            spare_part=self.spare_part,
            quantity_used=Decimal('2.00'),
            unit_cost_at_usage=Decimal('50.00'),
        )

    def test_cost_sync_payload_includes_external_identifiers(self):
        payload = build_cost_sync_payload(self.company)

        self.assertEqual(payload['record_count'], 1)
        record = payload['records'][0]
        self.assertEqual(record['parts_cost'], 100.0)
        self.assertEqual(record['parts'][0]['external_id'], 'ERP-1001')
        self.assertEqual(record['parts'][0]['sku_erp'], 'SAP-7788')


class InventoryCRUDEndpointTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Inv Co', code='INVCO')
        self.other_company = Company.objects.create(name='Other Co', code='OTHINV')
        self.division = Division.objects.create(company=self.company, name='Div', code='DIV')
        self.area = Area.objects.create(division=self.division, name='Area', code='AR')
        other_div = Division.objects.create(company=self.other_company, name='Div2', code='DV2')
        self.other_area = Area.objects.create(division=other_div, name='Area2', code='AR2')

        self.equipment = Equipment.objects.create(
            area=self.area, name='Bomba', code='BMB-001', brand='X', model='Y',
        )
        self.other_equipment = Equipment.objects.create(
            area=self.other_area, name='Otra', code='OTRA-001', brand='X', model='Y',
        )

        # Stage 7: stock-level writes now require PLANNER or above
        # (previously SUPERVISOR was enough). See TODO.md §8 Etapa 7.
        self.user = User.objects.create_user(
            username='inv_super', password='super-secret-123',
            company=self.company, role=User.Role.PLANNER,
        )
        self.warehouse = Warehouse.objects.create(
            division=self.division, code='WH-1', name='Bodega Central',
        )
        self.client.force_authenticate(self.user)

    # --- SparePart CRUD ---
    def test_create_spare_part(self):
        response = self.client.post(
            '/api/v1/spare-parts/',
            {
                'sku': 'SP-100',
                'part_number': 'PN-100',
                'name': 'Manto trituración',
                'category': 'WEAR',
                'unit_of_measure': 'UNIT',
                'criticality': 'A',
                'unit_cost': '1500.00',
                'lead_time_days': 45,
                'compatible_equipment': [str(self.equipment.id)],
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        sp = SparePart.objects.get(sku='SP-100')
        self.assertEqual(sp.company_id, self.company.id)
        self.assertIn(self.equipment, sp.compatible_equipment.all())

    def test_duplicate_sku_rejected(self):
        SparePart.objects.create(
            company=self.company, sku='SP-DUP', part_number='X', name='x', category='X',
        )
        response = self.client.post(
            '/api/v1/spare-parts/',
            {'sku': 'SP-DUP', 'part_number': 'Y', 'name': 'y', 'category': 'X'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('sku', response.data)

    def test_compatible_equipment_from_other_company_rejected(self):
        response = self.client.post(
            '/api/v1/spare-parts/',
            {
                'sku': 'SP-101', 'part_number': 'PN', 'name': 'x', 'category': 'X',
                'compatible_equipment': [str(self.other_equipment.id)],
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # --- Warehouse CRUD ---
    def test_create_warehouse(self):
        response = self.client.post(
            '/api/v1/warehouses/',
            {'division': str(self.division.id), 'code': 'WH-2', 'name': 'Bodega Chancado'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_warehouse_division_other_company_rejected(self):
        other_div = Division.objects.filter(company=self.other_company).first()
        response = self.client.post(
            '/api/v1/warehouses/',
            {'division': str(other_div.id), 'code': 'WH-X', 'name': 'X'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # --- StockMovement ---
    def test_in_movement_increases_stock(self):
        sp = SparePart.objects.create(
            company=self.company, sku='SP-IN', part_number='P', name='Part', category='X',
        )
        response = self.client.post(
            '/api/v1/stock-movements/',
            {
                'spare_part': str(sp.id), 'warehouse': str(self.warehouse.id),
                'movement_type': 'IN_PURCHASE', 'quantity': '5.00',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        level = StockLevel.objects.get(spare_part=sp, warehouse=self.warehouse)
        self.assertEqual(level.quantity_on_hand, Decimal('5.00'))

    def test_out_movement_decreases_stock(self):
        sp = SparePart.objects.create(
            company=self.company, sku='SP-OUT', part_number='P', name='Part', category='X',
        )
        StockLevel.objects.create(
            spare_part=sp, warehouse=self.warehouse, quantity_on_hand=Decimal('10.00'),
        )
        response = self.client.post(
            '/api/v1/stock-movements/',
            {
                'spare_part': str(sp.id), 'warehouse': str(self.warehouse.id),
                'movement_type': 'OUT_ADJUSTMENT', 'quantity': '3.00',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        level = StockLevel.objects.get(spare_part=sp, warehouse=self.warehouse)
        self.assertEqual(level.quantity_on_hand, Decimal('7.00'))

    def test_out_movement_rejects_negative_stock(self):
        sp = SparePart.objects.create(
            company=self.company, sku='SP-NEG', part_number='P', name='Part', category='X',
        )
        StockLevel.objects.create(
            spare_part=sp, warehouse=self.warehouse, quantity_on_hand=Decimal('2.00'),
        )
        response = self.client.post(
            '/api/v1/stock-movements/',
            {
                'spare_part': str(sp.id), 'warehouse': str(self.warehouse.id),
                'movement_type': 'OUT_WORK_ORDER', 'quantity': '5.00',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('quantity', response.data)

    def test_zero_quantity_rejected(self):
        sp = SparePart.objects.create(
            company=self.company, sku='SP-ZERO', part_number='P', name='Part', category='X',
        )
        response = self.client.post(
            '/api/v1/stock-movements/',
            {
                'spare_part': str(sp.id), 'warehouse': str(self.warehouse.id),
                'movement_type': 'IN_PURCHASE', 'quantity': '0',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_stock_level_update_min_max(self):
        sp = SparePart.objects.create(
            company=self.company, sku='SP-LVL', part_number='P', name='Part', category='X',
        )
        level = StockLevel.objects.create(
            spare_part=sp, warehouse=self.warehouse, quantity_on_hand=Decimal('5.00'),
        )
        response = self.client.patch(
            f'/api/v1/stock-levels/{level.id}/',
            {'min_stock': '2.00', 'max_stock': '20.00', 'reorder_point': '4.00', 'bin_location': 'A-12'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        level.refresh_from_db()
        self.assertEqual(level.min_stock, Decimal('2.00'))
        self.assertEqual(level.bin_location, 'A-12')
        # quantity_on_hand is read-only; not touched
        self.assertEqual(level.quantity_on_hand, Decimal('5.00'))


class StockLevelReorderConfigTests(APITestCase):
    """Stage 7 — dedicated `reorder-config` action on StockLevelViewSet.

    Enforces `min_stock ≤ reorder_point ≤ max_stock`, requires PLANNER+,
    and emits a semantic AuditLog entry with the field-level diff."""

    def setUp(self):
        self.company = Company.objects.create(name='Stock Co', code='STKC')
        self.other_company = Company.objects.create(name='Other Stock Co', code='OSTKC')
        self.division = Division.objects.create(company=self.company, name='Div', code='DIV')
        Area.objects.create(division=self.division, name='A', code='A')
        self.warehouse = Warehouse.objects.create(
            division=self.division, code='WH-RC', name='Bodega Reorder',
        )
        self.spare_part = SparePart.objects.create(
            company=self.company, sku='SP-RC', part_number='P', name='Part', category='X',
        )
        self.level = StockLevel.objects.create(
            spare_part=self.spare_part, warehouse=self.warehouse,
            quantity_on_hand=Decimal('10.00'),
            min_stock=Decimal('0'), max_stock=Decimal('0'), reorder_point=Decimal('0'),
        )
        self.url = f'/api/v1/stock-levels/{self.level.id}/reorder-config/'

        self.planner = User.objects.create_user(
            username='rc_planner', password='pwd-1234-abcd',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='rc_tech', password='pwd-1234-abcd',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.other_planner = User.objects.create_user(
            username='rc_other_planner', password='pwd-1234-abcd',
            company=self.other_company, role=User.Role.PLANNER,
        )

    # 1. Happy path
    def test_planner_updates_reorder_config(self):
        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            self.url,
            {'min_stock': '2.00', 'max_stock': '20.00',
             'reorder_point': '5.00', 'bin_location': 'B-07'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.level.refresh_from_db()
        self.assertEqual(self.level.min_stock, Decimal('2.00'))
        self.assertEqual(self.level.max_stock, Decimal('20.00'))
        self.assertEqual(self.level.reorder_point, Decimal('5.00'))
        self.assertEqual(self.level.bin_location, 'B-07')
        # quantity_on_hand unchanged (read-only field)
        self.assertEqual(self.level.quantity_on_hand, Decimal('10.00'))

    # 2. Permission denied by role
    def test_technician_cannot_update_reorder_config(self):
        self.client.force_authenticate(self.technician)
        response = self.client.patch(
            self.url,
            {'min_stock': '2.00', 'max_stock': '20.00', 'reorder_point': '5.00'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.level.refresh_from_db()
        self.assertEqual(self.level.min_stock, Decimal('0'))

    # 3. Multi-tenant isolation
    def test_other_company_planner_gets_404(self):
        self.client.force_authenticate(self.other_planner)
        response = self.client.patch(
            self.url,
            {'min_stock': '2.00', 'max_stock': '20.00', 'reorder_point': '5.00'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # 4. Validation: min > reorder
    def test_min_above_reorder_rejected(self):
        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            self.url,
            {'min_stock': '10.00', 'max_stock': '20.00', 'reorder_point': '5.00'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('reorder_point', response.data)

    # 4b. Validation: reorder > max
    def test_reorder_above_max_rejected(self):
        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            self.url,
            {'min_stock': '2.00', 'max_stock': '4.00', 'reorder_point': '5.00'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('reorder_point', response.data)

    # 5. Audit log
    def test_audit_log_entry_created(self):
        self.client.force_authenticate(self.planner)
        AuditLog.objects.filter(entity_type='StockLevel').delete()
        response = self.client.patch(
            self.url,
            {'min_stock': '1.00', 'max_stock': '15.00',
             'reorder_point': '3.00', 'bin_location': 'A-01'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        entry = AuditLog.objects.filter(
            entity_type='StockLevel', entity_id=str(self.level.id),
        ).order_by('-created_at').first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.action, 'UPDATE')
        self.assertEqual(entry.user_id, self.planner.id)
        self.assertEqual(entry.company_id, self.company.id)
        self.assertIn('min_stock', entry.changes)
        self.assertEqual(entry.changes['min_stock']['to'], '1.00')
        self.assertEqual(entry.changes['bin_location']['to'], 'A-01')

    # No-op: no audit when nothing changed
    def test_no_audit_when_no_fields_changed(self):
        self.client.force_authenticate(self.planner)
        AuditLog.objects.filter(entity_type='StockLevel').delete()
        response = self.client.patch(
            self.url,
            {'min_stock': '0', 'max_stock': '0', 'reorder_point': '0'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(
            AuditLog.objects.filter(
                entity_type='StockLevel', entity_id=str(self.level.id),
            ).exists()
        )

    # Non-reorder fields in payload are ignored by the action
    def test_non_reorder_fields_ignored(self):
        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            self.url,
            {'min_stock': '1.00', 'max_stock': '10.00',
             'reorder_point': '2.00', 'quantity_on_hand': '999'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.level.refresh_from_db()
        self.assertEqual(self.level.quantity_on_hand, Decimal('10.00'))
