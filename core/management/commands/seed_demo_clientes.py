"""
seed_demo_clientes — sembrado de demo comercial para MDN, AUS y CCP.

Garantiza tres cosas en cada tenant (idempotente):

1. Estructura base (Company, Equipment, planes, triggers, plan↔equipo) —
   delegada a los seeds existentes (`seed_chancado_demo`, `seed_sanitaria_demo`,
   `seed_airport_demo`), que ya usan `get_or_create`.

2. Histórico de 12 meses de WorkOrders cerradas, distribuidas según
   `interval_days` de cada trigger CALENDAR (con cap a 1 cada 14 días para
   planes diarios/semanales: evita saturar la BD demo). Útil para que
   dashboards/KPIs (MTBF, MTTR, cumplimiento) se vean cargados.

3. ~30–50 WorkOrders en las próximas 4 semanas, mix de estados
   (IN_PROGRESS / SCHEDULED / PLANNED / REQUESTED) y prioridades
   ponderadas por `equipment.criticality`.

Idempotencia: las WOs creadas por este comando se marcan con el prefijo
``[DEMO_PLAN]`` en `description`. Al re-ejecutarse se borran todas las
WOs con ese marcador antes de regenerar. Las WOs creadas por los seeds
base (sin marcador) no se tocan.

Uso:
    python manage.py seed_demo_clientes
    python manage.py seed_demo_clientes --skip-base-seeds
    python manage.py seed_demo_clientes --companies MDN,AUS
    python manage.py seed_demo_clientes --orders-per-tenant 50 \\
                                        --months-back 12 --weeks-forward 4
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from core.models import Company
from maintenance.models import (
    MaintenancePlan,
    MaintenancePlanEquipment,
    MaintenanceTrigger,
    WorkOrder,
    WorkOrderStatusLog,
)
from maintenance.services import (
    create_or_replace_procedure_snapshot,
    create_work_order_with_generated_number,
)

DEMO_MARKER = '[DEMO_PLAN]'

# Companies que cubre este comando; cada entrada referencia el management
# command que crea la estructura base (Company, equipos, planes, triggers,
# plan↔equipo). Los tres seeds aceptan `--reset` y son idempotentes.
TENANT_SEEDS = [
    ('MDN', 'seed_chancado_demo'),
    ('AUS', 'seed_sanitaria_demo'),
    ('CCP', 'seed_airport_demo'),
]

# Cap superior para no saturar el histórico con planes diarios/semanales.
# Equivale a "una OT cada ~14 días" sobre el periodo de histórico solicitado.
HISTORY_MIN_INTERVAL_DAYS = 14

# Tope absoluto de OTs históricas por tenant. Si la matriz (planes × equipos ×
# ocurrencias) excede este número, se samplea uniformemente para mantener la
# BD demo a un tamaño razonable (carga rápida de listados/dashboards).
HISTORY_MAX_PER_TENANT = 1200

# Mix objetivo de estados en la ventana futura (proporciones).
FUTURE_STATUS_MIX = [
    ('IN_PROGRESS', 0.15),
    ('SCHEDULED', 0.40),
    ('PLANNED', 0.25),
    ('REQUESTED', 0.20),
]

# Prioridad ponderada por criticidad de equipo (suma 1.0 por fila).
PRIORITY_BY_CRITICALITY = {
    'A_CRITICAL': [('CRITICAL', 0.25), ('HIGH', 0.45), ('MEDIUM', 0.25), ('LOW', 0.05)],
    'B_IMPORTANT': [('CRITICAL', 0.05), ('HIGH', 0.30), ('MEDIUM', 0.50), ('LOW', 0.15)],
    'C_GENERAL': [('CRITICAL', 0.0), ('HIGH', 0.10), ('MEDIUM', 0.50), ('LOW', 0.40)],
}


def _wo_title(plan_name, equipment_name):
    """WorkOrder.title está limitado a 300 chars; truncamos con margen."""
    raw = f'{plan_name} - {equipment_name}'
    return raw if len(raw) <= 290 else raw[:287] + '...'


@dataclass
class TenantStats:
    company_code: str
    deleted: int = 0
    history: int = 0
    future: int = 0


class Command(BaseCommand):
    help = (
        'Siembra planificación anual + 4 semanas de OTs en MDN/AUS/CCP. '
        'Idempotente: re-ejecutar regenera la planificación sin duplicar '
        'datos base.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--companies',
            default='MDN,AUS,CCP',
            help='Codes de companies a procesar separadas por coma. Default: MDN,AUS,CCP',
        )
        parser.add_argument(
            '--skip-base-seeds',
            action='store_true',
            help='No ejecutar los seeds base (asume que la estructura ya existe).',
        )
        parser.add_argument(
            '--months-back', type=int, default=12,
            help='Meses de histórico (OTs CLOSED). Default: 12',
        )
        parser.add_argument(
            '--weeks-forward', type=int, default=4,
            help='Semanas hacia adelante (OTs futuras). Default: 4',
        )
        parser.add_argument(
            '--orders-per-tenant', type=int, default=80,
            help='OTs futuras objetivo por tenant (±10). Default: 80',
        )
        parser.add_argument(
            '--seed', type=int, default=42,
            help='Semilla del RNG para reproducibilidad. Default: 42',
        )

    def handle(self, *args, **opts):
        wanted_codes = {c.strip().upper() for c in opts['companies'].split(',') if c.strip()}
        rng = random.Random(opts['seed'])
        now = timezone.now()

        # 1. Seeds base — sólo para los tenants pedidos.
        if not opts['skip_base_seeds']:
            self.stdout.write(self.style.HTTP_INFO('=== Fase 1: seeds base ==='))
            for code, cmd_name in TENANT_SEEDS:
                if code not in wanted_codes:
                    continue
                self.stdout.write(f'  → {cmd_name} ({code})')
                call_command(cmd_name)
        else:
            self.stdout.write(self.style.WARNING('Saltando seeds base (--skip-base-seeds)'))

        # 2. Planificación: para cada company encontrada, regenerar OTs demo.
        self.stdout.write(self.style.HTTP_INFO('=== Fase 2: planificación ==='))
        all_stats: list[TenantStats] = []
        for code in sorted(wanted_codes):
            company = Company.objects.filter(code=code).first()
            if not company:
                self.stdout.write(self.style.WARNING(
                    f'  ! Company {code} no existe — saltando'
                ))
                continue
            stats = self._seed_company_planning(
                company=company,
                now=now,
                rng=rng,
                months_back=opts['months_back'],
                weeks_forward=opts['weeks_forward'],
                target_future=opts['orders_per_tenant'],
            )
            all_stats.append(stats)

        # 3. Reporte final.
        self.stdout.write(self.style.HTTP_INFO('=== Resumen ==='))
        for s in all_stats:
            self.stdout.write(
                f'  {s.company_code}: -{s.deleted} previas, '
                f'+{s.history} histórico, +{s.future} futuras'
            )
        self.stdout.write(self.style.SUCCESS('seed_demo_clientes OK'))

    @transaction.atomic
    def _seed_company_planning(
        self, *, company, now, rng, months_back, weeks_forward, target_future,
    ) -> TenantStats:
        stats = TenantStats(company_code=company.code)

        # Limpiar OTs demo previas (las del seed base no llevan marcador).
        prev = WorkOrder.objects.filter(
            company=company, description__startswith=DEMO_MARKER,
        )
        stats.deleted = prev.count()
        prev.delete()

        # Cargar (plan, trigger, equipos) — sólo planes activos con trigger
        # CALENDAR e interval_days definido.
        plan_links = self._load_plan_equipment_links(company)
        if not plan_links:
            self.stdout.write(self.style.WARNING(
                f'  ! {company.code}: sin planes con triggers CALENDAR — saltando'
            ))
            return stats

        requester = self._default_user(company)
        technicians = list(
            User.objects.filter(company=company, role='TECHNICIAN').order_by('id')
        )

        # Histórico: para cada (plan, trigger, equipo), distribuir OTs cerradas
        # respetando interval_days (con cap a HISTORY_MIN_INTERVAL_DAYS).
        # Recolectamos primero todas las (plan, trigger, equipo, fecha) y
        # samplemos al cap global — así un tenant denso (AUS) no genera
        # miles de OTs y un tenant ligero (CCP) conserva todas las suyas.
        history_start = now - timedelta(days=months_back * 30)
        history_jobs = []
        for plan, trigger, equipment in plan_links:
            spacing = max(trigger.interval_days, HISTORY_MIN_INTERVAL_DAYS)
            occurrences = self._history_dates(
                start=history_start, end=now - timedelta(days=2),
                spacing_days=spacing, rng=rng,
            )
            for ideal_date in occurrences:
                history_jobs.append((plan, trigger, equipment, ideal_date))

        if len(history_jobs) > HISTORY_MAX_PER_TENANT:
            history_jobs = rng.sample(history_jobs, HISTORY_MAX_PER_TENANT)

        for plan, trigger, equipment, ideal_date in history_jobs:
            self._create_history_wo(
                company=company, plan=plan, trigger=trigger,
                equipment=equipment, ideal_date=ideal_date,
                requester=requester, technicians=technicians, rng=rng,
            )
            stats.history += 1

        # Futuro: muestreamos pares (plan, equipo) hasta llenar el target.
        future_target = target_future + rng.randint(-10, 10)
        future_count = self._seed_future_window(
            company=company, plan_links=plan_links, now=now,
            weeks_forward=weeks_forward, target=future_target,
            requester=requester, technicians=technicians, rng=rng,
        )
        stats.future = future_count

        return stats

    # ------------------------------------------------------------------ helpers

    def _load_plan_equipment_links(self, company):
        """Devuelve lista [(plan, trigger, equipment), ...] usable para la demo."""
        triggers = MaintenanceTrigger.objects.filter(
            plan__company=company,
            plan__is_active=True,
            trigger_type='CALENDAR',
            interval_days__isnull=False,
        ).select_related('plan')

        links = []
        for trigger in triggers:
            equipment_qs = MaintenancePlanEquipment.objects.filter(
                plan=trigger.plan,
            ).select_related('equipment', 'equipment__area__division')
            for link in equipment_qs:
                if not link.equipment.is_active:
                    continue
                links.append((trigger.plan, trigger, link.equipment))
        return links

    def _default_user(self, company):
        return (
            User.objects.filter(company=company, role='SUPERINTENDENT').first()
            or User.objects.filter(company=company, role='PLANNER').first()
            or User.objects.filter(company=company).first()
        )

    def _history_dates(self, *, start, end, spacing_days, rng):
        """Genera fechas distribuidas cada `spacing_days` con jitter ±10%."""
        dates = []
        cursor = start + timedelta(days=spacing_days)
        while cursor < end:
            jitter = rng.uniform(-0.1, 0.1) * spacing_days
            dates.append(cursor + timedelta(days=jitter))
            cursor += timedelta(days=spacing_days)
        return dates

    def _create_history_wo(
        self, *, company, plan, trigger, equipment, ideal_date,
        requester, technicians, rng,
    ):
        procedure = plan.procedures.first()
        estimated = Decimal(
            str((procedure.estimated_duration_minutes / 60) if procedure else 2)
        )
        actual = (estimated * Decimal(str(rng.uniform(0.85, 1.20)))).quantize(Decimal('0.01'))

        window_start = ideal_date - timedelta(days=trigger.tolerance_before)
        window_end = ideal_date + timedelta(days=trigger.tolerance_after)
        started_at = ideal_date - timedelta(hours=rng.uniform(0, 2))
        completed_at = started_at + timedelta(hours=float(actual))
        closed_at = completed_at + timedelta(hours=rng.uniform(0.5, 4))

        priority = self._pick_priority(equipment.criticality, rng)
        assigned = rng.choice(technicians) if technicians else None

        wo = WorkOrder.objects.create(
            number=self._next_number_for_year(ideal_date),
            company=company,
            division=equipment.area.division,
            equipment=equipment,
            plan=plan,
            procedure=procedure,
            maintenance_type=plan.maintenance_type,
            priority=priority,
            status='CLOSED',
            title=_wo_title(plan.name, equipment.name),
            description=f'{DEMO_MARKER} Histórico — generado por seed_demo_clientes.',
            window_start=window_start,
            window_ideal=ideal_date,
            window_end=window_end,
            started_at=started_at,
            completed_at=completed_at,
            closed_at=closed_at,
            closed_by=requester,
            assigned_to=assigned,
            estimated_hours=estimated,
            actual_hours=actual,
            requested_by=requester,
        )

        # Trazabilidad mínima de transiciones para no romper reportes
        # que asumen que toda WO CLOSED tuvo al menos una transición.
        WorkOrderStatusLog.objects.create(
            work_order=wo, from_status='', to_status='REQUESTED',
            changed_by=requester, reason='[DEMO_PLAN] histórico',
        )
        WorkOrderStatusLog.objects.create(
            work_order=wo, from_status='REQUESTED', to_status='CLOSED',
            changed_by=requester, reason='[DEMO_PLAN] cierre histórico',
        )

        # Snapshot del procedure: sin esto la pestaña Checklist queda vacía
        # (el frontend lee snapshot_data, no procedure live).
        if procedure is not None:
            create_or_replace_procedure_snapshot(wo, procedure=procedure)

    def _seed_future_window(
        self, *, company, plan_links, now, weeks_forward, target,
        requester, technicians, rng,
    ):
        if not plan_links:
            return 0

        # Si hay >= target pares disponibles, sample sin reposición.
        # Si hay menos (CCP típicamente), sample CON reposición para llenar
        # el target — un mismo (plan, equipo) puede tener varias OTs futuras
        # con fechas distintas (REQUESTED→PLANNED→SCHEDULED es un flujo válido).
        if len(plan_links) >= target:
            sample = rng.sample(plan_links, target)
        else:
            sample = rng.choices(plan_links, k=target)

        # Distribuir status y fechas dentro de la ventana de N semanas.
        days_window = weeks_forward * 7
        statuses_pool = self._build_status_pool(len(sample), rng)

        # Evitar 2 IN_PROGRESS sobre el mismo (plan, equipo) —
        # OPEN_WORK_ORDER_STATUSES bloquea triggers automáticos si existe
        # otra abierta. Mantener una sola IN_PROGRESS por par es realista.
        in_progress_seen = set()
        for i, status in enumerate(statuses_pool):
            if status != 'IN_PROGRESS':
                continue
            key = (sample[i][0].id, sample[i][2].id)
            if key in in_progress_seen:
                statuses_pool[i] = 'SCHEDULED'
            else:
                in_progress_seen.add(key)

        created = 0
        for (plan, trigger, equipment), status in zip(sample, statuses_pool):
            ideal_date, window_start, window_end, started_at = self._future_dates(
                now=now, status=status, days_window=days_window, rng=rng,
                trigger=trigger,
            )
            procedure = plan.procedures.first()
            estimated = Decimal(
                str((procedure.estimated_duration_minutes / 60) if procedure else 2)
            )
            priority = self._pick_priority(equipment.criticality, rng)
            assigned = rng.choice(technicians) if technicians and status != 'REQUESTED' else None

            wo = create_work_order_with_generated_number(
                now=now,
                company=company,
                division=equipment.area.division,
                equipment=equipment,
                plan=plan,
                procedure=procedure,
                maintenance_type=plan.maintenance_type,
                priority=priority,
                status=status,
                title=_wo_title(plan.name, equipment.name),
                description=f'{DEMO_MARKER} Próximas {weeks_forward} semanas.',
                window_start=window_start,
                window_ideal=ideal_date,
                window_end=window_end,
                started_at=started_at,
                assigned_to=assigned,
                estimated_hours=estimated,
                requested_by=requester,
            )

            WorkOrderStatusLog.objects.create(
                work_order=wo, from_status='', to_status=status,
                changed_by=requester, reason='[DEMO_PLAN] futuro',
            )
            if procedure is not None:
                create_or_replace_procedure_snapshot(wo, procedure=procedure)
            created += 1

        return created

    def _build_status_pool(self, n, rng):
        """Construye una lista de longitud N con la mezcla FUTURE_STATUS_MIX."""
        pool = []
        for status, weight in FUTURE_STATUS_MIX:
            pool.extend([status] * round(n * weight))
        # Ajuste fino por redondeo
        while len(pool) < n:
            pool.append(FUTURE_STATUS_MIX[1][0])  # SCHEDULED como relleno
        pool = pool[:n]
        rng.shuffle(pool)
        return pool

    def _future_dates(self, *, now, status, days_window, rng, trigger):
        tol_before = timedelta(days=trigger.tolerance_before)
        tol_after = timedelta(days=trigger.tolerance_after)

        if status == 'IN_PROGRESS':
            ideal = now + timedelta(hours=rng.uniform(2, 8))
            window_start = now - timedelta(hours=4)
            window_end = ideal + tol_after
            started_at = now - timedelta(hours=rng.uniform(0.5, 4))
            return ideal, window_start, window_end, started_at

        if status == 'SCHEDULED':
            ideal = now + timedelta(days=rng.uniform(1, 14))
        elif status == 'PLANNED':
            ideal = now + timedelta(days=rng.uniform(15, days_window))
        else:  # REQUESTED
            ideal = now + timedelta(days=rng.uniform(7, days_window))

        return ideal, ideal - tol_before, ideal + tol_after, None

    def _pick_priority(self, criticality, rng):
        weights = PRIORITY_BY_CRITICALITY.get(
            criticality, PRIORITY_BY_CRITICALITY['B_IMPORTANT'],
        )
        priorities, probs = zip(*weights)
        return rng.choices(priorities, weights=probs, k=1)[0]

    def _next_number_for_year(self, dt):
        """Asigna número WO-YYYY-###### usando el año de la OT histórica.

        No reusa `generate_work_order_number` porque ese helper indexa al
        año actual; aquí queremos que las OTs históricas conserven el año
        en que ocurrieron (mejor lectura en reportes anuales).
        """
        prefix = f'WO-{dt.year}-'
        existing = (
            WorkOrder.objects
            .filter(number__startswith=prefix, number__regex=rf'^WO-{dt.year}-\d+$')
            .values_list('number', flat=True)
        )
        max_seq = 0
        for n in existing:
            try:
                v = int(str(n).rsplit('-', 1)[-1])
            except (TypeError, ValueError):
                continue
            if v > max_seq:
                max_seq = v
        return f'{prefix}{max_seq + 1:06d}'
