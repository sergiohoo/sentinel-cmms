"""Generate synthetic SCADA readings for the demo.

Usage:
    python manage.py simulate_scada --company MDN --interval 5 --duration 600
    python manage.py simulate_scada --company MDN --aggressive --duration 120

For every active ScadaAlarmConfig on the target company, the command loops
`duration / interval` times, generating a value from a random walk around
the config's `alarm_value` (scaled down as a setpoint). With some
probability it crosses `alarm_value` or `trip_value`, producing Alerts.

Readings are persisted through the ORM, but classification still goes
through `evaluate_scada_reading` so the logic matches the REST endpoint.
"""
from __future__ import annotations

import random
import time
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.models import Company
from predictive.models import ScadaAlarmConfig, ScadaReading
from predictive.services import evaluate_scada_reading


class Command(BaseCommand):
    help = 'Simulate SCADA readings for the demo by cycling every active ScadaAlarmConfig.'

    def add_arguments(self, parser):
        parser.add_argument('--company', required=True, help='Company code (e.g. MDN).')
        parser.add_argument('--interval', type=int, default=5, help='Seconds between readings per config.')
        parser.add_argument('--duration', type=int, default=600, help='Total duration in seconds.')
        parser.add_argument(
            '--aggressive', action='store_true',
            help='Force ~1 threshold crossing per minute per config (for live demo).',
        )

    def handle(self, *args, **options):
        company_code = options['company']
        interval = max(1, options['interval'])
        duration = max(interval, options['duration'])
        aggressive = options['aggressive']

        try:
            company = Company.objects.get(code=company_code)
        except Company.DoesNotExist as exc:
            raise CommandError(f'Company with code "{company_code}" does not exist.') from exc

        configs = list(
            ScadaAlarmConfig.objects.filter(
                equipment__area__division__company=company,
                is_active=True,
            ).select_related(
                'equipment', 'scada_tag__unit_of_measure', 'unit_of_measure',
            )
        )
        if not configs:
            raise CommandError(
                f'No active ScadaAlarmConfig found for company {company_code}. '
                'Run the seed first.',
            )

        self.stdout.write(self.style.SUCCESS(
            f'Simulating {len(configs)} SCADA configs for {duration}s '
            f'(interval {interval}s, aggressive={aggressive}).',
        ))

        prob_warning = 0.60 if aggressive else 0.10
        prob_critical = 0.20 if aggressive else 0.02

        cycles = duration // interval
        t0 = time.monotonic()
        total_readings = 0
        total_alerts = 0
        for _ in range(cycles):
            cycle_start = time.monotonic()
            for cfg in configs:
                value = self._next_value(cfg, prob_warning, prob_critical)
                # Unit now lives on the ScadaTag (Stage F). The simulator
                # mimics the bridge by posting it as text on the reading.
                tag_unit = ''
                if cfg.scada_tag_id and cfg.scada_tag.unit_of_measure_id:
                    tag_unit = cfg.scada_tag.unit_of_measure.symbol
                elif cfg.unit_of_measure_id:
                    tag_unit = cfg.unit_of_measure.symbol
                reading = ScadaReading.objects.create(
                    equipment=cfg.equipment,
                    tag_name=cfg.parameter,
                    value=value,
                    unit=tag_unit,
                    timestamp=timezone.now(),
                    source='SIMULATOR',
                )
                sev = evaluate_scada_reading(reading)
                total_readings += 1
                if sev:
                    total_alerts += 1
                    self.stdout.write(self.style.WARNING(
                        f'  {reading.timestamp:%H:%M:%S} {cfg.equipment.code} {cfg.parameter}={value} -> {sev}',
                    ))

            elapsed = time.monotonic() - cycle_start
            remaining = interval - elapsed
            if remaining > 0:
                time.sleep(remaining)
            if time.monotonic() - t0 >= duration:
                break

        self.stdout.write(self.style.SUCCESS(
            f'Done. Readings={total_readings}, alerts triggered={total_alerts}.',
        ))

    def _next_value(self, cfg: ScadaAlarmConfig, prob_warning: float, prob_critical: float) -> Decimal:
        """Return a value drawn to hit the thresholds with the configured probability."""
        alarm = float(cfg.alarm_value)
        trip = float(cfg.trip_value) if cfg.trip_value is not None else alarm * 1.2
        spread = max(abs(trip - alarm), abs(alarm) * 0.1, 0.1)
        is_high = cfg.alarm_type in (ScadaAlarmConfig.AlarmType.HIGH, ScadaAlarmConfig.AlarmType.HIGH_HIGH)

        roll = random.random()
        if roll < prob_critical:
            if is_high:
                value = trip + random.uniform(0.05, 1.0) * spread
            else:
                value = trip - random.uniform(0.05, 1.0) * spread
        elif roll < prob_critical + prob_warning:
            if is_high:
                value = alarm + random.uniform(0.05, 0.9) * spread
            else:
                value = alarm - random.uniform(0.05, 0.9) * spread
        else:
            # Normal band: drift below alarm (HIGH) / above alarm (LOW).
            if is_high:
                value = alarm - random.uniform(0.1, 1.0) * spread
            else:
                value = alarm + random.uniform(0.1, 1.0) * spread

        return Decimal(f'{value:.3f}')
