from django.utils import timezone
from rest_framework import serializers

from accounts.serializers import UserListSerializer
from assets.serializers import EquipmentListSerializer

from .models import (
    CauseCode,
    ChecklistResponse,
    ChecklistTemplate,
    FailureCode,
    MaintenancePlan,
    MaintenancePlanEquipment,
    MaintenanceProcedure,
    MaintenanceTrigger,
    PlanProcedure,
    RemedyCode,
    WorkOrder,
    WorkOrderStatusLog,
)


# ---------------------------------------------------------------------------
# Codes
# ---------------------------------------------------------------------------

class FailureCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = FailureCode
        fields = ['id', 'code', 'description', 'category']


class CauseCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = CauseCode
        fields = ['id', 'code', 'description']


class RemedyCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = RemedyCode
        fields = ['id', 'code', 'description']


# ---------------------------------------------------------------------------
# Plans, Triggers, Procedures, Checklists
# ---------------------------------------------------------------------------

class MaintenanceTriggerSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceTrigger
        fields = [
            'id', 'trigger_type', 'interval_days', 'cron_expression',
            'meter_type', 'meter_interval', 'condition_parameter',
            'condition_operator', 'condition_threshold',
            'tolerance_before', 'tolerance_after', 'last_triggered', 'next_due',
        ]


class ChecklistTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistTemplate
        fields = [
            'id', 'procedure', 'order', 'description', 'step_type',
            'min_value', 'max_value', 'unit', 'options',
            'is_required', 'safety_note', 'reference_photo',
            'depends_on', 'can_generate_work_order', 'wo_generation_condition',
            'wo_template_title', 'wo_template_priority', 'wo_template_type',
            'estimated_duration_minutes', 'group_name',
        ]
        read_only_fields = ['id']


class ChecklistTemplateNestedSerializer(serializers.ModelSerializer):
    """Used when creating/updating checklist items inside a procedure payload."""
    id = serializers.UUIDField(required=False)

    class Meta:
        model = ChecklistTemplate
        fields = [
            'id', 'order', 'description', 'step_type',
            'min_value', 'max_value', 'unit', 'options',
            'is_required', 'safety_note',
            'can_generate_work_order', 'wo_generation_condition',
            'wo_template_title', 'wo_template_priority', 'wo_template_type',
            'estimated_duration_minutes', 'group_name',
        ]


class MaintenanceProcedureListSerializer(serializers.ModelSerializer):
    step_count = serializers.IntegerField(source='checklist_items.count', read_only=True)
    used_in_plans_count = serializers.SerializerMethodField()
    used_in_plans_codes = serializers.SerializerMethodField()

    class Meta:
        model = MaintenanceProcedure
        fields = [
            'id', 'name', 'estimated_duration_minutes',
            'required_personnel_count', 'step_count', 'version',
            'used_in_plans_count', 'used_in_plans_codes',
        ]

    def get_used_in_plans_count(self, obj):
        # Phase 2 Bloque 2.A.7 — needed by the AddProcedureToPlanDialog
        # autocomplete sublabel ("Usado en: ..., +N más"). Aditivo
        # respecto al List original (no rompe consumers).
        return obj.plan_procedures.count()

    def get_used_in_plans_codes(self, obj):
        # Top 5 plan codes (alphabetical) for the autocomplete sublabel.
        # The frontend renders the first 3 + "+N más" using
        # ``used_in_plans_count`` to compute the overflow.
        return list(
            obj.plan_procedures
            .select_related('plan')
            .order_by('plan__code')
            .values_list('plan__code', flat=True)[:5]
        )


class MaintenanceProcedureWriteSerializer(serializers.ModelSerializer):
    checklist_items = ChecklistTemplateNestedSerializer(many=True, required=False)

    class Meta:
        model = MaintenanceProcedure
        fields = [
            'id', 'name', 'estimated_duration_minutes',
            'required_specialties', 'required_personnel_count',
            'safety_permits', 'required_ppe', 'required_tools', 'version',
            'checklist_items',
        ]
        read_only_fields = ['id']

    def validate(self, attrs):
        # Phase 2 Bloque 2.A.6.b — el campo ``plan`` ya no se acepta
        # en el body. Se chequea contra ``initial_data`` (en lugar
        # de declararlo como write_only) para no dejar un field
        # fantasma que confunda introspection (drf-spectacular).
        # El frontend ya excluye ``plan`` del payload — el rechazo
        # aquí cubre clientes externos / automation que aún no se
        # hayan migrado.
        initial = getattr(self, 'initial_data', None)
        if isinstance(initial, dict) and 'plan' in initial:
            raise serializers.ValidationError({
                'plan': (
                    'Este campo no se acepta en POST '
                    '/maintenance-procedures/. Para asociar un '
                    'procedure a un plan, hacelo desde la UI del '
                    'plan o vía el endpoint dedicado plan↔procedure '
                    '(próximamente).'
                )
            })
        return super().validate(attrs)

    def create(self, validated_data):
        items_data = validated_data.pop('checklist_items', [])
        specialties = validated_data.pop('required_specialties', [])
        procedure = MaintenanceProcedure.objects.create(**validated_data)
        if specialties:
            procedure.required_specialties.set(specialties)
        for idx, item in enumerate(items_data, start=1):
            item.pop('id', None)
            item.setdefault('order', idx)
            ChecklistTemplate.objects.create(procedure=procedure, **item)
        return procedure

    def update(self, instance, validated_data):
        items_data = validated_data.pop('checklist_items', None)
        specialties = validated_data.pop('required_specialties', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if specialties is not None:
            instance.required_specialties.set(specialties)
        if items_data is not None:
            incoming_ids = {item.get('id') for item in items_data if item.get('id')}
            instance.checklist_items.exclude(id__in=incoming_ids).delete()
            for idx, item in enumerate(items_data, start=1):
                item_id = item.pop('id', None)
                item['order'] = item.get('order') or idx
                if item_id:
                    ChecklistTemplate.objects.filter(id=item_id, procedure=instance).update(**item)
                else:
                    ChecklistTemplate.objects.create(procedure=instance, **item)
        return instance


class MaintenanceProcedureDetailSerializer(serializers.ModelSerializer):
    checklist_items = ChecklistTemplateSerializer(many=True, read_only=True)
    required_specialties = serializers.StringRelatedField(many=True, read_only=True)
    used_in_plans_count = serializers.SerializerMethodField()
    used_in_plans = serializers.SerializerMethodField()

    class Meta:
        model = MaintenanceProcedure
        fields = [
            'id', 'name', 'estimated_duration_minutes',
            'required_specialties', 'required_personnel_count',
            'safety_permits', 'required_ppe', 'required_tools', 'version',
            'checklist_items',
            'used_in_plans_count', 'used_in_plans',
        ]

    def get_used_in_plans_count(self, obj):
        # `plan_procedures` is the related_name on the through model
        # ``PlanProcedure`` (see maintenance/models.py). Returns the
        # number of MaintenancePlan rows that reference this procedure
        # via the M2M introduced in Bloque 2.A.1.
        return obj.plan_procedures.count()

    def get_used_in_plans(self, obj):
        return [
            {
                'id': str(pp.plan.id),
                'name': pp.plan.name,
                'code': pp.plan.code,
                'order': pp.order,
                'frequency_override': pp.frequency_override,
            }
            for pp in obj.plan_procedures
                .select_related('plan').order_by('plan__name')
        ]


class DuplicateProcedureSerializer(serializers.Serializer):
    """Body for ``POST /maintenance-procedures/<id>/duplicate/`` (Bloque 2.A.5).

    The new name is required because the model has no auto-rename rule
    and we want the planner to make the intent explicit (no silent
    "(copia)" suffix). Uniqueness is enforced per-tenant in
    ``validate_name`` because ``MaintenanceProcedure`` does not yet
    declare a ``unique_together`` constraint at the model layer — that
    is a backlog item separate from this block.
    """

    name = serializers.CharField(
        required=True,
        min_length=3,
        max_length=200,
        trim_whitespace=True,
    )

    def validate_name(self, value):
        company_id = self.context.get('company_id')
        if not company_id:
            return value
        if MaintenanceProcedure.objects.filter(
            company_id=company_id, name=value,
        ).exists():
            raise serializers.ValidationError(
                'Ya existe un procedimiento con ese nombre en tu empresa.',
            )
        return value


class AttachProcedureToPlanSerializer(serializers.Serializer):
    """Phase 2 Bloque 2.A.7 — body validator for
    ``POST /maintenance-plans/<id>/procedures/``.

    The view resolves the plan (company-scoped) via ``get_object`` and
    passes ``company_id`` + ``plan`` in the serializer context for
    defense-in-depth checks. The action itself enforces idempotency
    via ``PlanProcedure.objects.get_or_create``.
    """

    procedure_id = serializers.UUIDField(required=True)
    order = serializers.IntegerField(required=False, min_value=1)
    frequency_override = serializers.JSONField(required=False, allow_null=True)

    def validate_procedure_id(self, value):
        company_id = self.context.get('company_id')
        if not company_id:
            return value
        try:
            procedure = MaintenanceProcedure.objects.get(id=value)
        except MaintenanceProcedure.DoesNotExist:
            raise serializers.ValidationError(
                'El procedimiento no existe.',
            )
        if procedure.company_id != company_id:
            raise serializers.ValidationError(
                'El procedimiento pertenece a otra empresa.',
            )
        return value

    def validate_frequency_override(self, value):
        # ``frequency_override`` is JSONField at the model layer; the
        # convention across the repo (seeds, tests, 2.A.1 docs) is the
        # shape ``{"interval_days": <positive int>}``. Soft-validate
        # that shape if provided so the UI form can rely on it; future
        # blocks may extend with cron / meter-based overrides.
        if value is None:
            return None
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                'frequency_override debe ser un objeto JSON.',
            )
        if 'interval_days' in value:
            raw = value['interval_days']
            try:
                days = int(raw)
            except (TypeError, ValueError):
                raise serializers.ValidationError(
                    'frequency_override.interval_days debe ser un entero.',
                )
            if days <= 0:
                raise serializers.ValidationError(
                    'frequency_override.interval_days debe ser positivo.',
                )
            value['interval_days'] = days
        return value


class MaintenancePlanListSerializer(serializers.ModelSerializer):
    equipment_count = serializers.IntegerField(source='plan_equipment.count', read_only=True)

    class Meta:
        model = MaintenancePlan
        fields = [
            'id', 'code', 'name', 'maintenance_type', 'is_active', 'equipment_count',
        ]


class MaintenancePlanDetailSerializer(serializers.ModelSerializer):
    triggers = MaintenanceTriggerSerializer(many=True, read_only=True)
    procedures = MaintenanceProcedureDetailSerializer(many=True, read_only=True)
    procedures_attached = serializers.SerializerMethodField()
    equipment_list = serializers.SerializerMethodField()

    class Meta:
        model = MaintenancePlan
        fields = '__all__'

    def get_equipment_list(self, obj):
        links = MaintenancePlanEquipment.objects.filter(plan=obj).select_related('equipment')
        return [
            {'id': str(link.equipment.id), 'code': link.equipment.code, 'name': link.equipment.name}
            for link in links
        ]

    def get_procedures_attached(self, obj):
        # Phase 2 Bloque 2.A.7 — expose PlanProcedure rows with the
        # through-model fields ``order`` and ``frequency_override``
        # that the legacy ``procedures`` field (plain procedure list)
        # cannot carry. Powers the "Procedimientos asociados" section
        # in MaintenancePlanFormPage. Sorted by ``order`` ascending.
        rows = (
            obj.plan_procedures
            .select_related('procedure')
            .order_by('order', 'created_at')
        )
        return [
            {
                'id': str(pp.id),
                'order': pp.order,
                'frequency_override': pp.frequency_override,
                'procedure': {
                    'id': str(pp.procedure.id),
                    'name': pp.procedure.name,
                    'estimated_duration_minutes': pp.procedure.estimated_duration_minutes,
                    'version': pp.procedure.version,
                },
            }
            for pp in rows
        ]


class MaintenanceTriggerNestedSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(required=False)

    class Meta:
        model = MaintenanceTrigger
        fields = [
            'id', 'trigger_type', 'interval_days', 'cron_expression',
            'meter_type', 'meter_interval',
            'condition_parameter', 'condition_operator', 'condition_threshold',
            'tolerance_before', 'tolerance_after',
        ]

    def validate(self, data):
        ttype = data.get('trigger_type')
        if ttype == MaintenanceTrigger.TriggerType.CALENDAR:
            if not data.get('interval_days') and not data.get('cron_expression'):
                raise serializers.ValidationError(
                    'Calendar triggers require interval_days or cron_expression.',
                )
        elif ttype == MaintenanceTrigger.TriggerType.METER:
            if not data.get('meter_type') or not data.get('meter_interval'):
                raise serializers.ValidationError(
                    'Meter triggers require meter_type and meter_interval.',
                )
        elif ttype == MaintenanceTrigger.TriggerType.CONDITION:
            if not data.get('condition_parameter') or not data.get('condition_operator') or data.get('condition_threshold') is None:
                raise serializers.ValidationError(
                    'Condition triggers require parameter, operator and threshold.',
                )
        return data


class MaintenancePlanWriteSerializer(serializers.ModelSerializer):
    triggers = MaintenanceTriggerNestedSerializer(many=True, required=False)

    class Meta:
        model = MaintenancePlan
        fields = [
            'id', 'code', 'name', 'description', 'maintenance_type',
            'is_active', 'equipment', 'triggers',
        ]
        read_only_fields = ['id']

    def build_relational_field(self, field_name, relation_info):
        field_class, field_kwargs = super().build_relational_field(field_name, relation_info)
        if field_name == 'equipment':
            field_kwargs['required'] = False
        return field_class, field_kwargs

    equipment = serializers.PrimaryKeyRelatedField(
        many=True, required=False, write_only=True,
        queryset=MaintenancePlan.objects.none(),  # replaced in __init__
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from assets.models import Equipment
        self.fields['equipment'].child_relation.queryset = Equipment.objects.all()

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_code(self, code):
        # Unique-per-tenant: scope vía company_id del usuario.
        company_id = self._company_id()
        qs = MaintenancePlan.objects.filter(code=code)
        if company_id:
            qs = qs.filter(company_id=company_id)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Ya existe un plan con este código en tu empresa.')
        return code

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

    def create(self, validated_data):
        request = self.context['request']
        triggers_data = validated_data.pop('triggers', [])
        equipment_list = validated_data.pop('equipment', [])
        validated_data['company'] = request.user.company
        validated_data['created_by'] = request.user
        plan = MaintenancePlan.objects.create(**validated_data)
        for trig in triggers_data:
            trig.pop('id', None)
            MaintenanceTrigger.objects.create(plan=plan, **trig)
        for eq in equipment_list:
            MaintenancePlanEquipment.objects.create(plan=plan, equipment=eq)
        return plan

    def update(self, instance, validated_data):
        triggers_data = validated_data.pop('triggers', None)
        equipment_list = validated_data.pop('equipment', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if triggers_data is not None:
            incoming_ids = {t.get('id') for t in triggers_data if t.get('id')}
            instance.triggers.exclude(id__in=incoming_ids).delete()
            for trig in triggers_data:
                trig_id = trig.pop('id', None)
                if trig_id:
                    MaintenanceTrigger.objects.filter(id=trig_id, plan=instance).update(**trig)
                else:
                    MaintenanceTrigger.objects.create(plan=instance, **trig)

        if equipment_list is not None:
            MaintenancePlanEquipment.objects.filter(plan=instance).delete()
            for eq in equipment_list:
                MaintenancePlanEquipment.objects.create(plan=instance, equipment=eq)
        return instance


# ---------------------------------------------------------------------------
# Work Orders
# ---------------------------------------------------------------------------

class WorkOrderStatusLogSerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source='changed_by.get_full_name', read_only=True, default=None)
    wo_number = serializers.CharField(source='work_order.number', read_only=True)
    equipment_code = serializers.CharField(source='work_order.equipment.code', read_only=True, default=None)

    class Meta:
        model = WorkOrderStatusLog
        fields = [
            'id', 'work_order', 'wo_number', 'equipment_code',
            'from_status', 'to_status', 'changed_by', 'changed_by_name', 'changed_at', 'reason',
        ]


class ChecklistResponseSerializer(serializers.ModelSerializer):
    template = ChecklistTemplateSerializer(read_only=True)
    completed_by_name = serializers.CharField(source='completed_by.get_full_name', read_only=True, default=None)
    generated_wo_number = serializers.CharField(source='generated_work_order.number', read_only=True, default=None)
    work_order = serializers.UUIDField(source='work_order_id', read_only=True)
    wo_number = serializers.CharField(source='work_order.number', read_only=True)
    equipment_id = serializers.UUIDField(source='work_order.equipment_id', read_only=True)
    equipment_code = serializers.CharField(source='work_order.equipment.code', read_only=True, default=None)
    equipment_name = serializers.CharField(source='work_order.equipment.name', read_only=True, default=None)

    class Meta:
        model = ChecklistResponse
        fields = [
            'id', 'work_order', 'wo_number', 'equipment_id', 'equipment_code', 'equipment_name',
            'template', 'value_check', 'value_numeric', 'value_text',
            'value_photo', 'is_within_spec', 'completed_by', 'completed_by_name',
            'completed_at', 'notes', 'synced',
            'generated_work_order', 'generated_wo_number', 'started_at', 'duration_minutes',
        ]


class ChecklistResponseWriteSerializer(serializers.ModelSerializer):
    template_id = serializers.UUIDField()

    class Meta:
        model = ChecklistResponse
        fields = [
            'template_id', 'value_check', 'value_numeric', 'value_text',
            'value_photo', 'notes', 'started_at', 'duration_minutes',
        ]

    def validate(self, data):
        work_order = self.context.get('work_order')
        request = self.context.get('request')

        try:
            template = ChecklistTemplate.objects.select_related('procedure').get(
                id=data['template_id'],
            )
        except ChecklistTemplate.DoesNotExist:
            raise serializers.ValidationError({'template_id': 'Checklist template not found.'})

        if request and request.user.company_id != template.procedure.company_id:
            raise serializers.ValidationError({'template_id': 'Checklist template not found in your company.'})

        if work_order is not None:
            if work_order.company_id != template.procedure.company_id:
                raise serializers.ValidationError({'template_id': 'Checklist template does not belong to this work order company.'})
            if work_order.procedure_id:
                from .services import get_snapshot_payload
                payload = get_snapshot_payload(work_order)
                if payload is not None:
                    snapshot_step_ids = {s['id'] for s in payload.get('steps', [])}
                    if str(template.id) not in snapshot_step_ids:
                        raise serializers.ValidationError({'template_id': 'Checklist template does not belong to this work order.'})
                elif template.procedure_id != work_order.procedure_id:
                    raise serializers.ValidationError({'template_id': 'Checklist template does not belong to this work order.'})

        # Validate measurement ranges
        if template.step_type in ('MEASUREMENT', 'TORQUE') and data.get('value_numeric') is not None:
            val = data['value_numeric']
            if template.min_value is not None and val < template.min_value:
                data['is_within_spec'] = False
            elif template.max_value is not None and val > template.max_value:
                data['is_within_spec'] = False
            else:
                data['is_within_spec'] = True

        data['_template'] = template
        return data


class WorkOrderListSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True)
    assigned_to_name = serializers.CharField(source='assigned_to.get_full_name', read_only=True, default=None)
    division_name = serializers.CharField(source='division.name', read_only=True)
    window_status = serializers.SerializerMethodField()

    class Meta:
        model = WorkOrder
        fields = [
            'id', 'number', 'title', 'status', 'priority', 'maintenance_type',
            'equipment', 'equipment_code', 'equipment_name',
            'assigned_to', 'assigned_to_name', 'division_name',
            'window_start', 'window_ideal', 'window_end',
            'window_status', 'created_at', 'requires_oem',
        ]

    def get_window_status(self, obj):
        now = timezone.now()
        if obj.status in ('COMPLETED', 'VERIFIED', 'CLOSED', 'CANCELLED'):
            return 'DONE'
        if now > obj.window_end:
            return 'OVERDUE'
        if now > obj.window_ideal:
            return 'AMBER'
        if now >= obj.window_start:
            return 'GREEN'
        return 'FUTURE'


class WorkOrderDetailSerializer(serializers.ModelSerializer):
    equipment_detail = EquipmentListSerializer(source='equipment', read_only=True)
    assigned_to_detail = UserListSerializer(source='assigned_to', read_only=True)
    assigned_crew_detail = UserListSerializer(source='assigned_crew', many=True, read_only=True)
    procedure_snapshot_detail = serializers.SerializerMethodField()
    checklist_responses = ChecklistResponseSerializer(many=True, read_only=True)
    status_logs = WorkOrderStatusLogSerializer(many=True, read_only=True)
    failure_code_detail = FailureCodeSerializer(source='failure_code', read_only=True)
    cause_code_detail = CauseCodeSerializer(source='cause_code', read_only=True)
    remedy_code_detail = RemedyCodeSerializer(source='remedy_code', read_only=True)
    requested_by_name = serializers.CharField(source='requested_by.get_full_name', read_only=True, default=None)
    closed_by_name = serializers.CharField(source='closed_by.get_full_name', read_only=True, default=None)
    external_provider_detail = serializers.SerializerMethodField()
    window_status = serializers.SerializerMethodField()
    checklist_progress = serializers.SerializerMethodField()

    class Meta:
        model = WorkOrder
        fields = '__all__'

    def get_external_provider_detail(self, obj):
        if not obj.external_provider:
            return None
        p = obj.external_provider
        return {'id': str(p.id), 'name': p.name, 'specialty': p.specialty, 'contact_name': p.contact_name, 'contact_phone': p.contact_phone}

    def get_window_status(self, obj):
        now = timezone.now()
        if obj.status in ('COMPLETED', 'VERIFIED', 'CLOSED', 'CANCELLED'):
            return 'DONE'
        if now > obj.window_end:
            return 'OVERDUE'
        if now > obj.window_ideal:
            return 'AMBER'
        if now >= obj.window_start:
            return 'GREEN'
        return 'FUTURE'

    def get_procedure_snapshot_detail(self, obj):
        from .services import get_snapshot_payload
        return get_snapshot_payload(obj)

    def get_checklist_progress(self, obj):
        if not obj.procedure_id:
            return None
        from .services import get_snapshot_payload
        payload = get_snapshot_payload(obj)
        if payload is not None:
            steps = payload.get('steps', [])
            total = len(steps)
            required = sum(1 for s in steps if s.get('is_required'))
        else:
            if not obj.procedure:
                return None
            total = obj.procedure.checklist_items.count()
            required = obj.procedure.checklist_items.filter(is_required=True).count()
        completed = obj.checklist_responses.count()
        required_done = obj.checklist_responses.filter(template__is_required=True).count()
        return {
            'total': total,
            'completed': completed,
            'required': required,
            'required_completed': required_done,
            'is_complete': required_done >= required,
        }


class WorkOrderCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkOrder
        fields = [
            'id', 'number', 'status',
            'equipment', 'component', 'plan', 'procedure',
            'maintenance_type', 'priority',
            'title', 'description', 'window_start', 'window_ideal', 'window_end',
            'estimated_hours', 'assigned_to', 'assigned_crew',
        ]
        read_only_fields = ['id', 'number', 'status']

    def build_relational_field(self, field_name, relation_info):
        field_class, field_kwargs = super().build_relational_field(field_name, relation_info)
        if field_name == 'assigned_crew':
            field_kwargs['required'] = False
        return field_class, field_kwargs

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

    def validate_plan(self, plan):
        if plan is None:
            return plan
        company_id = self._company_id()
        if company_id and plan.company_id != company_id:
            raise serializers.ValidationError('El plan no pertenece a tu empresa.')
        return plan

    def validate_procedure(self, procedure):
        if procedure is None:
            return procedure
        company_id = self._company_id()
        if company_id and procedure.company_id != company_id:
            raise serializers.ValidationError('El procedimiento no pertenece a tu empresa.')
        return procedure

    def validate_assigned_to(self, user):
        if user is None:
            return user
        company_id = self._company_id()
        if company_id and user.company_id != company_id:
            raise serializers.ValidationError('El usuario asignado no pertenece a tu empresa.')
        if user.role not in ('TECHNICIAN', 'SUPERVISOR'):
            raise serializers.ValidationError(
                'Solo técnicos o supervisores pueden ser asignados a una OT.',
            )
        return user

    def validate_assigned_crew(self, crew):
        if not crew:
            return crew
        company_id = self._company_id()
        for member in crew:
            if company_id and member.company_id != company_id:
                raise serializers.ValidationError(
                    f'El miembro {member.username} no pertenece a tu empresa.',
                )
        return crew

    def validate(self, data):
        if data['window_start'] > data['window_ideal']:
            raise serializers.ValidationError({
                'window_ideal': 'La fecha ideal debe ser mayor o igual al inicio de ventana.'
            })
        if data['window_ideal'] > data['window_end']:
            raise serializers.ValidationError({
                'window_end': 'El fin de ventana debe ser mayor o igual a la fecha ideal.'
            })
        # New WOs cannot start in the past. Existing WOs can still be moved
        # to past dates via WorkOrderUpdateSerializer / schedule_work_order
        # (a corrective WO opened yesterday but not done yet must remain
        # reassignable). Only the create flow enforces this rule.
        from django.utils import timezone
        local_start_date = timezone.localtime(data['window_start']).date()
        if local_start_date < timezone.localdate():
            raise serializers.ValidationError({
                'window_start': 'No se pueden crear OTs con fecha de inicio en el pasado.',
            })

        # Defense-in-depth: SUPERVISOR can only create WOs whose equipment,
        # assignee, and crew belong to a division they're authorized to operate
        # in (primary + active additional memberships). PLANNER+ can cross.
        request = self.context.get('request')
        actor = request.user if request else None
        if actor and getattr(actor, 'role', None) == 'SUPERVISOR':
            authorized = actor.authorized_division_ids
            if not authorized:
                raise serializers.ValidationError(
                    'Tu usuario supervisor no tiene división asignada — pide a un PLANNER que cree la OT.',
                )
            equipment = data.get('equipment')
            if equipment and equipment.area.division_id not in authorized:
                raise serializers.ValidationError({
                    'equipment': 'No puedes crear OTs sobre equipos de una división donde no operas. Pide a un PLANNER.',
                })
            assignee = data.get('assigned_to')
            if assignee and assignee.division_id not in authorized:
                raise serializers.ValidationError({
                    'assigned_to': 'No puedes asignar OTs a usuarios de una división donde no operas. Pide a un PLANNER.',
                })
            for member in (data.get('assigned_crew') or []):
                if member.division_id not in authorized:
                    raise serializers.ValidationError({
                        'assigned_crew': (
                            f'El miembro {member.username} pertenece a una división donde no operas. '
                            f'Pide a un PLANNER que arme la cuadrilla.'
                        ),
                    })
        return data

    def create(self, validated_data):
        from .services import generate_work_order_number

        user = self.context['request'].user
        equipment = validated_data['equipment']
        crew = validated_data.pop('assigned_crew', [])

        validated_data['number'] = generate_work_order_number()
        validated_data['company'] = user.company
        validated_data['division'] = equipment.area.division
        validated_data['requested_by'] = user
        # If an assignee is provided, start in PLANNED; otherwise REQUESTED
        if validated_data.get('assigned_to'):
            validated_data['status'] = WorkOrder.Status.PLANNED
        else:
            validated_data['status'] = WorkOrder.Status.REQUESTED

        work_order = super().create(validated_data)
        if crew:
            work_order.assigned_crew.set(crew)
        return work_order


class WorkOrderUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkOrder
        fields = [
            'priority', 'title', 'description', 'estimated_hours', 'notes',
            'failure_code', 'cause_code', 'remedy_code',
            'actual_hours', 'downtime_hours',
            'external_provider', 'requires_oem', 'external_reference',
            # Planning-stage editable fields (only before IN_PROGRESS)
            'plan', 'procedure', 'component', 'maintenance_type',
            'window_start', 'window_ideal', 'window_end',
            'assigned_to',
        ]

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_failure_code(self, value):
        if value is None:
            return value
        company_id = self._company_id()
        if company_id and value.company_id != company_id:
            raise serializers.ValidationError('El código de falla no pertenece a tu empresa.')
        return value

    def validate_cause_code(self, value):
        if value is None:
            return value
        company_id = self._company_id()
        if company_id and value.company_id != company_id:
            raise serializers.ValidationError('El código de causa no pertenece a tu empresa.')
        return value

    def validate_remedy_code(self, value):
        if value is None:
            return value
        company_id = self._company_id()
        if company_id and value.company_id != company_id:
            raise serializers.ValidationError('El código de remedio no pertenece a tu empresa.')
        return value

    def validate(self, data):
        instance = self.instance
        if instance and instance.status in (
            WorkOrder.Status.IN_PROGRESS,
            WorkOrder.Status.COMPLETED,
            WorkOrder.Status.VERIFIED,
            WorkOrder.Status.CLOSED,
        ):
            planning_fields = {
                'window_start', 'window_ideal', 'window_end',
                'plan', 'procedure', 'maintenance_type', 'assigned_to',
            }
            if planning_fields.intersection(data.keys()):
                raise serializers.ValidationError(
                    'No se pueden editar campos de planificación una vez iniciada la OT.',
                )
        # Window ordering check (only if all three present)
        if all(k in data for k in ('window_start', 'window_ideal', 'window_end')):
            if data['window_start'] > data['window_ideal']:
                raise serializers.ValidationError({
                    'window_ideal': 'La fecha ideal debe ser mayor o igual al inicio de ventana.'
                })
            if data['window_ideal'] > data['window_end']:
                raise serializers.ValidationError({
                    'window_end': 'El fin de ventana debe ser mayor o igual a la fecha ideal.'
                })

        # Defense-in-depth: a SUPERVISOR cannot edit a WO outside the divisions
        # they're authorized in, nor reassign it to someone outside that scope.
        request = self.context.get('request')
        actor = request.user if request else None
        if actor and getattr(actor, 'role', None) == 'SUPERVISOR':
            authorized = actor.authorized_division_ids
            if (
                instance and instance.division_id
                and authorized and instance.division_id not in authorized
            ):
                raise serializers.ValidationError(
                    'No puedes editar OTs de una división donde no operas. Pide a un PLANNER.',
                )
            new_assignee = data.get('assigned_to')
            if new_assignee and authorized and new_assignee.division_id not in authorized:
                raise serializers.ValidationError({
                    'assigned_to': 'No puedes asignar OTs a usuarios de una división donde no operas. Pide a un PLANNER.',
                })
        return data


class WorkOrderAssignSerializer(serializers.Serializer):
    assigned_to = serializers.UUIDField()
    crew = serializers.ListField(child=serializers.UUIDField(), required=False, default=[])

    def validate_assigned_to(self, value):
        from accounts.models import User

        request = self.context.get('request')
        work_order = self.context.get('work_order')
        try:
            user = User.objects.get(id=value)
        except User.DoesNotExist:
            raise serializers.ValidationError('User not found.')
        if user.role not in ('TECHNICIAN', 'SUPERVISOR'):
            raise serializers.ValidationError('Only technicians or supervisors can be assigned.')
        if request and user.company_id != request.user.company_id:
            raise serializers.ValidationError('Assigned user must belong to the same company.')
        if work_order and user.company_id != work_order.company_id:
            raise serializers.ValidationError('Assigned user must belong to the work order company.')
        return value

    def validate_crew(self, value):
        from accounts.models import User

        request = self.context.get('request')
        if not value:
            return value
        valid_count = User.objects.filter(id__in=value, company=request.user.company_id).count() if request else len(value)
        if valid_count != len(value):
            raise serializers.ValidationError('All crew members must belong to the same company.')
        return value

    def validate(self, data):
        # Defense-in-depth: SUPERVISOR can only assign WOs whose work order +
        # assignee + crew belong to a division they're authorized to operate
        # in (primary + active additional memberships).
        from accounts.models import User

        request = self.context.get('request')
        work_order = self.context.get('work_order')
        actor = request.user if request else None
        if actor and getattr(actor, 'role', None) == 'SUPERVISOR':
            authorized = actor.authorized_division_ids
            if (
                work_order and work_order.division_id
                and authorized and work_order.division_id not in authorized
            ):
                raise serializers.ValidationError(
                    'No puedes asignar OTs de una división donde no operas. Pide a un PLANNER.',
                )
            assignee_id = data.get('assigned_to')
            if assignee_id and authorized:
                assignee = User.objects.filter(id=assignee_id).first()
                if assignee and assignee.division_id not in authorized:
                    raise serializers.ValidationError({
                        'assigned_to': 'No puedes asignar OTs a usuarios de una división donde no operas. Pide a un PLANNER.',
                    })
            crew_ids = data.get('crew') or []
            if crew_ids and authorized:
                wrong_div = User.objects.filter(
                    id__in=crew_ids,
                ).exclude(division_id__in=authorized).values_list('username', flat=True)
                wrong_div = list(wrong_div)
                if wrong_div:
                    raise serializers.ValidationError({
                        'crew': (
                            f'Los miembros {", ".join(wrong_div)} son de divisiones donde no operas. '
                            f'Pide a un PLANNER.'
                        ),
                    })
        return data


class WorkOrderRescheduleSerializer(serializers.Serializer):
    window_start = serializers.DateTimeField()
    window_ideal = serializers.DateTimeField()
    window_end = serializers.DateTimeField()
    reason = serializers.CharField()

    def validate(self, data):
        if data['window_start'] > data['window_ideal']:
            raise serializers.ValidationError({
                'window_ideal': 'Ideal date must be after or equal to window start.'
            })
        if data['window_ideal'] > data['window_end']:
            raise serializers.ValidationError({
                'window_end': 'Window end must be after or equal to ideal date.'
            })
        return data


class WorkOrderPauseSerializer(serializers.Serializer):
    reason = serializers.CharField()


class RegenerateSnapshotSerializer(serializers.Serializer):
    """Body for `POST /work-orders/<id>/regenerate-snapshot/` (Bloque 2.A.4).

    The motivation is mandatory because regenerating discards the snapshot
    a planner emitted the OT against — auditors need to know what changed
    and why. min_length=10 stops trivial reasons like "x" or "ok" from
    bypassing the audit intent.
    """

    reason = serializers.CharField(
        required=True,
        min_length=10,
        max_length=500,
        trim_whitespace=True,
    )


class WorkOrderCompleteSerializer(serializers.Serializer):
    """Payload for `POST /work-orders/<id>/complete/`.

    Corrective WOs require `failure_code` (checked in the viewset action, not
    here, because the check depends on the target work order's maintenance_type).
    Cross-company FKs are rejected here.
    """

    failure_code = serializers.PrimaryKeyRelatedField(
        queryset=FailureCode.objects.all(), required=False, allow_null=True,
    )
    cause_code = serializers.PrimaryKeyRelatedField(
        queryset=CauseCode.objects.all(), required=False, allow_null=True,
    )
    remedy_code = serializers.PrimaryKeyRelatedField(
        queryset=RemedyCode.objects.all(), required=False, allow_null=True,
    )

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_failure_code(self, value):
        if value is None:
            return value
        company_id = self._company_id()
        if company_id and value.company_id != company_id:
            raise serializers.ValidationError('El código de falla no pertenece a tu empresa.')
        return value

    def validate_cause_code(self, value):
        if value is None:
            return value
        company_id = self._company_id()
        if company_id and value.company_id != company_id:
            raise serializers.ValidationError('El código de causa no pertenece a tu empresa.')
        return value

    def validate_remedy_code(self, value):
        if value is None:
            return value
        company_id = self._company_id()
        if company_id and value.company_id != company_id:
            raise serializers.ValidationError('El código de remedio no pertenece a tu empresa.')
        return value
