from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from core.models import Area, AuditLog, Company, Division

from .models import Component, Equipment, EquipmentDocument, SystemCategory


class EquipmentCRUDTests(APITestCase):
    def setUp(self):
        self.company = Company.objects.create(name='Mining Co', code='MC1')
        self.other_company = Company.objects.create(name='Other Co', code='OC1')

        self.division = Division.objects.create(company=self.company, code='D1', name='Div 1')
        self.area = Area.objects.create(division=self.division, code='A1', name='Area 1')

        other_div = Division.objects.create(company=self.other_company, code='D2', name='Div 2')
        self.other_area = Area.objects.create(division=other_div, code='A2', name='Area 2')

        self.supervisor = User.objects.create_user(
            username='super1', password='pwd-super-123',
            company=self.company, division=self.division,
            role=User.Role.SUPERVISOR,
        )
        self.client.force_authenticate(self.supervisor)

    def _payload(self, **overrides):
        data = {
            'area': str(self.area.id),
            'name': 'Chancador primario',
            'code': 'CHP-001',
            'brand': 'Metso',
            'model': 'MP1000',
            'criticality': 'A_CRITICAL',
            'status': 'OPERATIONAL',
            'components': [
                {'code': 'MANTO', 'name': 'Manto', 'is_replaceable': True},
                {'code': 'EXCEN', 'name': 'Excéntrica', 'is_replaceable': True},
            ],
        }
        data.update(overrides)
        return data

    def test_create_equipment_with_components(self):
        response = self.client.post('/api/v1/equipment/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        eq = Equipment.objects.get(code='CHP-001')
        self.assertEqual(eq.components.count(), 2)
        self.assertEqual(eq.qr_code, 'QR-CHP-001')

    def test_create_with_area_from_other_company_fails(self):
        response = self.client.post(
            '/api/v1/equipment/',
            self._payload(area=str(self.other_area.id)),
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('area', response.data)

    def test_duplicate_code_fails(self):
        Equipment.objects.create(
            area=self.area, name='Existing', code='CHP-001',
            brand='X', model='Y',
        )
        response = self.client.post('/api/v1/equipment/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('code', response.data)

    def test_update_replaces_components(self):
        create_resp = self.client.post('/api/v1/equipment/', self._payload(), format='json')
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        eq_id = create_resp.data['id']

        existing = Component.objects.filter(equipment_id=eq_id).first()
        update_payload = self._payload()
        update_payload['components'] = [
            {'id': str(existing.id), 'code': 'MANTO', 'name': 'Manto actualizado', 'is_replaceable': True},
            {'code': 'NEW', 'name': 'Componente nuevo', 'is_replaceable': True},
        ]
        response = self.client.put(f'/api/v1/equipment/{eq_id}/', update_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        codes = set(Component.objects.filter(equipment_id=eq_id).values_list('code', flat=True))
        self.assertEqual(codes, {'MANTO', 'NEW'})
        self.assertEqual(
            Component.objects.get(equipment_id=eq_id, code='MANTO').name,
            'Manto actualizado',
        )

    def test_delete_equipment(self):
        create_resp = self.client.post('/api/v1/equipment/', self._payload(), format='json')
        eq_id = create_resp.data['id']
        response = self.client.delete(f'/api/v1/equipment/{eq_id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Equipment.objects.filter(id=eq_id).exists())

    def test_list_filtered_by_company(self):
        Equipment.objects.create(
            area=self.area, name='Mine', code='MINE-01', brand='X', model='Y',
        )
        Equipment.objects.create(
            area=self.other_area, name='Other', code='OTHER-01', brand='X', model='Y',
        )
        response = self.client.get('/api/v1/equipment/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = [e['code'] for e in response.data['results']]
        self.assertIn('MINE-01', codes)
        self.assertNotIn('OTHER-01', codes)

    def test_list_filtered_by_system_category(self):
        cat_crush = SystemCategory.objects.create(
            company=self.company, code='CRSH', name='Chancado',
        )
        cat_belt = SystemCategory.objects.create(
            company=self.company, code='CONV', name='Transporte',
        )
        Equipment.objects.create(
            area=self.area, system_category=cat_crush,
            name='Chancador', code='CHP-FILT-01', brand='X', model='Y',
        )
        Equipment.objects.create(
            area=self.area, system_category=cat_belt,
            name='Cinta', code='CIN-FILT-01', brand='X', model='Y',
        )
        response = self.client.get(
            '/api/v1/equipment/', {'system_category': str(cat_crush.id)},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = [e['code'] for e in response.data['results']]
        self.assertIn('CHP-FILT-01', codes)
        self.assertNotIn('CIN-FILT-01', codes)


class SystemCategoryCRUDTests(APITestCase):
    """Stage 6 — system category catalog CRUD."""

    def setUp(self):
        self.company = Company.objects.create(name='SC Co', code='SCCO')
        self.other_company = Company.objects.create(name='Other SC', code='OTHSC')
        self.division = Division.objects.create(company=self.company, name='D', code='SCD')
        Area.objects.create(division=self.division, name='A', code='SCA')

        self.planner = User.objects.create_user(
            username='sc_planner', password='DemoLocal2026!',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='sc_tech', password='DemoLocal2026!',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.other_category = SystemCategory.objects.create(
            company=self.other_company, code='ELE', name='Eléctrico (otra)',
        )

    def _payload(self, **overrides):
        data = {'code': 'ELE', 'name': 'Sistema eléctrico', 'is_active': True}
        data.update(overrides)
        return data

    # 1. Happy path
    def test_planner_can_create_category(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/system-categories/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        cat = SystemCategory.objects.get(company=self.company, code='ELE')
        self.assertEqual(cat.name, 'Sistema eléctrico')

    # 2. Permission denied
    def test_technician_cannot_create_category(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post('/api/v1/system-categories/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # 3. Multi-tenant isolation
    def test_cannot_update_category_from_other_company(self):
        self.client.force_authenticate(self.planner)
        response = self.client.patch(
            f'/api/v1/system-categories/{self.other_category.id}/',
            {'name': 'tampered'}, format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_list_scoped_to_company(self):
        SystemCategory.objects.create(company=self.company, code='HID', name='Hidráulico')
        self.client.force_authenticate(self.planner)
        response = self.client.get('/api/v1/system-categories/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        codes = {item['code'] for item in response.data['results']}
        self.assertIn('HID', codes)
        self.assertNotIn('ELE', codes)  # other company's category

    # 4. Validation
    def test_duplicate_code_in_same_company_rejected(self):
        SystemCategory.objects.create(company=self.company, code='ELE', name='Existente')
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/system-categories/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('code', response.data)

    def test_same_code_allowed_in_different_companies(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post('/api/v1/system-categories/', self._payload(), format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    # 5. Audit log
    def test_audit_log_records_create_and_update(self):
        self.client.force_authenticate(self.planner)
        create = self.client.post('/api/v1/system-categories/', self._payload(), format='json')
        self.assertEqual(create.status_code, status.HTTP_201_CREATED)
        cat_id = create.data['id']
        self.assertEqual(
            AuditLog.objects.filter(
                entity_type='SystemCategory', entity_id=str(cat_id), action='CREATE',
            ).count(),
            1,
        )
        update = self.client.patch(
            f'/api/v1/system-categories/{cat_id}/',
            {'name': 'Sistema eléctrico mayor'}, format='json',
        )
        self.assertEqual(update.status_code, status.HTTP_200_OK)
        update_entries = AuditLog.objects.filter(
            entity_type='SystemCategory', entity_id=str(cat_id), action='UPDATE',
        )
        self.assertEqual(update_entries.count(), 1)
        self.assertIn('name', update_entries.first().changes)

    def test_soft_delete_sets_inactive(self):
        cat = SystemCategory.objects.create(
            company=self.company, code='NEU', name='Neumático',
        )
        self.client.force_authenticate(self.planner)
        response = self.client.delete(f'/api/v1/system-categories/{cat.id}/')
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        cat.refresh_from_db()
        self.assertFalse(cat.is_active)

    def test_list_excludes_inactive_by_default(self):
        SystemCategory.objects.create(
            company=self.company, code='OFF', name='Apagada', is_active=False,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get('/api/v1/system-categories/')
        codes = {item['code'] for item in response.data['results']}
        self.assertNotIn('OFF', codes)

        response = self.client.get('/api/v1/system-categories/?include_inactive=true')
        codes = {item['code'] for item in response.data['results']}
        self.assertIn('OFF', codes)


class EquipmentDocumentTests(APITestCase):
    """Stage 8 — equipment document upload, listing and soft-delete."""

    def setUp(self):
        self.company = Company.objects.create(name='Doc Co', code='DOCCO')
        self.other_company = Company.objects.create(name='Other Co', code='OTHDOC')
        self.division = Division.objects.create(company=self.company, code='D1', name='Div 1')
        self.area = Area.objects.create(division=self.division, code='A1', name='Area 1')
        other_div = Division.objects.create(company=self.other_company, code='D2', name='Div 2')
        other_area = Area.objects.create(division=other_div, code='A2', name='Area 2')

        self.planner = User.objects.create_user(
            username='doc_planner', password='DemoLocal2026!',
            company=self.company, role=User.Role.PLANNER,
        )
        self.technician = User.objects.create_user(
            username='doc_tech', password='DemoLocal2026!',
            company=self.company, role=User.Role.TECHNICIAN,
        )
        self.equipment = Equipment.objects.create(
            area=self.area, name='Bomba', code='DOC-EQ-1', brand='X', model='Y',
        )
        self.other_equipment = Equipment.objects.create(
            area=other_area, name='Remote', code='DOC-EQ-OTH', brand='X', model='Y',
        )

    def _pdf_upload(self, name='manual.pdf', size_bytes=1024, content_type='application/pdf'):
        return SimpleUploadedFile(name, b'%PDF-' + b'0' * (size_bytes - 5), content_type=content_type)

    # 1. Happy path
    def test_planner_can_upload_document(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/equipment/{self.equipment.id}/documents/',
            {
                'title': 'Manual de operación',
                'document_type': EquipmentDocument.DocumentType.MANUAL,
                'file': self._pdf_upload(),
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data['title'], 'Manual de operación')
        self.assertTrue(EquipmentDocument.objects.filter(equipment=self.equipment).exists())

    def test_planner_can_list_documents(self):
        EquipmentDocument.objects.create(
            equipment=self.equipment, title='Existente',
            document_type=EquipmentDocument.DocumentType.DATASHEET,
            file=self._pdf_upload('ds.pdf'),
            uploaded_by=self.planner,
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get(f'/api/v1/equipment/{self.equipment.id}/documents/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    # 2. Permission denied
    def test_technician_cannot_upload_document(self):
        self.client.force_authenticate(self.technician)
        response = self.client.post(
            f'/api/v1/equipment/{self.equipment.id}/documents/',
            {
                'title': 'No permitido',
                'document_type': EquipmentDocument.DocumentType.MANUAL,
                'file': self._pdf_upload(),
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_technician_cannot_delete_document(self):
        doc = EquipmentDocument.objects.create(
            equipment=self.equipment, title='x',
            document_type=EquipmentDocument.DocumentType.OTHER,
            file=self._pdf_upload('x.pdf'),
            uploaded_by=self.planner,
        )
        self.client.force_authenticate(self.technician)
        response = self.client.delete(f'/api/v1/equipment-documents/{doc.id}/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    # 3. Multi-tenant isolation
    def test_cannot_upload_to_other_company_equipment(self):
        self.client.force_authenticate(self.planner)
        response = self.client.post(
            f'/api/v1/equipment/{self.other_equipment.id}/documents/',
            {
                'title': 'Intruso',
                'document_type': EquipmentDocument.DocumentType.MANUAL,
                'file': self._pdf_upload(),
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_retrieve_other_company_document(self):
        other_doc = EquipmentDocument.objects.create(
            equipment=self.other_equipment, title='Confidencial',
            document_type=EquipmentDocument.DocumentType.MANUAL,
            file=self._pdf_upload('conf.pdf'),
        )
        self.client.force_authenticate(self.planner)
        response = self.client.get(f'/api/v1/equipment-documents/{other_doc.id}/')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    # 4. Validation
    def test_upload_rejects_oversized_file(self):
        self.client.force_authenticate(self.planner)
        big = SimpleUploadedFile(
            'big.pdf', b'0' * (26 * 1024 * 1024), content_type='application/pdf',
        )
        response = self.client.post(
            f'/api/v1/equipment/{self.equipment.id}/documents/',
            {
                'title': 'Demasiado grande',
                'document_type': EquipmentDocument.DocumentType.MANUAL,
                'file': big,
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('file', response.data)

    def test_upload_rejects_disallowed_mime(self):
        self.client.force_authenticate(self.planner)
        exe = SimpleUploadedFile(
            'malware.exe', b'MZ\x90\x00' + b'0' * 100, content_type='application/x-msdownload',
        )
        response = self.client.post(
            f'/api/v1/equipment/{self.equipment.id}/documents/',
            {
                'title': 'No permitido',
                'document_type': EquipmentDocument.DocumentType.OTHER,
                'file': exe,
            },
            format='multipart',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('file', response.data)

    # 5. Audit log
    def test_upload_and_delete_create_audit_entries(self):
        self.client.force_authenticate(self.planner)
        create = self.client.post(
            f'/api/v1/equipment/{self.equipment.id}/documents/',
            {
                'title': 'Auditable',
                'document_type': EquipmentDocument.DocumentType.MANUAL,
                'file': self._pdf_upload('audit.pdf'),
            },
            format='multipart',
        )
        self.assertEqual(create.status_code, status.HTTP_201_CREATED, create.data)
        doc_id = create.data['id']
        self.assertTrue(
            AuditLog.objects.filter(
                entity_type='EquipmentDocument', entity_id=str(doc_id), action='CREATE',
            ).exists(),
        )
        delete = self.client.delete(f'/api/v1/equipment-documents/{doc_id}/')
        self.assertEqual(delete.status_code, status.HTTP_204_NO_CONTENT)
        # soft-delete → UPDATE audit (is_active True→False)
        updates = AuditLog.objects.filter(
            entity_type='EquipmentDocument', entity_id=str(doc_id), action='UPDATE',
        )
        self.assertTrue(updates.exists())
        self.assertIn('is_active', updates.first().changes)

    def test_soft_delete_hides_document_from_list(self):
        doc = EquipmentDocument.objects.create(
            equipment=self.equipment, title='To delete',
            document_type=EquipmentDocument.DocumentType.OTHER,
            file=self._pdf_upload('del.pdf'),
        )
        self.client.force_authenticate(self.planner)
        self.client.delete(f'/api/v1/equipment-documents/{doc.id}/')
        doc.refresh_from_db()
        self.assertFalse(doc.is_active)
        response = self.client.get(f'/api/v1/equipment/{self.equipment.id}/documents/')
        titles = [d['title'] for d in response.data]
        self.assertNotIn('To delete', titles)


class StandardPaginationTests(APITestCase):
    """Phase 2 Bloque 2.A.7.1 — `core.pagination.StandardPagination`
    enables the ``?page_size=`` query param across the whole API.

    Bug preexistente expuesto durante el smoke 2.A.7 sobre tenant
    AUS (~116 equipos). DRF's stock `PageNumberPagination` ignora
    `?page_size=` salvo que se configure `page_size_query_param`,
    así que `equipmentApi.list({page_size: 500})` silenciosamente
    recibía solo los primeros 25 equipos. El q-select de
    MaintenancePlanFormPage entonces no podía matchear los UUIDs
    de equipos del plan que caían fuera de los primeros 25, y
    los renderizaba como chips de UUID crudo.

    Validamos sobre `/api/v1/equipment/` como endpoint
    representativo — el comportamiento es global vía
    `DEFAULT_PAGINATION_CLASS`, así que cualquier endpoint
    paginado del proyecto se beneficia.
    """

    def setUp(self):
        self.company = Company.objects.create(
            name='Pagination Co', code='PAGCO',
        )
        self.division = Division.objects.create(
            company=self.company, code='PD1', name='Pag Div',
        )
        self.area = Area.objects.create(
            division=self.division, code='PA1', name='Pag Area',
        )
        self.user = User.objects.create_user(
            username='pag_user', password='pwd-pag-12345',
            company=self.company, division=self.division,
            role=User.Role.PLANNER,
        )
        # 60 equipos: más del default (25) pero menos del cap (500),
        # así podemos validar las 3 ramas de paginación.
        for idx in range(60):
            Equipment.objects.create(
                area=self.area,
                name=f'Eq {idx:03d}',
                code=f'PAG-{idx:03d}',
                criticality='C_GENERAL',
                status='OPERATIONAL',
            )
        self.client.force_authenticate(self.user)

    def test_pagination_default_when_no_param(self):
        # Sin ?page_size: comportamiento histórico (25 items).
        response = self.client.get('/api/v1/equipment/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 25)
        self.assertEqual(response.data['count'], 60)

    def test_pagination_respects_page_size_query_param(self):
        # ?page_size=50 devuelve hasta 50 items en una sola página.
        response = self.client.get('/api/v1/equipment/?page_size=50')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 50)
        self.assertEqual(response.data['count'], 60)

    def test_pagination_caps_at_max_page_size(self):
        # ?page_size=999 capea a max_page_size=500, no error 400.
        # Sólo 60 equipos en este tenant, así que esperamos 60 (no
        # error). El test demuestra que valores grandes son
        # aceptados sin explotar.
        response = self.client.get('/api/v1/equipment/?page_size=999')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 60)
        self.assertEqual(response.data['count'], 60)
