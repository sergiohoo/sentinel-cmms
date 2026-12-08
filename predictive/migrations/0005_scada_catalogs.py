"""Stage F — SCADA catalogs (Part 1: schema additions).

Adds three new models — UnitOfMeasure (global), ScadaSourceSystem and
ScadaTag (per-tenant) — plus nullable FKs on ScadaAlarmConfig pointing at
the new catalogs. The follow-up data migration (0006) backfills those FKs
from the legacy `unit` and `source_system` CharFields; 0007 then drops
those CharFields and promotes `scada_tag` to NOT NULL at the serializer
level (DB stays nullable historically because PROTECT on delete covers
the integrity invariant).
"""
import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0005_scada_ingestion'),
        ('assets', '0003_equipmentdocument_is_active'),
        ('predictive', '0004_scada_ingestion'),
    ]

    operations = [
        migrations.CreateModel(
            name='UnitOfMeasure',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('code', models.CharField(max_length=30, unique=True)),
                ('symbol', models.CharField(max_length=30)),
                ('name', models.CharField(max_length=100)),
                ('category', models.CharField(max_length=20, choices=[
                    ('TEMPERATURE', 'Temperature'),
                    ('PRESSURE', 'Pressure'),
                    ('VIBRATION', 'Vibration'),
                    ('FLOW', 'Flow'),
                    ('LEVEL', 'Level'),
                    ('CURRENT', 'Electric current'),
                    ('VOLTAGE', 'Voltage'),
                    ('POWER', 'Power'),
                    ('ROTATIONAL_SPEED', 'Rotational speed'),
                    ('LENGTH', 'Length'),
                    ('MASS', 'Mass'),
                    ('TIME', 'Time'),
                    ('FREQUENCY', 'Frequency'),
                    ('ENERGY', 'Energy'),
                    ('DENSITY', 'Density'),
                    ('VISCOSITY', 'Viscosity'),
                    ('CONCENTRATION', 'Concentration'),
                    ('ANGLE', 'Angle'),
                    ('PERCENTAGE', 'Percentage'),
                    ('DIMENSIONLESS', 'Dimensionless'),
                    ('OTHER', 'Other'),
                ])),
                ('description', models.TextField(blank=True, default='')),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'db_table': 'predictive_unit_of_measure',
                'ordering': ['category', 'code'],
            },
        ),
        migrations.CreateModel(
            name='ScadaSourceSystem',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('code', models.CharField(max_length=30)),
                ('name', models.CharField(max_length=120)),
                ('vendor', models.CharField(blank=True, default='', max_length=100)),
                ('protocol', models.CharField(
                    choices=[
                        ('OPC_UA', 'OPC-UA'),
                        ('OPC_DA', 'OPC-DA (legacy)'),
                        ('MODBUS_TCP', 'Modbus TCP'),
                        ('MODBUS_RTU', 'Modbus RTU'),
                        ('ETHERNET_IP', 'Ethernet/IP'),
                        ('PROFINET', 'Profinet'),
                        ('REST', 'REST / HTTP'),
                        ('MQTT', 'MQTT'),
                        ('OSI_PI', 'OSIsoft PI'),
                        ('OTHER', 'Other'),
                    ],
                    default='OTHER', max_length=20,
                )),
                ('host', models.CharField(blank=True, default='', max_length=200)),
                ('input_port', models.IntegerField(blank=True, null=True)),
                ('output_port', models.IntegerField(blank=True, null=True)),
                ('description', models.TextField(blank=True, default='')),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('company', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='scada_source_systems', to='core.company',
                )),
            ],
            options={
                'db_table': 'predictive_scada_source_system',
                'ordering': ['code'],
                'unique_together': {('company', 'code')},
            },
        ),
        migrations.CreateModel(
            name='ScadaTag',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('tag_name', models.CharField(db_index=True, max_length=100)),
                ('description', models.CharField(blank=True, default='', max_length=200)),
                ('measurement_type', models.CharField(
                    choices=[
                        ('TEMPERATURE', 'Temperature'),
                        ('PRESSURE', 'Pressure'),
                        ('VIBRATION', 'Vibration'),
                        ('FLOW', 'Flow'),
                        ('LEVEL', 'Level'),
                        ('CURRENT', 'Current'),
                        ('VOLTAGE', 'Voltage'),
                        ('POWER', 'Power'),
                        ('SPEED', 'Speed'),
                        ('POSITION', 'Position'),
                        ('STATUS', 'Status'),
                        ('OTHER', 'Other'),
                    ],
                    default='OTHER', max_length=20,
                )),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('company', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='scada_tags', to='core.company',
                )),
                ('equipment', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='scada_tags', to='assets.equipment',
                )),
                ('source_system', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='tags', to='predictive.scadasourcesystem',
                )),
                ('unit_of_measure', models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='tags', to='predictive.unitofmeasure',
                )),
            ],
            options={
                'db_table': 'predictive_scada_tag',
                'ordering': ['equipment', 'tag_name'],
                'unique_together': {('company', 'equipment', 'tag_name')},
                'indexes': [
                    models.Index(
                        fields=['company', 'equipment', 'tag_name'],
                        name='predictive__company_scada_tag_idx',
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name='scadaalarmconfig',
            name='scada_tag',
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='alarms', to='predictive.scadatag',
            ),
        ),
        migrations.AddField(
            model_name='scadaalarmconfig',
            name='unit_of_measure',
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='alarms', to='predictive.unitofmeasure',
            ),
        ),
    ]
