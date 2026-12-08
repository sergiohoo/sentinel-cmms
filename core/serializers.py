from rest_framework import serializers

from .models import Alert, Area, Company, Division


class CompanyListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ['id', 'code', 'name', 'industry']


class CompanyDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = '__all__'


class DivisionListSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source='company.name', read_only=True)

    class Meta:
        model = Division
        fields = ['id', 'code', 'name', 'company', 'company_name', 'is_active']


class DivisionDetailSerializer(serializers.ModelSerializer):
    company = CompanyListSerializer(read_only=True)
    area_count = serializers.IntegerField(source='areas.count', read_only=True)

    class Meta:
        model = Division
        fields = '__all__'


class AreaListSerializer(serializers.ModelSerializer):
    division_name = serializers.CharField(source='division.name', read_only=True)

    class Meta:
        model = Area
        fields = ['id', 'code', 'name', 'division', 'division_name']


class AreaDetailSerializer(serializers.ModelSerializer):
    division = DivisionListSerializer(read_only=True)

    class Meta:
        model = Area
        fields = '__all__'


class AreaWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Area
        fields = ['division', 'name', 'code', 'description', 'map_svg', 'map_origin_x', 'map_origin_y']


class AlertSerializer(serializers.ModelSerializer):
    equipment_code = serializers.CharField(source='equipment.code', read_only=True, default=None)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True, default=None)

    class Meta:
        model = Alert
        fields = [
            'id', 'category', 'severity', 'title', 'message',
            'source_type', 'source_id', 'equipment', 'equipment_code', 'equipment_name',
            'is_read', 'is_resolved', 'created_at',
        ]
