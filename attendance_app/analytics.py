"""
analytics.py — Advanced Analytics and Report Generation

Handles:
- Correlation heatmap data
- Attendance risk detection
- PDF report generation (using ReportLab)
- CSV export
"""

import pandas as pd
import numpy as np
import io
import csv
import json
from datetime import datetime
from pathlib import Path
from django.conf import settings

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle, Paragraph,
                                     Spacer, HRFlowable)
    from reportlab.lib.units import inch
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

from .utils import preprocess_data, analyze_attendance, _apply_filters


def get_correlation_data(filters=None):
    """
    Returns correlation matrix for numeric columns as JSON.
    Used by the heatmap chart.
    """
    df = preprocess_data()
    df = _apply_filters(df, filters or {})

    cols = ['working_hours', 'overtime_hours', 'late_minutes', 'salary_loss', 'productivity_score']
    available = [c for c in cols if c in df.columns]
    corr = df[available].corr().round(3)

    return {
        'labels': available,
        'matrix': corr.values.tolist(),
    }


def get_scatter_data(filters=None):
    """Returns late_minutes vs working_hours scatter data per department."""
    df = preprocess_data()
    df = _apply_filters(df, filters or {})
    df = df[df['working_hours'] > 0]

    dept_colors = {
        'Production': '#10b981',
        'Packing': '#6366f1',
        'Quality Control': '#f59e0b',
        'Maintenance': '#ef4444',
        'Warehouse': '#3b82f6',
        'Administration': '#8b5cf6',
    }

    datasets = []
    for dept, group in df.groupby('department'):
        sample = group.sample(min(len(group), 50), random_state=42)
        datasets.append({
            'label': dept,
            'data': [{'x': row['working_hours'], 'y': row['late_minutes'],
                      'worker': row['worker_name']}
                     for _, row in sample.iterrows()],
            'backgroundColor': dept_colors.get(dept, '#999'),
        })

    return {'datasets': datasets}


def get_boxplot_data(filters=None):
    """Returns overtime distribution per department for box plot."""
    df = preprocess_data()
    df = _apply_filters(df, filters or {})

    result = {}
    for dept, group in df.groupby('department'):
        ot = group['overtime_hours'].dropna().tolist()
        if ot:
            q1, q2, q3 = np.percentile(ot, [25, 50, 75])
            iqr = q3 - q1
            result[dept] = {
                'min': max(min(ot), q1 - 1.5 * iqr),
                'q1': round(q1, 2),
                'median': round(q2, 2),
                'q3': round(q3, 2),
                'max': min(max(ot), q3 + 1.5 * iqr),
                'mean': round(np.mean(ot), 2),
            }
    return result


def generate_pdf_report(filters=None):
    """
    Generates a professional PDF attendance report.
    Returns a bytes buffer.
    """
    df = preprocess_data()
    df = _apply_filters(df, filters or {})
    stats = analyze_attendance(df)
    summary = stats['summary']

    buffer = io.BytesIO()

    if not REPORTLAB_AVAILABLE:
        # Fallback: plain text PDF-like content
        buffer.write(b"PDF generation requires reportlab. Install it with: pip install reportlab\n")
        buffer.seek(0)
        return buffer

    doc = SimpleDocTemplate(buffer, pagesize=A4,
                             rightMargin=50, leftMargin=50,
                             topMargin=50, bottomMargin=50)
    styles = getSampleStyleSheet()
    story = []

    # Title
    title_style = ParagraphStyle('title', parent=styles['Title'],
                                  fontSize=20, spaceAfter=6, textColor=colors.HexColor('#1e293b'))
    story.append(Paragraph("Worker Attendance System", title_style))
    story.append(Paragraph(f"Analytics Report — Generated: {datetime.now().strftime('%d %b %Y %H:%M')}",
                             styles['Normal']))
    story.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor('#6366f1')))
    story.append(Spacer(1, 0.2 * inch))

    # Summary section
    story.append(Paragraph("Executive Summary", styles['Heading2']))
    summary_data = [
        ['Metric', 'Value'],
        ['Total Records', str(summary['total_records'])],
        ['Total Workers', str(summary['total_workers'])],
        ['Present Count', str(summary['present_count'])],
        ['Absent Count', str(summary['absent_count'])],
        ['Late Count', str(summary['late_count'])],
        ['Attendance Rate', f"{summary['attendance_rate']}%"],
        ['Avg Working Hours', f"{summary['avg_working_hours']} hrs"],
        ['Avg Overtime', f"{summary['avg_overtime']} hrs"],
        ['Total Salary Loss', f"₹{summary['total_salary_loss']:,.2f}"],
        ['Total Overtime Pay', f"₹{summary['total_overtime_pay']:,.2f}"],
        ['Highest Absenteeism Dept', summary['worst_department']],
    ]
    t = Table(summary_data, colWidths=[3 * inch, 3 * inch])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#6366f1')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 11),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f8fafc'), colors.white]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
        ('PADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.3 * inch))

    # Department stats
    story.append(Paragraph("Department-wise Attendance", styles['Heading2']))
    dept_stats = stats['department_stats']
    if dept_stats:
        dept_headers = ['Department', 'Total', 'Present', 'Absent', 'Late', 'Att. %', 'Salary Loss']
        dept_rows = [[
            d['department'], d['total'], d['present'], d['absent'],
            d.get('late', 0), f"{d['attendance_pct']}%", f"₹{d['salary_loss']:,.0f}"
        ] for d in dept_stats]
        dept_table_data = [dept_headers] + dept_rows
        dt = Table(dept_table_data, repeatRows=1)
        dt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f8fafc'), colors.white]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('PADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(dt)

    story.append(Spacer(1, 0.3 * inch))

    # At-risk workers
    story.append(Paragraph("⚠ At-Risk Workers (Attendance < 70%)", styles['Heading2']))
    at_risk = stats['at_risk_workers']
    if at_risk:
        risk_headers = ['Worker ID', 'Worker Name', 'Department', 'Attendance %', 'Absent Days']
        risk_rows = [[r['worker_id'], r['worker_name'], r['department'],
                      f"{r['attendance_pct']}%", r['absent_days']] for r in at_risk[:20]]
        risk_data = [risk_headers] + risk_rows
        rt = Table(risk_data, repeatRows=1)
        rt.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#ef4444')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#fef2f2'), colors.white]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#fecaca')),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('PADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(rt)
    else:
        story.append(Paragraph("No at-risk workers found in this period.", styles['Normal']))

    doc.build(story)
    buffer.seek(0)
    return buffer


def generate_csv_report(filters=None):
    """
    Generates a CSV attendance summary report.
    Returns a string buffer.
    """
    df = preprocess_data()
    df = _apply_filters(df, filters or {})

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(['Worker Attendance System — Attendance Report'])
    writer.writerow([f'Generated: {datetime.now().strftime("%d %b %Y %H:%M")}'])
    writer.writerow([])

    writer.writerow(['worker_id', 'worker_name', 'department', 'job_role', 'date',
                     'shift_type', 'attendance_status', 'check_in_time', 'check_out_time',
                     'working_hours', 'overtime_hours', 'late_minutes', 'salary_loss'])
    for _, row in df.iterrows():
        writer.writerow([
            row['worker_id'], row['worker_name'], row['department'], row['job_role'],
            row['date'].strftime('%Y-%m-%d'), row['shift_type'], row['attendance_status'],
            row.get('check_in_time', ''), row.get('check_out_time', ''),
            row['working_hours'], row['overtime_hours'], row['late_minutes'],
            round(row['salary_loss'], 2)
        ])

    output.seek(0)
    return output.getvalue()
