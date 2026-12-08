from rest_framework import serializers

from assets.models import Equipment

from .models import (
    MeasurementPoint,
    PredictiveReading,
    PredictiveRoute,
    PredictiveRouteExecution,
    PredictiveRoutePoint,
    PredictiveTechnique,
    ScadaAlarmConfig,
    ScadaReading,
    ScadaSourceSystem,
    ScadaTag,
    UnitOfMeasure,
)


def _compare(lhs, rhs, strict=True):
    """True when both values present and `lhs < rhs` (or `<=` when not strict)."""
    if lhs is None or rhs is None:
        return True
    return lhs < rhs if strict else lhs <= rhs


class PredictiveTechniqueSerializer(serializers.ModelSerializer):
    class Meta:
        model = PredictiveTechnique
        fields = [
            'id', 'code', 'name', 'description', 'standard_reference',
            'required_equipment', 'required_certification', 'is_active',
        ]


class PredictiveTechniqueWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = PredictiveTechnique
        fields = [
            'id', 'code', 'name', 'description', 'standard_reference',
            'required_equipment', 'required_certification', 'is_active',
        ]
        read_only_fields = ['id']

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_code(self, code):
        company_id = self._company_id()
        qs = PredictiveTechnique.objects.filter(company_id=company_id, code=code)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                'Ya existe una técnica predictiva con este código en tu empresa.',
            )
        return code


class MeasurementPointListSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True)
    technique_code = serializers.CharField(source='technique.code', read_only=True)
    technique_name = serializers.CharField(source='technique.name', read_only=True)
    latest_reading = serializers.SerializerMethodField()

    class Meta:
        model = MeasurementPoint
        fields = [
            'id', 'code', 'name', 'equipment', 'equipment_code', 'equipment_name',
            'technique', 'technique_code', 'technique_name',
            'parameter', 'unit', 'direction',
            'normal_min', 'normal_max', 'warning_value', 'critical_value',
            'warning_low', 'warning_high', 'critical_low', 'critical_high',
            'alarm_type', 'measurement_frequency_days', 'is_active', 'latest_reading',
        ]

    def get_latest_reading(self, obj):
        r = obj.readings.first()
        if not r:
            return None
        return {
            'value': str(r.value),
            'condition': r.condition,
            'reading_date': r.reading_date.isoformat(),
        }


class MeasurementPointDetailSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True)
    component_name = serializers.CharField(source='component.name', read_only=True, default=None)
    technique = PredictiveTechniqueSerializer(read_only=True)

    class Meta:
        model = MeasurementPoint
        fields = '__all__'


class PredictiveRoutePointSerializer(serializers.ModelSerializer):
    point = MeasurementPointListSerializer(read_only=True)

    class Meta:
        model = PredictiveRoutePoint
        fields = ['id', 'order', 'point']


class PredictiveRouteListSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)
    technique_name = serializers.CharField(source='technique.name', read_only=True)
    technique_code = serializers.CharField(source='technique.code', read_only=True)
    point_count = serializers.IntegerField(source='route_points.count', read_only=True)
    assigned_to_name = serializers.CharField(source='assigned_to.get_full_name', read_only=True, default=None)

    class Meta:
        model = PredictiveRoute
        fields = [
            'id', 'code', 'name', 'division', 'division_name',
            'technique', 'technique_name', 'technique_code',
            'frequency_days', 'estimated_duration_minutes', 'point_count',
            'assigned_to', 'assigned_to_name', 'is_active',
        ]


class PredictiveRouteDetailSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)
    technique = PredictiveTechniqueSerializer(read_only=True)
    route_points = PredictiveRoutePointSerializer(many=True, read_only=True)
    assigned_to_name = serializers.CharField(source='assigned_to.get_full_name', read_only=True, default=None)

    class Meta:
        model = PredictiveRoute
        fields = '__all__'


class PredictiveReadingSerializer(serializers.ModelSerializer):
    point_code = serializers.CharField(source='point.code', read_only=True)
    point_name = serializers.CharField(source='point.name', read_only=True)
    equipment_code = serializers.CharField(source='point.equipment.code', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.get_full_name', read_only=True, default=None)
    unit = serializers.CharField(source='point.unit', read_only=True)
    wo_number = serializers.CharField(source='generated_work_order.number', read_only=True, default=None)

    class Meta:
        model = PredictiveReading
        fields = [
            'id', 'point', 'point_code', 'point_name', 'equipment_code',
            'value', 'secondary_value', 'unit', 'reading_date',
            'recorded_by', 'recorded_by_name', 'condition',
            'spectrum_file', 'thermogram_file', 'notes',
            'generated_work_order', 'wo_number', 'synced',
        ]


class PredictiveReadingWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = PredictiveReading
        fields = ['point', 'route_execution', 'value', 'secondary_value', 'reading_date', 'notes', 'spectrum_file', 'thermogram_file']

    def create(self, validated_data):
        validated_data['recorded_by'] = self.context['request'].user
        reading = super().create(validated_data)
        from .services import evaluate_reading
        evaluate_reading(reading)
        return reading


class PredictiveRouteExecutionSerializer(serializers.ModelSerializer):
    route_code = serializers.CharField(source='route.code', read_only=True)
    route_name = serializers.CharField(source='route.name', read_only=True)
    division_id = serializers.UUIDField(source='route.division_id', read_only=True)
    division_name = serializers.CharField(source='route.division.name', read_only=True, default=None)
    executed_by_name = serializers.CharField(source='executed_by.get_full_name', read_only=True, default=None)
    readings_summary = serializers.SerializerMethodField()

    class Meta:
        model = PredictiveRouteExecution
        fields = [
            'id', 'route', 'route_code', 'route_name', 'division_id', 'division_name',
            'executed_by', 'executed_by_name',
            'started_at', 'completed_at', 'status',
            'points_measured', 'points_total', 'observations',
            'readings_summary',
        ]

    def get_readings_summary(self, obj):
        # Etapa 5 compliance: expose alarm_type so the frontend can render
        # UPPER/LOWER vs RANGE thresholds correctly in historical views.
        readings = obj.readings.select_related('point').all()
        return [
            {
                'id': str(r.id),
                'point_id': str(r.point_id),
                'point_code': r.point.code,
                'point_name': r.point.name,
                'parameter': r.point.parameter,
                'unit': r.point.unit,
                'alarm_type': r.point.alarm_type,
                'value': float(r.value) if r.value is not None else None,
                'secondary_value': float(r.secondary_value) if r.secondary_value is not None else None,
                'condition': r.condition,
                'reading_date': r.reading_date.isoformat() if r.reading_date else None,
            }
            for r in readings
        ]


class MeasurementPointWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = MeasurementPoint
        fields = [
            'id', 'equipment', 'component', 'technique', 'name', 'code',
            'location_description', 'parameter', 'unit', 'direction',
            'normal_min', 'normal_max',
            'warning_value', 'critical_value',
            'warning_low', 'warning_high', 'critical_low', 'critical_high',
            'alarm_type', 'measurement_frequency_days', 'photo', 'is_active',
        ]
        read_only_fields = ['id']

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_equipment(self, equipment):
        company_id = self._company_id()
        if company_id and equipment.area.division.company_id != company_id:
            raise serializers.ValidationError('El equipo no pertenece a tu empresa.')
        return equipment

    def validate_component(self, component):
        if component is None:
            return component
        company_id = self._company_id()
        if company_id and component.equipment.area.division.company_id != company_id:
            raise serializers.ValidationError('El componente no pertenece a tu empresa.')
        return component

    def validate_technique(self, technique):
        company_id = self._company_id()
        if company_id and technique.company_id != company_id:
            raise serializers.ValidationError('La técnica no pertenece a tu empresa.')
        return technique

    def validate_code(self, code):
        # Unique-per-tenant: scope vía equipment.area.division.company_id.
        company_id = self._company_id()
        qs = MeasurementPoint.objects.filter(code=code)
        if company_id:
            qs = qs.filter(equipment__area__division__company_id=company_id)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Ya existe un punto de medición con este código en tu empresa.')
        return code

    def _merged(self, attrs, field):
        if field in attrs:
            return attrs[field]
        return getattr(self.instance, field, None) if self.instance else None

    def validate(self, attrs):
        alarm_type = self._merged(attrs, 'alarm_type') or MeasurementPoint.AlarmType.UPPER
        normal_min = self._merged(attrs, 'normal_min')
        normal_max = self._merged(attrs, 'normal_max')
        warning_value = self._merged(attrs, 'warning_value')
        critical_value = self._merged(attrs, 'critical_value')
        warning_low = self._merged(attrs, 'warning_low')
        warning_high = self._merged(attrs, 'warning_high')
        critical_low = self._merged(attrs, 'critical_low')
        critical_high = self._merged(attrs, 'critical_high')

        if normal_min is not None and normal_max is not None and normal_min >= normal_max:
            raise serializers.ValidationError(
                {'normal_min': 'normal_min debe ser menor que normal_max.'},
            )

        if alarm_type == MeasurementPoint.AlarmType.UPPER:
            if any(v is not None for v in (warning_low, warning_high, critical_low, critical_high)):
                raise serializers.ValidationError(
                    'Los campos warning_low/high y critical_low/high solo aplican a alarm_type=RANGE.',
                )
            # Expected order: normal_min < normal_max < warning_value < critical_value
            if not _compare(normal_max, warning_value):
                raise serializers.ValidationError(
                    {'warning_value': 'warning_value debe ser mayor que normal_max (UPPER).'},
                )
            if not _compare(warning_value, critical_value):
                raise serializers.ValidationError(
                    {'critical_value': 'critical_value debe ser mayor que warning_value (UPPER).'},
                )
        elif alarm_type == MeasurementPoint.AlarmType.LOWER:
            if any(v is not None for v in (warning_low, warning_high, critical_low, critical_high)):
                raise serializers.ValidationError(
                    'Los campos warning_low/high y critical_low/high solo aplican a alarm_type=RANGE.',
                )
            # Expected order: critical_value < warning_value < normal_min < normal_max
            if not _compare(warning_value, normal_min):
                raise serializers.ValidationError(
                    {'warning_value': 'warning_value debe ser menor que normal_min (LOWER).'},
                )
            if not _compare(critical_value, warning_value):
                raise serializers.ValidationError(
                    {'critical_value': 'critical_value debe ser menor que warning_value (LOWER).'},
                )
        elif alarm_type == MeasurementPoint.AlarmType.RANGE:
            if warning_value is not None or critical_value is not None:
                raise serializers.ValidationError(
                    {'warning_value': 'Para RANGE use warning_low/high y critical_low/high en lugar de warning_value/critical_value.'},
                )
            # Expected order (each side is optional):
            #   critical_low < warning_low < normal_min < normal_max < warning_high < critical_high
            if not _compare(critical_low, warning_low):
                raise serializers.ValidationError(
                    {'warning_low': 'warning_low debe ser mayor que critical_low.'},
                )
            if not _compare(warning_low, normal_min):
                raise serializers.ValidationError(
                    {'warning_low': 'warning_low debe ser menor que normal_min.'},
                )
            if not _compare(normal_max, warning_high):
                raise serializers.ValidationError(
                    {'warning_high': 'warning_high debe ser mayor que normal_max.'},
                )
            if not _compare(warning_high, critical_high):
                raise serializers.ValidationError(
                    {'critical_high': 'critical_high debe ser mayor que warning_high.'},
                )
        return attrs


class ScadaAlarmConfigSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True)
    tag_name = serializers.CharField(source='scada_tag.tag_name', read_only=True)
    # Derived from scada_tag by default; overridable via explicit
    # unit_of_measure FK on the alarm. These read-only shortcuts match what
    # the old CharFields (`unit`, `source_system`) returned, so clients can
    # keep rendering the table the same way.
    unit = serializers.SerializerMethodField()
    unit_symbol = serializers.SerializerMethodField()
    source_system = serializers.SerializerMethodField()
    source_system_id = serializers.UUIDField(
        source='scada_tag.source_system_id', read_only=True,
    )

    class Meta:
        model = ScadaAlarmConfig
        fields = [
            'id', 'equipment', 'equipment_code', 'equipment_name',
            'scada_tag', 'tag_name', 'parameter', 'description',
            'alarm_value', 'trip_value', 'alarm_type',
            'unit_of_measure', 'unit', 'unit_symbol',
            'source_system', 'source_system_id',
            'is_active',
        ]
        read_only_fields = ['id', 'parameter', 'equipment']

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def _effective_unit(self, obj):
        if obj.unit_of_measure_id:
            return obj.unit_of_measure
        if obj.scada_tag_id and obj.scada_tag.unit_of_measure_id:
            return obj.scada_tag.unit_of_measure
        return None

    def get_unit(self, obj):
        unit = self._effective_unit(obj)
        return unit.symbol if unit else ''

    def get_unit_symbol(self, obj):
        unit = self._effective_unit(obj)
        return unit.symbol if unit else ''

    def get_source_system(self, obj):
        if obj.scada_tag_id and obj.scada_tag.source_system_id:
            return obj.scada_tag.source_system.name
        return None

    def validate_scada_tag(self, tag):
        if tag is None:
            raise serializers.ValidationError('scada_tag es requerido.')
        company_id = self._company_id()
        if company_id and tag.company_id != company_id:
            raise serializers.ValidationError('El tag SCADA no pertenece a tu empresa.')
        return tag

    def validate_unit_of_measure(self, unit):
        # Global catalog — any authenticated user can reference it. Only
        # guard against inactive units.
        if unit is not None and not unit.is_active:
            raise serializers.ValidationError('La unidad de medida está inactiva.')
        return unit

    def validate(self, attrs):
        # Resolve the effective tag (may be coming from the instance on a PATCH).
        tag = attrs.get('scada_tag') or getattr(self.instance, 'scada_tag', None)
        if tag is None:
            raise serializers.ValidationError({'scada_tag': 'Este campo es requerido.'})

        # Derive equipment + parameter from the tag — the client never sets
        # them directly anymore. perform_create/update will mirror these.
        attrs['equipment'] = tag.equipment
        attrs['parameter'] = tag.tag_name

        alarm_type = attrs.get('alarm_type') or getattr(self.instance, 'alarm_type', None)
        alarm_value = attrs.get('alarm_value', getattr(self.instance, 'alarm_value', None))
        trip_value = attrs.get('trip_value', getattr(self.instance, 'trip_value', None))

        if trip_value is not None and alarm_value is not None and alarm_type:
            # HIGH/HIGH_HIGH: trip must be above alarm. LOW/LOW_LOW: trip must
            # be below alarm. This mirrors ISA-18.2 semantics: the "trip" value
            # is the escalated (worse) threshold.
            if alarm_type in ('HIGH', 'HIGH_HIGH') and trip_value <= alarm_value:
                raise serializers.ValidationError(
                    {'trip_value': 'trip_value debe ser mayor que alarm_value para alarmas HIGH/HIGH_HIGH.'},
                )
            if alarm_type in ('LOW', 'LOW_LOW') and trip_value >= alarm_value:
                raise serializers.ValidationError(
                    {'trip_value': 'trip_value debe ser menor que alarm_value para alarmas LOW/LOW_LOW.'},
                )
        return attrs


# ---------------------------------------------------------------------------
# Etapa F — SCADA master catalogs (unit of measure, source system, tag)
# ---------------------------------------------------------------------------


class UnitOfMeasureSerializer(serializers.ModelSerializer):
    class Meta:
        model = UnitOfMeasure
        fields = [
            'id', 'code', 'symbol', 'name', 'category',
            'description', 'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_code(self, code):
        qs = UnitOfMeasure.objects.filter(code=code)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Ya existe una unidad de medida con este código.')
        return code


class ScadaSourceSystemSerializer(serializers.ModelSerializer):
    tag_count = serializers.IntegerField(source='tags.count', read_only=True)

    class Meta:
        model = ScadaSourceSystem
        fields = [
            'id', 'code', 'name', 'vendor', 'protocol',
            'host', 'input_port', 'output_port',
            'description', 'is_active', 'tag_count',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'tag_count', 'created_at', 'updated_at']

    def _company_id(self):
        # `scope_company_id` is injected by the viewset and mirrors either
        # the user's company (tenant flow) or the `?company=<id>` param
        # (PLATFORM_ADMIN flow). Fallback to request.user.company_id for
        # code paths that don't go through the viewset.
        scope = self.context.get('scope_company_id')
        if scope:
            return scope
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_code(self, code):
        company_id = self._company_id()
        qs = ScadaSourceSystem.objects.filter(company_id=company_id, code=code)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                'Ya existe un sistema SCADA con este código en tu empresa.',
            )
        return code


class ScadaTagSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True)
    source_system_code = serializers.CharField(source='source_system.code', read_only=True)
    source_system_name = serializers.CharField(source='source_system.name', read_only=True)
    unit_symbol = serializers.CharField(source='unit_of_measure.symbol', read_only=True, default='')
    unit_name = serializers.CharField(source='unit_of_measure.name', read_only=True, default='')
    alarm_count = serializers.IntegerField(source='alarms.count', read_only=True)

    class Meta:
        model = ScadaTag
        fields = [
            'id', 'equipment', 'equipment_code', 'equipment_name',
            'source_system', 'source_system_code', 'source_system_name',
            'tag_name', 'description', 'measurement_type',
            'unit_of_measure', 'unit_symbol', 'unit_name',
            'is_active', 'alarm_count',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'alarm_count', 'created_at', 'updated_at']

    def _company_id(self):
        # Matches ScadaSourceSystemSerializer: prefer the viewset-injected
        # scope so PLATFORM_ADMIN acting on behalf of a tenant still
        # enforces multi-tenant checks against the target company.
        scope = self.context.get('scope_company_id')
        if scope:
            return scope
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_equipment(self, equipment):
        company_id = self._company_id()
        if company_id and equipment.area.division.company_id != company_id:
            raise serializers.ValidationError('El equipo no pertenece a tu empresa.')
        return equipment

    def validate_source_system(self, source):
        company_id = self._company_id()
        if company_id and source.company_id != company_id:
            raise serializers.ValidationError('El sistema SCADA no pertenece a tu empresa.')
        return source

    def validate_unit_of_measure(self, unit):
        if unit is not None and not unit.is_active:
            raise serializers.ValidationError('La unidad de medida está inactiva.')
        return unit

    def validate(self, attrs):
        # Enforce unique (company, equipment, tag_name) early with a
        # friendly message — the DB constraint would still catch it, but
        # this gives a per-field error.
        company_id = self._company_id()
        equipment = attrs.get('equipment') or getattr(self.instance, 'equipment', None)
        tag_name = attrs.get('tag_name') or getattr(self.instance, 'tag_name', None)
        if company_id and equipment and tag_name:
            qs = ScadaTag.objects.filter(
                company_id=company_id, equipment=equipment, tag_name=tag_name,
            )
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {'tag_name': 'Ya existe un tag con este nombre para el equipo.'},
                )
        return attrs


class ScadaReadingSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True)
    alarm_description = serializers.CharField(source='alarm_triggered.description', read_only=True, default=None)

    class Meta:
        model = ScadaReading
        fields = [
            'id', 'equipment', 'equipment_code', 'equipment_name',
            'tag_name', 'value', 'unit', 'timestamp',
            'alarm_triggered', 'alarm_description', 'severity', 'source',
            'created_at',
        ]


class ScadaReadingWriteSerializer(serializers.Serializer):
    """Input for POST /scada/readings/ from a SCADA bridge.

    Resolves `equipment_code` against `request.scada_company` (set by
    ScadaIngestionPermission). The underlying ScadaAlarmConfig match uses
    the `parameter` field on the alarm config, but the API keeps the
    SCADA-idiomatic `tag_name` name for the payload.
    """

    equipment_code = serializers.CharField(max_length=30)
    tag_name = serializers.CharField(max_length=100)
    value = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit = serializers.CharField(max_length=30, required=False, allow_blank=True, default='')
    timestamp = serializers.DateTimeField(required=False)

    def _company(self):
        request = self.context.get('request')
        return getattr(request, 'scada_company', None) if request else None

    def validate_equipment_code(self, code):
        company = self._company()
        if company is None:
            raise serializers.ValidationError('Token SCADA no resuelve empresa.')
        try:
            equipment = Equipment.objects.select_related('area__division').get(
                code=code,
                area__division__company=company,
                is_active=True,
            )
        except Equipment.DoesNotExist:
            raise serializers.ValidationError(
                f'No existe un equipo con código "{code}" en esta empresa.',
            )
        self._equipment = equipment
        return code

    def create(self, validated_data):
        from django.utils import timezone

        from .services import evaluate_scada_reading

        equipment = self._equipment
        timestamp = validated_data.get('timestamp') or timezone.now()
        source = validated_data.get('source', 'REST')
        reading = ScadaReading.objects.create(
            equipment=equipment,
            tag_name=validated_data['tag_name'],
            value=validated_data['value'],
            unit=validated_data.get('unit') or '',
            timestamp=timestamp,
            source=source,
        )
        evaluate_scada_reading(reading)
        return reading
