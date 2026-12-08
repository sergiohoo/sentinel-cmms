from rest_framework import serializers

from .models import SparePart, SparePartUsage, StockLevel, StockMovement, Warehouse


class WarehouseSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)

    class Meta:
        model = Warehouse
        fields = ['id', 'code', 'name', 'division', 'division_name', 'location_description']
        read_only_fields = ['id']

    def validate_division(self, division):
        request = self.context.get('request')
        if request and getattr(request.user, 'company_id', None):
            if division.company_id != request.user.company_id:
                raise serializers.ValidationError('La división no pertenece a tu empresa.')
        return division


class StockLevelSerializer(serializers.ModelSerializer):
    warehouse_name = serializers.CharField(source='warehouse.name', read_only=True)
    spare_part_sku = serializers.CharField(source='spare_part.sku', read_only=True)
    spare_part_name = serializers.CharField(source='spare_part.name', read_only=True)
    quantity_available = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    is_below_min = serializers.BooleanField(read_only=True)
    is_below_reorder = serializers.BooleanField(read_only=True)

    class Meta:
        model = StockLevel
        fields = [
            'id', 'spare_part', 'spare_part_sku', 'spare_part_name',
            'warehouse', 'warehouse_name', 'quantity_on_hand',
            'quantity_reserved', 'quantity_available', 'min_stock', 'max_stock',
            'reorder_point', 'bin_location', 'is_below_min', 'is_below_reorder',
        ]
        read_only_fields = ['id', 'quantity_on_hand', 'quantity_reserved']

    def _merged(self, data, field, default=None):
        if field in data:
            return data[field]
        if self.instance is not None:
            return getattr(self.instance, field, default)
        return default

    def validate(self, data):
        request = self.context.get('request')
        if request:
            spare_part = data.get('spare_part') or (self.instance and self.instance.spare_part)
            warehouse = data.get('warehouse') or (self.instance and self.instance.warehouse)
            company_id = request.user.company_id
            if spare_part and spare_part.company_id != company_id:
                raise serializers.ValidationError({'spare_part': 'No pertenece a tu empresa.'})
            if warehouse and warehouse.division.company_id != company_id:
                raise serializers.ValidationError({'warehouse': 'No pertenece a tu empresa.'})

        min_stock = self._merged(data, 'min_stock', 0)
        max_stock = self._merged(data, 'max_stock', 0)
        reorder_point = self._merged(data, 'reorder_point', 0)
        if min_stock is not None and reorder_point is not None and min_stock > reorder_point:
            raise serializers.ValidationError({
                'reorder_point': 'El punto de reorden no puede ser menor que el stock mínimo.',
            })
        if reorder_point is not None and max_stock is not None and reorder_point > max_stock:
            raise serializers.ValidationError({
                'reorder_point': 'El punto de reorden no puede exceder el stock máximo.',
            })
        return data


class SparePartListSerializer(serializers.ModelSerializer):
    class Meta:
        model = SparePart
        fields = [
            'id', 'sku', 'external_id', 'sku_erp', 'part_number', 'name', 'category',
            'unit_of_measure', 'criticality', 'unit_cost', 'photo',
        ]


class SparePartWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = SparePart
        fields = [
            'id', 'sku', 'external_id', 'sku_erp', 'part_number', 'name',
            'description', 'category', 'unit_of_measure', 'criticality',
            'compatible_equipment', 'unit_cost', 'lead_time_days', 'photo',
        ]
        read_only_fields = ['id']

    def _company_id(self):
        request = self.context.get('request')
        return getattr(request.user, 'company_id', None) if request else None

    def validate_sku(self, sku):
        company_id = self._company_id()
        qs = SparePart.objects.filter(sku=sku)
        if company_id:
            qs = qs.filter(company_id=company_id)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Ya existe un repuesto con este SKU en la empresa.')
        return sku

    def validate_compatible_equipment(self, equipment_list):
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
        validated_data['company'] = request.user.company
        compatible = validated_data.pop('compatible_equipment', [])
        spare_part = SparePart.objects.create(**validated_data)
        if compatible:
            spare_part.compatible_equipment.set(compatible)
        return spare_part


class SparePartDetailSerializer(serializers.ModelSerializer):
    stock_levels = StockLevelSerializer(many=True, read_only=True)
    compatible_equipment_list = serializers.SerializerMethodField()

    class Meta:
        model = SparePart
        fields = '__all__'

    def get_compatible_equipment_list(self, obj):
        return [
            {'id': str(eq.id), 'code': eq.code, 'name': eq.name}
            for eq in obj.compatible_equipment.all()
        ]


class StockMovementSerializer(serializers.ModelSerializer):
    spare_part_name = serializers.CharField(source='spare_part.name', read_only=True)
    spare_part_sku = serializers.CharField(source='spare_part.sku', read_only=True)
    warehouse_name = serializers.CharField(source='warehouse.name', read_only=True)
    performed_by_name = serializers.CharField(source='performed_by.get_full_name', read_only=True, default=None)
    work_order_number = serializers.CharField(source='work_order.number', read_only=True, default=None)

    class Meta:
        model = StockMovement
        fields = [
            'id', 'spare_part', 'spare_part_name', 'spare_part_sku',
            'warehouse', 'warehouse_name', 'movement_type', 'quantity',
            'work_order', 'work_order_number', 'reference',
            'performed_by', 'performed_by_name', 'performed_at', 'notes',
        ]


class StockMovementWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockMovement
        fields = [
            'id', 'spare_part', 'warehouse', 'movement_type', 'quantity',
            'work_order', 'reference', 'notes', 'performed_at',
        ]
        read_only_fields = ['id', 'performed_at']

    def validate_quantity(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError('La cantidad debe ser mayor a 0.')
        return value

    def validate(self, data):
        request = self.context['request']
        company_id = request.user.company_id
        if data['spare_part'].company_id != company_id:
            raise serializers.ValidationError({'spare_part': 'El repuesto no pertenece a tu empresa.'})
        if data['warehouse'].division.company_id != company_id:
            raise serializers.ValidationError({'warehouse': 'La bodega no pertenece a tu empresa.'})
        work_order = data.get('work_order')
        if work_order and work_order.company_id != company_id:
            raise serializers.ValidationError({'work_order': 'La OT no pertenece a tu empresa.'})

        # Outgoing movements: verify there is enough stock
        movement_type = data['movement_type']
        if movement_type in (
            StockMovement.MovementType.OUT_WORK_ORDER,
            StockMovement.MovementType.OUT_ADJUSTMENT,
            StockMovement.MovementType.TRANSFER,
        ):
            stock = StockLevel.objects.filter(
                spare_part=data['spare_part'],
                warehouse=data['warehouse'],
            ).first()
            on_hand = stock.quantity_on_hand if stock else 0
            if data['quantity'] > on_hand:
                raise serializers.ValidationError({
                    'quantity': f'Stock insuficiente: disponible {on_hand}, solicitado {data["quantity"]}.',
                })
        return data

    def create(self, validated_data):
        validated_data['performed_by'] = self.context['request'].user
        movement = super().create(validated_data)

        # Apply sign to stock level based on movement type
        delta = movement.quantity
        if movement.movement_type in (
            StockMovement.MovementType.OUT_WORK_ORDER,
            StockMovement.MovementType.OUT_ADJUSTMENT,
            StockMovement.MovementType.TRANSFER,
        ):
            delta = -delta

        stock, _ = StockLevel.objects.get_or_create(
            spare_part=movement.spare_part,
            warehouse=movement.warehouse,
            defaults={'min_stock': 0, 'max_stock': 0, 'reorder_point': 0},
        )
        stock.quantity_on_hand = (stock.quantity_on_hand or 0) + delta
        stock.save(update_fields=['quantity_on_hand'])
        return movement


class SparePartUsageSerializer(serializers.ModelSerializer):
    spare_part_name = serializers.CharField(source='spare_part.name', read_only=True)
    spare_part_sku = serializers.CharField(source='spare_part.sku', read_only=True)

    class Meta:
        model = SparePartUsage
        fields = [
            'id', 'work_order', 'spare_part', 'spare_part_name',
            'spare_part_sku', 'quantity_used', 'unit_cost_at_usage', 'notes',
        ]


class StockAlertSerializer(serializers.Serializer):
    spare_part_id = serializers.UUIDField(source='spare_part.id')
    spare_part_sku = serializers.CharField(source='spare_part.sku')
    spare_part_name = serializers.CharField(source='spare_part.name')
    spare_part_criticality = serializers.CharField(source='spare_part.criticality')
    warehouse_name = serializers.CharField(source='warehouse.name')
    quantity_on_hand = serializers.DecimalField(max_digits=12, decimal_places=2)
    min_stock = serializers.DecimalField(max_digits=12, decimal_places=2)
    reorder_point = serializers.DecimalField(max_digits=12, decimal_places=2)
