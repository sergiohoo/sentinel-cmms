from rest_framework import serializers

from .models import (
    ExternalProvider,
    PlannedShutdown,
    ShutdownPhase,
    ShutdownResource,
    ShutdownWorkOrder,
)


class ExternalProviderSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExternalProvider
        fields = '__all__'


class ExternalProviderWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExternalProvider
        fields = [
            'id', 'name', 'contact_name', 'contact_email', 'contact_phone',
            'specialty', 'contract_reference', 'is_active',
        ]
        read_only_fields = ['id']

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_name(self, name):
        company_id = self._company_id()
        qs = ExternalProvider.objects.filter(company_id=company_id, name__iexact=name)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                'Ya existe un proveedor con este nombre en tu empresa.',
            )
        return name

    def create(self, validated_data):
        validated_data['company'] = self.context['request'].user.company
        return super().create(validated_data)


class ShutdownPhaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShutdownPhase
        fields = [
            'id', 'shutdown', 'name', 'order', 'planned_start', 'planned_end',
            'actual_start', 'actual_end', 'status',
        ]
        read_only_fields = ['id']


class ShutdownPhaseNestedSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(required=False)

    class Meta:
        model = ShutdownPhase
        fields = [
            'id', 'name', 'order', 'planned_start', 'planned_end', 'status',
        ]


class ShutdownWorkOrderSerializer(serializers.ModelSerializer):
    wo_number = serializers.CharField(source='work_order.number', read_only=True)
    wo_title = serializers.CharField(source='work_order.title', read_only=True)
    wo_status = serializers.CharField(source='work_order.status', read_only=True)
    wo_equipment_code = serializers.CharField(source='work_order.equipment.code', read_only=True)
    wo_assigned_to = serializers.CharField(source='work_order.assigned_to.get_full_name', read_only=True, default=None)
    wo_estimated_hours = serializers.DecimalField(source='work_order.estimated_hours', max_digits=6, decimal_places=2, read_only=True)
    depends_on_ids = serializers.PrimaryKeyRelatedField(source='depends_on', many=True, read_only=True)
    phase_name = serializers.CharField(source='phase.name', read_only=True)

    class Meta:
        model = ShutdownWorkOrder
        fields = [
            'id', 'shutdown', 'phase', 'phase_name', 'work_order',
            'wo_number', 'wo_title', 'wo_status', 'wo_equipment_code',
            'wo_assigned_to', 'wo_estimated_hours',
            'sequence', 'is_critical_path', 'depends_on_ids', 'notes',
        ]


class ShutdownResourceSerializer(serializers.ModelSerializer):
    provider_name = serializers.CharField(source='provider.name', read_only=True, default=None)

    class Meta:
        model = ShutdownResource
        fields = [
            'id', 'resource_type', 'description', 'provider', 'provider_name',
            'quantity', 'required_from', 'required_until', 'confirmed',
            'cost_estimate', 'notes',
        ]


class PlannedShutdownListSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)
    coordinator_name = serializers.CharField(source='coordinator.get_full_name', read_only=True, default=None)
    equipment_count = serializers.IntegerField(source='equipment.count', read_only=True)
    planned_duration_hours = serializers.FloatField(read_only=True)

    class Meta:
        model = PlannedShutdown
        fields = [
            'id', 'code', 'name', 'shutdown_type', 'status',
            'division', 'division_name', 'coordinator_name',
            'planned_start', 'planned_end', 'planned_duration_hours',
            'equipment_count', 'estimated_man_hours',
        ]


class PlannedShutdownDetailSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)
    coordinator_name = serializers.CharField(source='coordinator.get_full_name', read_only=True, default=None)
    approved_by_name = serializers.CharField(source='approved_by.get_full_name', read_only=True, default=None)
    phases = ShutdownPhaseSerializer(many=True, read_only=True)
    shutdown_work_orders = ShutdownWorkOrderSerializer(many=True, read_only=True)
    resources = ShutdownResourceSerializer(many=True, read_only=True)
    equipment_list = serializers.SerializerMethodField()
    planned_duration_hours = serializers.FloatField(read_only=True)

    class Meta:
        model = PlannedShutdown
        fields = '__all__'

    def get_equipment_list(self, obj):
        return [
            {'id': str(eq.id), 'code': eq.code, 'name': eq.name}
            for eq in obj.equipment.all()
        ]


class PlannedShutdownWriteSerializer(serializers.ModelSerializer):
    phases = ShutdownPhaseNestedSerializer(many=True, required=False)

    class Meta:
        model = PlannedShutdown
        fields = [
            'id', 'division', 'name', 'code', 'shutdown_type', 'status',
            'planned_start', 'planned_end', 'planning_deadline', 'notification_date',
            'estimated_man_hours', 'estimated_cost', 'coordinator',
            'external_resources', 'special_permits', 'notes',
            'equipment', 'phases',
        ]
        read_only_fields = ['id']

    def build_relational_field(self, field_name, relation_info):
        field_class, field_kwargs = super().build_relational_field(field_name, relation_info)
        if field_name == 'equipment':
            field_kwargs['required'] = False
        return field_class, field_kwargs

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_division(self, division):
        company_id = self._company_id()
        if company_id and division.company_id != company_id:
            raise serializers.ValidationError('La división no pertenece a tu empresa.')
        return division

    def validate_code(self, code):
        # Unique-per-tenant: scope vía company_id del usuario.
        company_id = self._company_id()
        qs = PlannedShutdown.objects.filter(code=code)
        if company_id:
            qs = qs.filter(company_id=company_id)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                'Ya existe una parada planificada con este código en tu empresa.',
            )
        return code

    def validate_coordinator(self, user):
        if user is None:
            return user
        company_id = self._company_id()
        if company_id and user.company_id != company_id:
            raise serializers.ValidationError('El coordinador no pertenece a tu empresa.')
        return user

    def validate_equipment(self, equipment_list):
        company_id = self._company_id()
        if not company_id:
            return equipment_list
        for eq in equipment_list:
            if eq.area.division.company_id != company_id:
                raise serializers.ValidationError(
                    f'El equipo {eq.code} no pertenece a tu empresa.',
                )
        return equipment_list

    def validate(self, data):
        planned_start = data.get('planned_start') or (self.instance and self.instance.planned_start)
        planned_end = data.get('planned_end') or (self.instance and self.instance.planned_end)
        if planned_start and planned_end and planned_start >= planned_end:
            raise serializers.ValidationError({
                'planned_end': 'La fecha de fin debe ser posterior al inicio.',
            })
        return data

    def create(self, validated_data):
        validated_data['company'] = self.context['request'].user.company
        phases_data = validated_data.pop('phases', [])
        equipment_list = validated_data.pop('equipment', [])
        shutdown = PlannedShutdown.objects.create(**validated_data)
        if equipment_list:
            shutdown.equipment.set(equipment_list)
        for idx, phase in enumerate(phases_data, start=1):
            phase.pop('id', None)
            phase.setdefault('order', idx)
            ShutdownPhase.objects.create(shutdown=shutdown, **phase)
        return shutdown

    def update(self, instance, validated_data):
        phases_data = validated_data.pop('phases', None)
        equipment_list = validated_data.pop('equipment', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if equipment_list is not None:
            instance.equipment.set(equipment_list)
        if phases_data is not None:
            incoming_ids = {p.get('id') for p in phases_data if p.get('id')}
            instance.phases.exclude(id__in=incoming_ids).delete()
            for idx, phase in enumerate(phases_data, start=1):
                phase_id = phase.pop('id', None)
                phase['order'] = phase.get('order') or idx
                if phase_id:
                    ShutdownPhase.objects.filter(id=phase_id, shutdown=instance).update(**phase)
                else:
                    ShutdownPhase.objects.create(shutdown=instance, **phase)
        return instance


class ShutdownAddWorkOrderSerializer(serializers.Serializer):
    phase = serializers.UUIDField()
    work_order = serializers.UUIDField()
    sequence = serializers.IntegerField()
    depends_on = serializers.ListField(child=serializers.UUIDField(), required=False, default=[])
    notes = serializers.CharField(required=False, allow_blank=True, default='')
