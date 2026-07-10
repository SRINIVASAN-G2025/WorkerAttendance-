"""
utils.py — CSV Data Loading and Preprocessing Utilities

This module handles all CSV file operations:
- load_csv_data(): Loads the local CSV file
- preprocess_data(): Cleans and transforms the data
- analyze_attendance(): Computes all KPI statistics
- generate_dashboard_data(): Prepares data for chart rendering
- generate_visualizations(): Creates Plotly JSON chart specs
"""

import pandas as pd
import numpy as np
from pathlib import Path
from django.conf import settings
import logging
import json
from datetime import datetime, date

logger = logging.getLogger(__name__)

# ─── 1. LOAD CSV DATA ────────────────────────────────────────────────────────

_cached_df = None  # In-memory cache to avoid repeated disk reads


def load_csv_data(force_reload=False):
    """
    Loads worker_attendance_data.csv from the project root.
    Returns a raw pandas DataFrame.
    Uses a module-level cache so the file is only read once per server session.
    """
    global _cached_df
    if _cached_df is not None and not force_reload:
        return _cached_df.copy()

    csv_path = Path(settings.CSV_FILE_PATH)
    if not csv_path.exists():
        logger.error(f"CSV file not found at {csv_path}")
        raise FileNotFoundError(f"worker_attendance_data.csv not found at {csv_path}")

    df = pd.read_csv(csv_path, dtype={
        'worker_id': str,
        'worker_name': str,
        'department': str,
        'job_role': str,
        'shift_type': str,
        'attendance_status': str,
        'gender': str,
        'location': str,
        'supervisor_name': str,
    })
    _cached_df = df
    logger.info(f"CSV loaded: {len(df)} records from {csv_path}")
    return df.copy()


# ─── 2. PREPROCESS DATA ──────────────────────────────────────────────────────

def preprocess_data(df=None):
    """
    Cleans and prepares the raw DataFrame:
    - Fills missing values
    - Removes duplicates
    - Converts date and time columns
    - Calculates derived fields (salary_loss, overtime_pay)
    """
    if df is None:
        df = load_csv_data()

    # --- Drop duplicates ---
    df = df.drop_duplicates(subset=['worker_id', 'date'])

    # --- Convert date column ---
    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    df = df.dropna(subset=['date'])  # Remove rows with invalid dates

    # --- Extract time components ---
    df['month'] = df['date'].dt.month
    df['month_name'] = df['date'].dt.strftime('%b')
    df['year'] = df['date'].dt.year
    df['weekday'] = df['date'].dt.day_name()
    df['week_num'] = df['date'].dt.isocalendar().week.astype(int)
    df['quarter'] = df['date'].dt.quarter

    # --- Fill numeric NaN values ---
    df['working_hours'] = pd.to_numeric(df['working_hours'], errors='coerce').fillna(0)
    df['overtime_hours'] = pd.to_numeric(df['overtime_hours'], errors='coerce').fillna(0)
    df['late_minutes'] = pd.to_numeric(df['late_minutes'], errors='coerce').fillna(0)
    df['salary_per_day'] = pd.to_numeric(df['salary_per_day'], errors='coerce').fillna(600)
    df['age'] = pd.to_numeric(df['age'], errors='coerce').fillna(30).astype(int)

    # --- Fill text NaN values ---
    df['attendance_status'] = df['attendance_status'].fillna('Present')
    df['department'] = df['department'].fillna('Administration')
    df['shift_type'] = df['shift_type'].fillna('Morning')
    df['gender'] = df['gender'].fillna('Male')
    df['location'] = df['location'].fillna('Plant A')
    df['check_in_time'] = df['check_in_time'].fillna('')
    df['check_out_time'] = df['check_out_time'].fillna('')

    # --- Validate working hours ---
    df.loc[df['attendance_status'].isin(['Absent', 'Leave']), 'working_hours'] = 0
    df.loc[df['attendance_status'].isin(['Absent', 'Leave']), 'overtime_hours'] = 0

    # --- Derived financial columns ---
    df['salary_loss'] = np.where(
        df['attendance_status'].isin(['Absent', 'Leave']),
        df['salary_per_day'],
        np.where(df['attendance_status'] == 'Half Day', df['salary_per_day'] * 0.5, 0)
    )
    df['overtime_pay'] = df['overtime_hours'] * (df['salary_per_day'] / 8) * 1.5

    # --- Attendance flag columns ---
    df['is_present'] = df['attendance_status'].isin(['Present', 'Late']).astype(int)
    df['is_absent'] = df['attendance_status'].isin(['Absent', 'Leave']).astype(int)
    df['is_late'] = (df['attendance_status'] == 'Late').astype(int)

    # --- Productivity score (0-100) ---
    df['productivity_score'] = (
        (df['working_hours'] / 8).clip(0, 1) * 60 +
        (1 - (df['late_minutes'] / 90).clip(0, 1)) * 25 +
        (df['overtime_hours'].clip(0, 2) / 2) * 15
    ).round(1)
    df.loc[df['is_absent'] == 1, 'productivity_score'] = 0

    return df.reset_index(drop=True)


# ─── 3. ANALYZE ATTENDANCE ───────────────────────────────────────────────────

def analyze_attendance(df=None, filters=None):
    """
    Computes all KPI metrics and returns a comprehensive stats dictionary.
    `filters` is an optional dict: {department, shift_type, status, date_from, date_to, worker_id}
    """
    if df is None:
        df = preprocess_data()

    # Apply filters
    df = _apply_filters(df, filters or {})

    if df.empty:
        return _empty_stats()

    total_records = len(df)
    total_workers = df['worker_id'].nunique()
    present_records = df[df['attendance_status'].isin(['Present', 'Late'])]
    absent_records = df[df['attendance_status'].isin(['Absent', 'Leave'])]
    late_records = df[df['attendance_status'] == 'Late']
    half_day_records = df[df['attendance_status'] == 'Half Day']

    # Attendance rate
    attendance_rate = round((len(present_records) / total_records) * 100, 1) if total_records else 0

    # Averages
    avg_working_hours = round(df[df['working_hours'] > 0]['working_hours'].mean(), 2) if not df[df['working_hours'] > 0].empty else 0
    avg_overtime = round(df['overtime_hours'].mean(), 2)
    avg_late_minutes = round(df[df['late_minutes'] > 0]['late_minutes'].mean(), 1) if not df[df['late_minutes'] > 0].empty else 0

    # Financial
    total_salary_loss = round(df['salary_loss'].sum(), 2)
    total_overtime_pay = round(df['overtime_pay'].sum(), 2)

    # Department analysis
    dept_stats = df.groupby('department').agg(
        total=('worker_id', 'count'),
        present=('is_present', 'sum'),
        absent=('is_absent', 'sum'),
        late=('is_late', 'sum'),
        avg_hours=('working_hours', 'mean'),
        avg_overtime=('overtime_hours', 'mean'),
        salary_loss=('salary_loss', 'sum'),
    ).round(2).reset_index()
    dept_stats['attendance_pct'] = (dept_stats['present'] / dept_stats['total'] * 100).round(1)

    # Worker performance
    worker_stats = df.groupby(['worker_id', 'worker_name', 'department']).agg(
        total_days=('date', 'count'),
        present_days=('is_present', 'sum'),
        absent_days=('is_absent', 'sum'),
        late_days=('is_late', 'sum'),
        avg_hours=('working_hours', 'mean'),
        total_overtime=('overtime_hours', 'sum'),
        avg_late_min=('late_minutes', 'mean'),
        salary_loss=('salary_loss', 'sum'),
        productivity=('productivity_score', 'mean'),
    ).round(2).reset_index()
    worker_stats['attendance_pct'] = (worker_stats['present_days'] / worker_stats['total_days'] * 100).round(1)

    # Top/bottom workers
    top_punctual = worker_stats.nlargest(10, 'attendance_pct')[
        ['worker_id', 'worker_name', 'department', 'attendance_pct', 'present_days', 'total_days']
    ].to_dict('records')
    top_late = worker_stats.nlargest(10, 'late_days')[
        ['worker_id', 'worker_name', 'department', 'late_days', 'avg_late_min']
    ].to_dict('records')
    top_absent = worker_stats.nlargest(10, 'absent_days')[
        ['worker_id', 'worker_name', 'department', 'absent_days', 'attendance_pct']
    ].to_dict('records')

    # Monthly trend
    monthly = df.groupby(['year', 'month', 'month_name']).agg(
        total=('worker_id', 'count'),
        present=('is_present', 'sum'),
        absent=('is_absent', 'sum'),
        late=('is_late', 'sum'),
    ).reset_index().sort_values(['year', 'month'])
    monthly['attendance_pct'] = (monthly['present'] / monthly['total'] * 100).round(1)

    # Status distribution
    status_dist = df['attendance_status'].value_counts().reset_index()
    status_dist.columns = ['status', 'count']
    status_dist['percentage'] = (status_dist['count'] / total_records * 100).round(1)

    # Shift analysis
    shift_stats = df.groupby('shift_type').agg(
        total=('worker_id', 'count'),
        present=('is_present', 'sum'),
        avg_hours=('working_hours', 'mean'),
    ).round(2).reset_index()
    shift_stats['attendance_pct'] = (shift_stats['present'] / shift_stats['total'] * 100).round(1)

    # Location analysis
    location_stats = df.groupby('location').agg(
        total=('worker_id', 'count'),
        present=('is_present', 'sum'),
        absent=('is_absent', 'sum'),
    ).reset_index()
    location_stats['attendance_pct'] = (location_stats['present'] / location_stats['total'] * 100).round(1)

    # Weekday pattern
    weekday_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    weekday_stats = df.groupby('weekday').agg(
        total=('worker_id', 'count'),
        present=('is_present', 'sum'),
    ).reindex([w for w in weekday_order if w in df['weekday'].unique()]).reset_index()
    weekday_stats['attendance_pct'] = (weekday_stats['present'] / weekday_stats['total'] * 100).round(1)

    # Risk analysis — workers with attendance < 70%
    at_risk = worker_stats[worker_stats['attendance_pct'] < 70][
        ['worker_id', 'worker_name', 'department', 'attendance_pct', 'absent_days']
    ].sort_values('attendance_pct').to_dict('records')

    # Highest absenteeism department
    worst_dept = dept_stats.nlargest(1, 'absent')['department'].values[0] if not dept_stats.empty else 'N/A'

    return {
        'summary': {
            'total_records': total_records,
            'total_workers': total_workers,
            'present_count': len(present_records),
            'absent_count': len(absent_records),
            'late_count': len(late_records),
            'half_day_count': len(half_day_records),
            'attendance_rate': attendance_rate,
            'avg_working_hours': avg_working_hours,
            'avg_overtime': avg_overtime,
            'avg_late_minutes': avg_late_minutes,
            'total_salary_loss': total_salary_loss,
            'total_overtime_pay': total_overtime_pay,
            'worst_department': worst_dept,
        },
        'department_stats': dept_stats.to_dict('records'),
        'worker_stats': worker_stats.to_dict('records'),
        'monthly_trend': monthly.to_dict('records'),
        'status_distribution': status_dist.to_dict('records'),
        'shift_stats': shift_stats.to_dict('records'),
        'location_stats': location_stats.to_dict('records'),
        'weekday_stats': weekday_stats.to_dict('records'),
        'top_punctual': top_punctual,
        'top_late': top_late,
        'top_absent': top_absent,
        'at_risk_workers': at_risk,
    }


# ─── 4. GENERATE DASHBOARD DATA ──────────────────────────────────────────────

def generate_dashboard_data(filters=None):
    """
    Wrapper that preprocesses data, runs analysis, and returns chart-ready dicts.
    """
    df = preprocess_data()
    stats = analyze_attendance(df, filters)
    return stats


# ─── 5. GENERATE VISUALIZATIONS (Plotly JSON) ────────────────────────────────

def generate_visualizations(filters=None):
    """
    Generates all Plotly chart configurations as JSON-serializable dicts.
    Returns a dict of chart_name -> Plotly figure JSON string.
    """
    df = preprocess_data()
    df = _apply_filters(df, filters or {})

    charts = {}

    # Chart 1: Department-wise attendance bar chart
    dept = df.groupby('department')['is_present'].agg(['sum', 'count']).reset_index()
    dept.columns = ['department', 'present', 'total']
    dept['absent'] = dept['total'] - dept['present']
    charts['dept_bar'] = _make_chart({
        'type': 'bar',
        'labels': dept['department'].tolist(),
        'datasets': [
            {'label': 'Present', 'data': dept['present'].tolist(), 'backgroundColor': '#10b981'},
            {'label': 'Absent', 'data': dept['absent'].tolist(), 'backgroundColor': '#ef4444'},
        ]
    })

    # Chart 2: Monthly attendance line chart
    monthly = df.groupby(['month', 'month_name']).agg(
        present=('is_present', 'sum'),
        total=('worker_id', 'count')
    ).reset_index().sort_values('month')
    monthly['rate'] = (monthly['present'] / monthly['total'] * 100).round(1)
    charts['monthly_line'] = _make_chart({
        'type': 'line',
        'labels': monthly['month_name'].tolist(),
        'datasets': [
            {'label': 'Attendance Rate (%)', 'data': monthly['rate'].tolist(),
             'borderColor': '#6366f1', 'backgroundColor': 'rgba(99,102,241,0.1)', 'fill': True}
        ]
    })

    # Chart 3: Status pie chart
    status = df['attendance_status'].value_counts().reset_index()
    status.columns = ['status', 'count']
    charts['status_pie'] = _make_chart({
        'type': 'doughnut',
        'labels': status['status'].tolist(),
        'datasets': [{'data': status['count'].tolist(),
                       'backgroundColor': ['#10b981', '#ef4444', '#f59e0b', '#6366f1', '#8b5cf6']}]
    })

    # Chart 4: Working hours histogram
    wh = df[df['working_hours'] > 0]['working_hours']
    bins = list(range(0, 13))
    hist, edges = np.histogram(wh, bins=bins)
    charts['hours_hist'] = _make_chart({
        'type': 'bar',
        'labels': [f'{edges[i]}-{edges[i+1]}h' for i in range(len(edges)-1)],
        'datasets': [{'label': 'Workers', 'data': hist.tolist(),
                      'backgroundColor': '#6366f1'}]
    })

    # Chart 5: Shift donut
    shift = df.groupby('shift_type')['worker_id'].count().reset_index()
    charts['shift_donut'] = _make_chart({
        'type': 'doughnut',
        'labels': shift['shift_type'].tolist(),
        'datasets': [{'data': shift['worker_id'].tolist(),
                      'backgroundColor': ['#f59e0b', '#3b82f6', '#8b5cf6']}]
    })

    # Chart 6: Stacked bar - dept vs attendance status
    stacked = df.groupby(['department', 'attendance_status']).size().unstack(fill_value=0).reset_index()
    statuses = [c for c in ['Present', 'Late', 'Half Day', 'Absent', 'Leave'] if c in stacked.columns]
    colors_map = {'Present': '#10b981', 'Late': '#f59e0b', 'Half Day': '#6366f1',
                  'Absent': '#ef4444', 'Leave': '#8b5cf6'}
    charts['stacked_bar'] = _make_chart({
        'type': 'bar',
        'labels': stacked['department'].tolist(),
        'datasets': [
            {'label': s, 'data': stacked[s].tolist(), 'backgroundColor': colors_map.get(s, '#999')}
            for s in statuses
        ],
        'stacked': True
    })

    # Chart 7: Location attendance
    loc = df.groupby('location').agg(
        present=('is_present', 'sum'),
        total=('worker_id', 'count')
    ).reset_index()
    loc['pct'] = (loc['present'] / loc['total'] * 100).round(1)
    charts['location_bar'] = _make_chart({
        'type': 'bar',
        'labels': loc['location'].tolist(),
        'datasets': [{'label': 'Attendance %', 'data': loc['pct'].tolist(),
                      'backgroundColor': '#3b82f6'}]
    })

    # Chart 8: Top punctual workers
    wp = df.groupby(['worker_id', 'worker_name']).agg(
        present=('is_present', 'sum'),
        total=('worker_id', 'count')
    ).reset_index()
    wp['pct'] = (wp['present'] / wp['total'] * 100).round(1)
    top10 = wp.nlargest(10, 'pct')
    charts['top_workers'] = _make_chart({
        'type': 'bar',
        'labels': top10['worker_name'].tolist(),
        'datasets': [{'label': 'Attendance %', 'data': top10['pct'].tolist(),
                      'backgroundColor': '#10b981'}],
        'horizontal': True
    })

    # Chart 9: Salary loss by department
    sal = df.groupby('department')['salary_loss'].sum().reset_index()
    charts['salary_loss'] = _make_chart({
        'type': 'bar',
        'labels': sal['department'].tolist(),
        'datasets': [{'label': 'Salary Loss (₹)', 'data': sal['salary_loss'].round(0).tolist(),
                      'backgroundColor': '#ef4444'}]
    })

    # Chart 10: Overtime by department
    ot = df.groupby('department')['overtime_hours'].sum().reset_index()
    charts['overtime_bar'] = _make_chart({
        'type': 'bar',
        'labels': ot['department'].tolist(),
        'datasets': [{'label': 'Total Overtime Hours', 'data': ot['overtime_hours'].round(1).tolist(),
                      'backgroundColor': '#f59e0b'}]
    })

    # Chart 11: Gender distribution
    gen = df.groupby('gender')['worker_id'].nunique().reset_index()
    charts['gender_pie'] = _make_chart({
        'type': 'pie',
        'labels': gen['gender'].tolist(),
        'datasets': [{'data': gen['worker_id'].tolist(),
                      'backgroundColor': ['#6366f1', '#ec4899']}]
    })

    # Chart 12: Weekday attendance pattern
    wday_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    wday = df.groupby('weekday').agg(
        present=('is_present', 'sum'),
        total=('worker_id', 'count')
    ).reindex([w for w in wday_order if w in df['weekday'].unique()]).reset_index()
    wday['pct'] = (wday['present'] / wday['total'] * 100).round(1)
    charts['weekday_line'] = _make_chart({
        'type': 'line',
        'labels': wday['weekday'].tolist(),
        'datasets': [{'label': 'Attendance %', 'data': wday['pct'].tolist(),
                      'borderColor': '#10b981', 'backgroundColor': 'rgba(16,185,129,0.1)', 'fill': True}]
    })

    return charts


def _make_chart(data):
    """Serializes chart data to JSON string."""
    return json.dumps(data, default=str)


def _apply_filters(df, filters):
    """Applies dashboard filter parameters to the DataFrame."""
    if filters.get('department'):
        df = df[df['department'] == filters['department']]
    if filters.get('shift_type'):
        df = df[df['shift_type'] == filters['shift_type']]
    if filters.get('status'):
        df = df[df['attendance_status'] == filters['status']]
    if filters.get('location'):
        df = df[df['location'] == filters['location']]
    if filters.get('worker_id'):
        df = df[df['worker_id'] == filters['worker_id']]
    if filters.get('date_from'):
        try:
            df = df[df['date'] >= pd.to_datetime(filters['date_from'])]
        except Exception:
            pass
    if filters.get('date_to'):
        try:
            df = df[df['date'] <= pd.to_datetime(filters['date_to'])]
        except Exception:
            pass
    if filters.get('gender'):
        df = df[df['gender'] == filters['gender']]
    return df


def _empty_stats():
    return {
        'summary': {'total_records': 0, 'total_workers': 0, 'present_count': 0,
                    'absent_count': 0, 'late_count': 0, 'half_day_count': 0,
                    'attendance_rate': 0, 'avg_working_hours': 0, 'avg_overtime': 0,
                    'avg_late_minutes': 0, 'total_salary_loss': 0,
                    'total_overtime_pay': 0, 'worst_department': 'N/A'},
        'department_stats': [], 'worker_stats': [], 'monthly_trend': [],
        'status_distribution': [], 'shift_stats': [], 'location_stats': [],
        'weekday_stats': [], 'top_punctual': [], 'top_late': [],
        'top_absent': [], 'at_risk_workers': [],
    }


def get_filter_options():
    """Returns unique values for all filter dropdowns."""
    df = preprocess_data()
    return {
        'departments': sorted(df['department'].unique().tolist()),
        'shifts': sorted(df['shift_type'].unique().tolist()),
        'locations': sorted(df['location'].unique().tolist()),
        'statuses': sorted(df['attendance_status'].unique().tolist()),
        'genders': sorted(df['gender'].unique().tolist()),
        'workers': df[['worker_id', 'worker_name']].drop_duplicates()
                     .sort_values('worker_name').to_dict('records'),
    }


def predict_absenteeism(df=None):
    """
    Simple rule-based next-month absenteeism prediction.
    Workers with >15% absence rate are flagged as HIGH RISK.
    """
    if df is None:
        df = preprocess_data()

    worker_stats = df.groupby(['worker_id', 'worker_name', 'department']).agg(
        total=('date', 'count'),
        absent=('is_absent', 'sum'),
    ).reset_index()
    worker_stats['absence_rate'] = (worker_stats['absent'] / worker_stats['total'] * 100).round(1)

    def risk_level(rate):
        if rate >= 25:
            return 'HIGH'
        elif rate >= 15:
            return 'MEDIUM'
        else:
            return 'LOW'

    worker_stats['risk_level'] = worker_stats['absence_rate'].apply(risk_level)
    worker_stats['predicted_absent_days'] = (worker_stats['absence_rate'] / 100 * 22).round(1)

    return worker_stats.sort_values('absence_rate', ascending=False).to_dict('records')
