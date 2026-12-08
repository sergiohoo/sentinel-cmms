"""
Dump completo de un tenant a un fixture Django loaddata-compatible.

Uso:
    python scripts/dump_company.py ANDINA > andina_fixture.json

El orden de los querysets es topológico (padres antes que hijos) para que
loaddata no falle por FK no resuelta. Excluye catálogos globales
(UnitOfMeasure) y tablas de runtime/sync (AuditLog, SyncTombstone, readings
de alta frecuencia).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sentinel_cmms.settings")
django.setup()

from django.core import serializers  # noqa: E402

from accounts.models import CrewAssignment, Shift, User  # noqa: E402
from assets.models import (  # noqa: E402
    Component,
    Equipment,
    EquipmentMeter,
    MeterReading,
    SystemCategory,
)
from core.models import Area, Company, Division  # noqa: E402
from inventory.models import SparePart, Warehouse  # noqa: E402
from lubrication.models import (  # noqa: E402
    LubricantCatalog,
    LubricationPoint,
    OilAnalysisThreshold,
)
from maintenance.models import (  # noqa: E402
    CauseCode,
    ChecklistResponse,
    ChecklistTemplate,
    FailureCode,
    MaintenancePlan,
    MaintenancePlanEquipment,
    MaintenanceProcedure,
    MaintenanceTrigger,
    RemedyCode,
    WorkOrder,
    WorkOrderStatusLog,
)
from predictive.models import (  # noqa: E402
    MeasurementPoint,
    PredictiveRoute,
    PredictiveRoutePoint,
    PredictiveTechnique,
    ScadaAlarmConfig,
    ScadaIngestionToken,
    ScadaSourceSystem,
    ScadaTag,
)


def main():
    company_code = sys.argv[1].upper() if len(sys.argv) > 1 else "ANDINA"
    co = Company.objects.get(code=company_code)

    co_filter = {"company": co}
    div_filter = {"division__company": co}
    eq_filter = {"equipment__area__division__company": co}
    plan_filter = {"plan__company": co}

    querysets = [
        Company.objects.filter(pk=co.pk),
        Division.objects.filter(company=co),
        Area.objects.filter(division__company=co),
        User.objects.filter(company=co),
        Shift.objects.filter(**div_filter),
        CrewAssignment.objects.filter(shift__division__company=co),
        SystemCategory.objects.filter(**co_filter),
        Equipment.objects.filter(area__division__company=co),
        Component.objects.filter(**eq_filter),
        EquipmentMeter.objects.filter(**eq_filter),
        MeterReading.objects.filter(meter__equipment__area__division__company=co),
        FailureCode.objects.filter(**co_filter),
        CauseCode.objects.filter(**co_filter),
        RemedyCode.objects.filter(**co_filter),
        Warehouse.objects.filter(**div_filter),
        SparePart.objects.filter(**co_filter),
        PredictiveTechnique.objects.filter(**co_filter),
        MeasurementPoint.objects.filter(**eq_filter),
        ScadaSourceSystem.objects.filter(**co_filter),
        ScadaTag.objects.filter(**co_filter),
        ScadaAlarmConfig.objects.filter(**eq_filter),
        ScadaIngestionToken.objects.filter(**co_filter),
        LubricantCatalog.objects.filter(**co_filter),
        LubricationPoint.objects.filter(**eq_filter),
        OilAnalysisThreshold.objects.filter(lubricant__company=co),
        MaintenancePlan.objects.filter(**co_filter),
        MaintenancePlanEquipment.objects.filter(**plan_filter),
        MaintenanceTrigger.objects.filter(**plan_filter),
        MaintenanceProcedure.objects.filter(**co_filter),
        ChecklistTemplate.objects.filter(procedure__company=co),
        PredictiveRoute.objects.filter(**div_filter),
        PredictiveRoutePoint.objects.filter(point__equipment__area__division__company=co),
        WorkOrder.objects.filter(**co_filter),
        WorkOrderStatusLog.objects.filter(work_order__company=co),
        ChecklistResponse.objects.filter(work_order__company=co),
    ]

    combined = []
    counts = []
    for qs in querysets:
        chunk = serializers.serialize("python", qs)
        combined.extend(chunk)
        counts.append((qs.model.__name__, len(chunk)))

    sys.stderr.write(f"=== Dump tenant {company_code} ===\n")
    for name, n in counts:
        sys.stderr.write(f"  {name}: {n}\n")
    sys.stderr.write(f"  TOTAL objetos: {len(combined)}\n")

    sys.stdout.write(json.dumps(combined, indent=2, default=str))


if __name__ == "__main__":
    main()
