"""PDF / Excel exporters for maintenance reports and work orders."""
from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


# ---------------------------------------------------------------------------
# PDF: Work order closure report
# ---------------------------------------------------------------------------

def _styles():
    base = getSampleStyleSheet()
    base.add(ParagraphStyle(
        name='SentinelTitle',
        parent=base['Title'],
        fontSize=16,
        textColor=colors.HexColor('#0D47A1'),
        spaceAfter=12,
    ))
    base.add(ParagraphStyle(
        name='SentinelSection',
        parent=base['Heading2'],
        fontSize=12,
        textColor=colors.HexColor('#0D47A1'),
        spaceBefore=12,
        spaceAfter=6,
    ))
    return base


def _fmt(value) -> str:
    if value is None:
        return '—'
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M')
    if isinstance(value, Decimal):
        return f'{value:.2f}'
    return str(value)


def render_work_order_pdf(work_order) -> bytes:
    """Return a PDF with the closure report of a work order."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2 * cm, bottomMargin=2 * cm,
    )
    styles = _styles()
    story = []

    story.append(Paragraph(f'Informe de Orden de Trabajo — {work_order.number}', styles['SentinelTitle']))
    story.append(Paragraph(
        f"<b>Empresa:</b> {work_order.company.name} · "
        f"<b>División:</b> {work_order.division.name}",
        styles['Normal'],
    ))
    story.append(Spacer(1, 0.3 * cm))

    # Basic info table
    info_rows = [
        ['Título', work_order.title],
        ['Equipo', f'{work_order.equipment.code} — {work_order.equipment.name}'],
        ['Tipo', work_order.get_maintenance_type_display()],
        ['Prioridad', work_order.get_priority_display()],
        ['Estado', work_order.get_status_display()],
        ['Asignado a', work_order.assigned_to.get_full_name() if work_order.assigned_to else '—'],
        ['Ventana inicio', _fmt(work_order.window_start)],
        ['Ventana ideal', _fmt(work_order.window_ideal)],
        ['Ventana fin', _fmt(work_order.window_end)],
        ['Iniciada', _fmt(work_order.started_at)],
        ['Completada', _fmt(work_order.completed_at)],
        ['Cerrada', _fmt(work_order.closed_at)],
        ['Horas estimadas', _fmt(work_order.estimated_hours)],
        ['Horas reales', _fmt(work_order.actual_hours)],
        ['Horas de detención', _fmt(work_order.downtime_hours)],
    ]
    table = Table(info_rows, colWidths=[5 * cm, 11 * cm])
    table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(table)

    # Description
    if work_order.description:
        story.append(Paragraph('Descripción', styles['SentinelSection']))
        story.append(Paragraph(work_order.description.replace('\n', '<br/>'), styles['Normal']))

    # Failure analysis
    if work_order.failure_code or work_order.cause_code or work_order.remedy_code:
        story.append(Paragraph('Análisis de falla', styles['SentinelSection']))
        fa_rows = [
            ['Falla', f'{work_order.failure_code.code} — {work_order.failure_code.description}' if work_order.failure_code else '—'],
            ['Causa', f'{work_order.cause_code.code} — {work_order.cause_code.description}' if work_order.cause_code else '—'],
            ['Remedio', f'{work_order.remedy_code.code} — {work_order.remedy_code.description}' if work_order.remedy_code else '—'],
        ]
        fa_table = Table(fa_rows, colWidths=[3 * cm, 13 * cm])
        fa_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.lightgrey),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        story.append(fa_table)

    # Checklist responses
    responses = list(work_order.checklist_responses.select_related('template').order_by('template__order'))
    if responses:
        story.append(Paragraph('Checklist ejecutado', styles['SentinelSection']))
        header = ['#', 'Descripción', 'Tipo', 'Resultado']
        data = [header]
        for r in responses:
            t = r.template
            if t.step_type == 'CHECK':
                result = 'Sí' if r.value_check else 'No'
            elif t.step_type in ('MEASUREMENT', 'TORQUE'):
                result = f'{r.value_numeric} {t.unit or ""}'.strip() if r.value_numeric is not None else '—'
            elif t.step_type == 'PHOTO':
                result = 'Foto adjunta' if r.value_photo else 'Sin foto'
            else:
                result = (r.value_text or '—')[:60]
            data.append([str(t.order), t.description[:70], t.step_type, result])
        ck_table = Table(data, colWidths=[1 * cm, 9 * cm, 3 * cm, 3 * cm])
        ck_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E3F2FD')),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.25, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        story.append(ck_table)

    # Notes
    if work_order.notes:
        story.append(Paragraph('Notas de cierre', styles['SentinelSection']))
        story.append(Paragraph(work_order.notes.replace('\n', '<br/>'), styles['Normal']))

    # Footer
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(
        f'Generado por Sentinel CMMS el {datetime.now().strftime("%Y-%m-%d %H:%M")}',
        ParagraphStyle(name='Footer', parent=styles['Normal'], fontSize=7, textColor=colors.grey),
    ))

    doc.build(story)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# XLSX: Compliance report
# ---------------------------------------------------------------------------

def render_compliance_xlsx(report: dict) -> bytes:
    """Build an Excel workbook with the compliance report payload."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = 'Cumplimiento'

    header_fill = PatternFill(start_color='0D47A1', end_color='0D47A1', fill_type='solid')
    header_font = Font(bold=True, color='FFFFFF')
    header_align = Alignment(horizontal='center', vertical='center')

    ws['A1'] = 'Reporte de cumplimiento de mantenimiento'
    ws['A1'].font = Font(bold=True, size=14, color='0D47A1')
    ws.merge_cells('A1:F1')

    ws['A2'] = 'Período'
    ws['B2'] = f"{report.get('date_from', '')} → {report.get('date_to', '')}"
    ws['A2'].font = Font(bold=True)

    # KPI summary
    ws['A4'] = 'Indicadores'
    ws['A4'].font = Font(bold=True, size=12, color='0D47A1')

    summary = report.get('summary', {})
    kpis = [
        ('OTs totales', summary.get('total')),
        ('Completadas a tiempo', summary.get('on_time')),
        ('Cumplimiento (%)', summary.get('compliance_pct')),
        ('MTBF (h)', summary.get('mtbf_hours')),
        ('MTTR (h)', summary.get('mttr_hours')),
    ]
    for idx, (label, value) in enumerate(kpis, start=5):
        ws.cell(row=idx, column=1, value=label).font = Font(bold=True)
        ws.cell(row=idx, column=2, value=value)

    # Breakdown table (if present)
    breakdown = report.get('breakdown') or report.get('by_division') or []
    start_row = 12
    if breakdown:
        headers = list(breakdown[0].keys())
        for col, h in enumerate(headers, start=1):
            c = ws.cell(row=start_row, column=col, value=h.replace('_', ' ').title())
            c.fill = header_fill
            c.font = header_font
            c.alignment = header_align
        for r_idx, row in enumerate(breakdown, start=start_row + 1):
            for c_idx, h in enumerate(headers, start=1):
                ws.cell(row=r_idx, column=c_idx, value=row.get(h))

    # Auto width
    for col_idx in range(1, ws.max_column + 1):
        column = get_column_letter(col_idx)
        max_len = 10
        for cell in ws[column]:
            if cell.value is not None:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[column].width = min(max_len + 2, 40)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
