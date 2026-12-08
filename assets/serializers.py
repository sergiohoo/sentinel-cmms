from rest_framework import serializers

from .models import Component, Equipment, EquipmentDocument, EquipmentMeter, MeterReading, SystemCategory


class SystemCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemCategory
        fields = ['id', 'code', 'name', 'is_active']


class SystemCategoryWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemCategory
        fields = ['id', 'code', 'name', 'is_active']
        read_only_fields = ['id']

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_code(self, code):
        company_id = self._company_id()
        qs = SystemCategory.objects.filter(company_id=company_id, code=code)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                'Ya existe una categoría de sistema con este código en tu empresa.',
            )
        return code


class ComponentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Component
        fields = ['id', 'equipment', 'code', 'name', 'part_number', 'description', 'is_replaceable']


class ComponentWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Component
        fields = ['id', 'equipment', 'code', 'name', 'part_number', 'description', 'is_replaceable']
        read_only_fields = ['id']


class EquipmentMeterListSerializer(serializers.ModelSerializer):
    class Meta:
        model = EquipmentMeter
        fields = ['id', 'name', 'unit', 'current_reading', 'last_reading_date']


class MeterReadingSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.CharField(source='recorded_by.get_full_name', read_only=True, default=None)

    class Meta:
        model = MeterReading
        fields = [
            'id', 'meter', 'value', 'reading_date', 'recorded_by',
            'recorded_by_name', 'source', 'notes',
        ]


class MeterReadingWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = MeterReading
        fields = ['meter', 'value', 'reading_date', 'source', 'notes']

    def create(self, validated_data):
        validated_data['recorded_by'] = self.context['request'].user
        reading = super().create(validated_data)
        # Update current reading on the meter
        meter = reading.meter
        if reading.value > meter.current_reading:
            meter.current_reading = reading.value
            meter.last_reading_date = reading.reading_date
            meter.save(update_fields=['current_reading', 'last_reading_date'])
        return reading


MAX_DOCUMENT_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB

ALLOWED_DOCUMENT_MIME_PREFIXES = (
    'application/pdf',
    'image/png',
    'image/jpeg',
    'image/webp',
    'application/acad',           # legacy DWG
    'image/vnd.dwg',              # DWG
    'image/vnd.dxf',              # DXF
    'application/dxf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument',
    'application/vnd.ms-excel',
)

ALLOWED_DOCUMENT_EXTENSIONS = (
    '.pdf', '.png', '.jpg', '.jpeg', '.webp',
    '.dwg', '.dxf',
    '.doc', '.docx', '.xls', '.xlsx',
)


class EquipmentDocumentSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source='uploaded_by.get_full_name', read_only=True, default=None)
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    file_size = serializers.SerializerMethodField()

    class Meta:
        model = EquipmentDocument
        fields = [
            'id', 'equipment', 'equipment_code', 'title', 'document_type', 'file',
            'uploaded_by', 'uploaded_by_name', 'uploaded_at', 'is_active', 'file_size',
        ]
        read_only_fields = ['id', 'equipment', 'uploaded_by', 'uploaded_at', 'is_active']

    def get_file_size(self, obj):
        try:
            return obj.file.size if obj.file else None
        except (OSError, ValueError):
            return None

    def validate_file(self, file_obj):
        if file_obj is None:
            raise serializers.ValidationError('El archivo es obligatorio.')
        size = getattr(file_obj, 'size', 0)
        if size > MAX_DOCUMENT_UPLOAD_BYTES:
            raise serializers.ValidationError(
                f'El archivo supera el tamaño máximo de {MAX_DOCUMENT_UPLOAD_BYTES // (1024 * 1024)} MB.',
            )
        name = (getattr(file_obj, 'name', '') or '').lower()
        extension_ok = any(name.endswith(ext) for ext in ALLOWED_DOCUMENT_EXTENSIONS)
        content_type = (getattr(file_obj, 'content_type', '') or '').lower()
        mime_ok = any(content_type.startswith(prefix) for prefix in ALLOWED_DOCUMENT_MIME_PREFIXES)
        if not (extension_ok or mime_ok):
            raise serializers.ValidationError(
                'Tipo de archivo no permitido. Usa PDF, imágenes, planos CAD u Office.',
            )
        return file_obj


class EquipmentListSerializer(serializers.ModelSerializer):
    area_name = serializers.CharField(source='area.name', read_only=True)
    division_name = serializers.CharField(source='area.division.name', read_only=True)
    system_category_name = serializers.CharField(source='system_category.name', read_only=True, default=None)

    class Meta:
        model = Equipment
        fields = [
            'id', 'code', 'name', 'brand', 'model', 'status', 'criticality',
            'area', 'area_name', 'division_name', 'system_category_name', 'photo',
            'is_active',
        ]


class EquipmentDetailSerializer(serializers.ModelSerializer):
    area_name = serializers.CharField(source='area.name', read_only=True)
    division_name = serializers.CharField(source='area.division.name', read_only=True)
    division_id = serializers.UUIDField(source='area.division.id', read_only=True)
    system_category = SystemCategorySerializer(read_only=True)
    components = ComponentSerializer(many=True, read_only=True)
    meters = EquipmentMeterListSerializer(many=True, read_only=True)
    documents = EquipmentDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = Equipment
        fields = '__all__'


class EquipmentNestedComponentSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(required=False)

    class Meta:
        model = Component
        fields = ['id', 'code', 'name', 'part_number', 'description', 'is_replaceable']


class EquipmentWriteSerializer(serializers.ModelSerializer):
    components = EquipmentNestedComponentSerializer(many=True, required=False)

    class Meta:
        model = Equipment
        fields = [
            'id', 'area', 'system_category', 'name', 'code', 'serial_number',
            'brand', 'model', 'manufacturer', 'description', 'photo',
            'year_manufactured', 'year_installed', 'criticality', 'status',
            'rated_power', 'rated_capacity', 'operating_conditions',
            'qr_code', 'map_position_x', 'map_position_y', 'components',
        ]
        read_only_fields = ['id']

    def validate_area(self, area):
        request = self.context.get('request')
        if request and getattr(request.user, 'company_id', None):
            if area.division.company_id != request.user.company_id:
                raise serializers.ValidationError(
                    'El área seleccionada no pertenece a tu empresa.',
                )
        return area

    def validate_system_category(self, category):
        if category is None:
            return category
        request = self.context.get('request')
        if request and getattr(request.user, 'company_id', None):
            if category.company_id != request.user.company_id:
                raise serializers.ValidationError(
                    'La categoría del sistema no pertenece a tu empresa.',
                )
        return category

    def _exists_in_company(self, field, value):
        # Unique-per-tenant: el código (o qr) puede repetirse entre empresas,
        # pero no dentro de la misma. Equipment no tiene FK directo a Company,
        # así que scopeamos vía area.division.company_id.
        request = self.context.get('request')
        company_id = getattr(getattr(request, 'user', None), 'company_id', None)
        qs = Equipment.objects.filter(**{field: value})
        if company_id:
            qs = qs.filter(area__division__company_id=company_id)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        return qs.exists()

    def validate_code(self, code):
        if self._exists_in_company('code', code):
            raise serializers.ValidationError('Ya existe un equipo con este código en tu empresa.')
        return code

    def validate_qr_code(self, qr_code):
        if qr_code and self._exists_in_company('qr_code', qr_code):
            raise serializers.ValidationError('Ya existe un equipo con este QR en tu empresa.')
        return qr_code

    def _default_qr(self, code: str) -> str:
        return f'QR-{code}'

    def create(self, validated_data):
        components_data = validated_data.pop('components', [])
        if not validated_data.get('qr_code'):
            validated_data['qr_code'] = self._default_qr(validated_data['code'])
        equipment = Equipment.objects.create(**validated_data)
        for comp in components_data:
            comp.pop('id', None)
            Component.objects.create(equipment=equipment, **comp)
        return equipment

    def update(self, instance, validated_data):
        components_data = validated_data.pop('components', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if not instance.qr_code:
            instance.qr_code = self._default_qr(instance.code)
        instance.save()

        if components_data is not None:
            incoming_ids = {c.get('id') for c in components_data if c.get('id')}
            instance.components.exclude(id__in=incoming_ids).delete()
            for comp in components_data:
                comp_id = comp.pop('id', None)
                if comp_id:
                    Component.objects.filter(id=comp_id, equipment=instance).update(**comp)
                else:
                    Component.objects.create(equipment=instance, **comp)
        return instance
