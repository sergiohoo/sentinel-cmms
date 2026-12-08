from rest_framework import serializers

from .models import (
    LubricantCatalog,
    LubricationExecution,
    LubricationPoint,
    LubricationRoute,
    LubricationRoutePoint,
    OilAnalysisSample,
    OilAnalysisThreshold,
)


# ---------------------------------------------------------------------------
# Lubricant Catalog
# ---------------------------------------------------------------------------

class LubricantCatalogListSerializer(serializers.ModelSerializer):
    class Meta:
        model = LubricantCatalog
        fields = ['id', 'name', 'brand', 'specification', 'lubricant_type', 'viscosity_grade', 'base_type', 'is_active']


class LubricantCatalogWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = LubricantCatalog
        fields = [
            'id', 'name', 'brand', 'specification', 'lubricant_type',
            'viscosity_grade', 'base_type', 'application',
            'operating_temp_min', 'operating_temp_max',
            'approved_equivalents', 'safety_datasheet_url', 'is_active',
        ]
        read_only_fields = ['id']

    def create(self, validated_data):
        validated_data['company'] = self.context['request'].user.company
        return super().create(validated_data)


class LubricantCatalogDetailSerializer(serializers.ModelSerializer):
    thresholds = serializers.SerializerMethodField()

    class Meta:
        model = LubricantCatalog
        fields = '__all__'

    def get_thresholds(self, obj):
        return OilAnalysisThresholdSerializer(obj.thresholds.all(), many=True).data


# ---------------------------------------------------------------------------
# Lubrication Points
# ---------------------------------------------------------------------------

class LubricationPointListSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True)
    lubricant_name = serializers.CharField(source='lubricant.name', read_only=True)
    lubricant_brand = serializers.CharField(source='lubricant.brand', read_only=True)
    last_execution = serializers.SerializerMethodField()

    class Meta:
        model = LubricationPoint
        fields = [
            'id', 'code', 'name', 'equipment', 'equipment_code', 'equipment_name',
            'lubricant', 'lubricant_name', 'lubricant_brand', 'method',
            'quantity', 'quantity_unit', 'frequency_type', 'frequency_days',
            'requires_equipment_stopped', 'is_active', 'last_execution',
        ]

    def get_last_execution(self, obj):
        last = obj.executions.first()
        if not last:
            return None
        return {
            'executed_at': last.executed_at.isoformat(),
            'status': last.status,
            'executed_by': last.executed_by.get_full_name() if last.executed_by else None,
        }


class LubricationPointDetailSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True)
    component_name = serializers.CharField(source='component.name', read_only=True, default=None)
    lubricant = LubricantCatalogListSerializer(read_only=True)

    class Meta:
        model = LubricationPoint
        fields = '__all__'


class LubricationPointWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = LubricationPoint
        fields = [
            'id', 'equipment', 'component', 'name', 'code',
            'lubricant', 'method', 'quantity', 'quantity_unit', 'total_capacity',
            'frequency_type', 'frequency_days', 'access_instructions',
            'requires_equipment_stopped', 'safety_notes', 'photo',
            'map_position_x', 'map_position_y', 'is_active',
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

    def validate_lubricant(self, lubricant):
        company_id = self._company_id()
        if company_id and lubricant.company_id != company_id:
            raise serializers.ValidationError('El lubricante no pertenece a tu empresa.')
        return lubricant

    def validate_code(self, code):
        # Unique-per-tenant: scope vía equipment.area.division.company_id del usuario.
        company_id = self._company_id()
        qs = LubricationPoint.objects.filter(code=code)
        if company_id:
            qs = qs.filter(equipment__area__division__company_id=company_id)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                'Ya existe un punto de lubricación con este código en tu empresa.',
            )
        return code


# ---------------------------------------------------------------------------
# Lubrication Routes
# ---------------------------------------------------------------------------

class LubricationRoutePointSerializer(serializers.ModelSerializer):
    point = LubricationPointListSerializer(read_only=True)

    class Meta:
        model = LubricationRoutePoint
        fields = ['id', 'order', 'point', 'special_instructions']


class LubricationRouteListSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)
    point_count = serializers.IntegerField(source='route_points.count', read_only=True)

    class Meta:
        model = LubricationRoute
        fields = [
            'id', 'code', 'name', 'division', 'division_name',
            'frequency_type', 'estimated_duration_minutes', 'point_count', 'is_active',
        ]


class LubricationRouteDetailSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)
    route_points = LubricationRoutePointSerializer(many=True, read_only=True)

    class Meta:
        model = LubricationRoute
        fields = '__all__'


class LubricationRoutePointNestedSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(required=False)

    class Meta:
        model = LubricationRoutePoint
        fields = ['id', 'point', 'order', 'special_instructions']


class LubricationRouteWriteSerializer(serializers.ModelSerializer):
    route_points = LubricationRoutePointNestedSerializer(many=True, required=False)

    class Meta:
        model = LubricationRoute
        fields = [
            'id', 'division', 'name', 'code', 'frequency_type',
            'estimated_duration_minutes', 'assigned_specialty', 'is_active',
            'route_points',
        ]
        read_only_fields = ['id']

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_division(self, division):
        company_id = self._company_id()
        if company_id and division.company_id != company_id:
            raise serializers.ValidationError('La división no pertenece a tu empresa.')
        return division

    def validate_code(self, code):
        # Unique-per-tenant: scope vía division.company_id del usuario.
        company_id = self._company_id()
        qs = LubricationRoute.objects.filter(code=code)
        if company_id:
            qs = qs.filter(division__company_id=company_id)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                'Ya existe una ruta de lubricación con este código en tu empresa.',
            )
        return code

    def validate_route_points(self, items):
        company_id = self._company_id()
        if not company_id:
            return items
        for item in items:
            point = item.get('point')
            if point and point.equipment.area.division.company_id != company_id:
                raise serializers.ValidationError(
                    f'El punto {point.code} no pertenece a tu empresa.',
                )
        return items

    def create(self, validated_data):
        items_data = validated_data.pop('route_points', [])
        route = LubricationRoute.objects.create(**validated_data)
        for idx, item in enumerate(items_data, start=1):
            item.pop('id', None)
            item.setdefault('order', idx)
            LubricationRoutePoint.objects.create(route=route, **item)
        return route

    def update(self, instance, validated_data):
        items_data = validated_data.pop('route_points', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if items_data is not None:
            incoming_ids = {item.get('id') for item in items_data if item.get('id')}
            instance.route_points.exclude(id__in=incoming_ids).delete()
            for idx, item in enumerate(items_data, start=1):
                item_id = item.pop('id', None)
                item['order'] = item.get('order') or idx
                if item_id:
                    LubricationRoutePoint.objects.filter(
                        id=item_id, route=instance,
                    ).update(**item)
                else:
                    LubricationRoutePoint.objects.create(route=instance, **item)
        return instance


# ---------------------------------------------------------------------------
# Lubrication Executions
# ---------------------------------------------------------------------------

class LubricationExecutionSerializer(serializers.ModelSerializer):
    point_code = serializers.CharField(source='point.code', read_only=True)
    point_name = serializers.CharField(source='point.name', read_only=True)
    equipment_code = serializers.CharField(source='point.equipment.code', read_only=True)
    executed_by_name = serializers.CharField(source='executed_by.get_full_name', read_only=True, default=None)
    lubricant_name = serializers.CharField(source='lubricant_used.name', read_only=True)

    class Meta:
        model = LubricationExecution
        fields = '__all__'


class LubricationExecutionWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = LubricationExecution
        fields = [
            'route', 'point', 'executed_at', 'quantity_applied',
            'lubricant_used', 'status', 'skip_reason', 'observations', 'photo',
        ]

    def create(self, validated_data):
        validated_data['executed_by'] = self.context['request'].user
        return super().create(validated_data)


class LubricationExecutionBatchSerializer(serializers.Serializer):
    route = serializers.UUIDField()
    executions = LubricationExecutionWriteSerializer(many=True)


# ---------------------------------------------------------------------------
# Oil Analysis
# ---------------------------------------------------------------------------

class OilAnalysisThresholdSerializer(serializers.ModelSerializer):
    lubricant_name = serializers.CharField(source='lubricant.name', read_only=True)

    class Meta:
        model = OilAnalysisThreshold
        fields = [
            'id', 'lubricant', 'lubricant_name', 'parameter',
            'warning_min', 'warning_max',
            'critical_min', 'critical_max', 'unit',
        ]
        read_only_fields = ['id']

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_lubricant(self, lubricant):
        if lubricant is None:
            return lubricant
        company_id = self._company_id()
        if company_id and lubricant.company_id != company_id:
            raise serializers.ValidationError('El lubricante no pertenece a tu empresa.')
        return lubricant

    def validate(self, attrs):
        warning_min = attrs.get('warning_min', getattr(self.instance, 'warning_min', None))
        warning_max = attrs.get('warning_max', getattr(self.instance, 'warning_max', None))
        critical_min = attrs.get('critical_min', getattr(self.instance, 'critical_min', None))
        critical_max = attrs.get('critical_max', getattr(self.instance, 'critical_max', None))

        if all(v is None for v in (warning_min, warning_max, critical_min, critical_max)):
            raise serializers.ValidationError(
                'Debe definirse al menos un umbral (warning_min/max o critical_min/max).',
            )

        if warning_min is not None and warning_max is not None and warning_min > warning_max:
            raise serializers.ValidationError(
                {'warning_min': 'warning_min no puede ser mayor que warning_max.'},
            )
        if critical_min is not None and critical_max is not None and critical_min > critical_max:
            raise serializers.ValidationError(
                {'critical_min': 'critical_min no puede ser mayor que critical_max.'},
            )
        if warning_max is not None and critical_max is not None and warning_max > critical_max:
            raise serializers.ValidationError(
                {'warning_max': 'warning_max no puede exceder critical_max (banda superior).'},
            )
        if warning_min is not None and critical_min is not None and warning_min < critical_min:
            raise serializers.ValidationError(
                {'warning_min': 'warning_min no puede ser menor que critical_min (banda inferior).'},
            )
        return attrs


class OilAnalysisSampleListSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='lubrication_point.equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='lubrication_point.equipment.name', read_only=True)
    point_name = serializers.CharField(source='lubrication_point.name', read_only=True)

    class Meta:
        model = OilAnalysisSample
        fields = [
            'id', 'sample_number', 'equipment_code', 'equipment_name', 'point_name',
            'status', 'overall_condition', 'sampled_at', 'oil_hours', 'equipment_hours',
        ]


class OilAnalysisSampleDetailSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='lubrication_point.equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='lubrication_point.equipment.name', read_only=True)
    point_name = serializers.CharField(source='lubrication_point.name', read_only=True)
    lubricant_name = serializers.CharField(source='lubrication_point.lubricant.name', read_only=True)
    sampled_by_name = serializers.CharField(source='sampled_by.get_full_name', read_only=True, default=None)
    closed_by_name = serializers.CharField(source='closed_by.get_full_name', read_only=True, default=None)
    thresholds = serializers.SerializerMethodField()

    class Meta:
        model = OilAnalysisSample
        fields = '__all__'

    def get_thresholds(self, obj):
        ths = OilAnalysisThreshold.objects.filter(lubricant=obj.lubrication_point.lubricant)
        return OilAnalysisThresholdSerializer(ths, many=True).data


class OilAnalysisSampleWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = OilAnalysisSample
        fields = [
            'lubrication_point', 'work_order', 'sample_number',
            'sampled_at', 'sent_to_lab', 'sent_at', 'oil_hours', 'equipment_hours',
        ]

    def create(self, validated_data):
        validated_data['sampled_by'] = self.context['request'].user
        validated_data['status'] = 'SAMPLED'
        return super().create(validated_data)


class OilAnalysisResultsSerializer(serializers.Serializer):
    viscosity_40 = serializers.DecimalField(max_digits=8, decimal_places=2, required=False)
    viscosity_100 = serializers.DecimalField(max_digits=8, decimal_places=2, required=False)
    tan_value = serializers.DecimalField(max_digits=6, decimal_places=2, required=False)
    tbn_value = serializers.DecimalField(max_digits=6, decimal_places=2, required=False)
    water_content_pct = serializers.DecimalField(max_digits=6, decimal_places=3, required=False)
    iso_cleanliness = serializers.CharField(max_length=30, required=False)
    fe_ppm = serializers.IntegerField(required=False)
    cu_ppm = serializers.IntegerField(required=False)
    cr_ppm = serializers.IntegerField(required=False)
    al_ppm = serializers.IntegerField(required=False)
    si_ppm = serializers.IntegerField(required=False)
    pb_ppm = serializers.IntegerField(required=False)
    sn_ppm = serializers.IntegerField(required=False)
    ferrography_notes = serializers.CharField(required=False, allow_blank=True)
