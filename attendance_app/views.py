"""
views.py — All Django View Functions

Organized sections:
  1. Authentication views (login, logout, register)
  2. Dashboard view
  3. Worker management views
  4. Attendance management views
  5. Supervisor views
  6. Analytics views
  7. API JSON endpoints
  8. Report generation endpoints
"""

import json
import csv
from datetime import datetime, date
from functools import wraps

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt

from .utils import (
    preprocess_data, analyze_attendance, generate_dashboard_data,
    generate_visualizations, get_filter_options, predict_absenteeism
)
from .analytics import (
    get_correlation_data, get_scatter_data, get_boxplot_data,
    generate_pdf_report, generate_csv_report
)
from .mongo_client import get_collection


# ─── HELPERS ─────────────────────────────────────────────────────────────────

def role_required(*roles):
    """Decorator to restrict views to specific roles."""
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            if request.user.role not in roles and not request.user.is_superuser:
                messages.error(request, "Access denied. Insufficient permissions.")
                return redirect('dashboard')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def _get_filters_from_request(request):
    """Extract filter params from GET request."""
    return {k: v for k, v in {
        'department': request.GET.get('department', ''),
        'shift_type': request.GET.get('shift_type', ''),
        'status': request.GET.get('status', ''),
        'location': request.GET.get('location', ''),
        'worker_id': request.GET.get('worker_id', ''),
        'date_from': request.GET.get('date_from', ''),
        'date_to': request.GET.get('date_to', ''),
        'gender': request.GET.get('gender', ''),
    }.items() if v}


# ─── 1. AUTHENTICATION VIEWS ─────────────────────────────────────────────────

def login_view(request):
    """Login page for all roles (admin, supervisor, worker)."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}!")
            return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password.")

    return render(request, 'login.html')


@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('login')


@login_required
@role_required('admin')
def register_user_view(request):
    """Admin can register new users (supervisors/workers)."""
    if request.method == 'POST':
        from .models import CustomUser
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        email = request.POST.get('email', '').strip()
        role = request.POST.get('role', 'worker')
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        department = request.POST.get('department', '').strip()

        if CustomUser.objects.filter(username=username).exists():
            messages.error(request, "Username already exists.")
        else:
            user = CustomUser.objects.create_user(
                username=username, password=password, email=email,
                role=role, first_name=first_name, last_name=last_name,
                department=department
            )
            messages.success(request, f"User '{username}' created as {role}.")
            return redirect('manage_users')

    filter_options = get_filter_options()
    return render(request, 'register.html', {'departments': filter_options['departments']})


@login_required
@role_required('admin')
def manage_users_view(request):
    from .models import CustomUser
    users = CustomUser.objects.all().order_by('role', 'username')
    return render(request, 'manage_users.html', {'users': users})


# ─── 2. DASHBOARD VIEW ───────────────────────────────────────────────────────

@login_required
def dashboard_view(request):
    """Main analytics dashboard with summary cards and charts."""
    filters = _get_filters_from_request(request)
    filter_options = get_filter_options()
    stats = generate_dashboard_data(filters)
    charts = generate_visualizations(filters)

    context = {
        'stats': stats,
        'summary': stats['summary'],
        'charts': charts,
        'filter_options': filter_options,
        'active_filters': filters,
        'page_title': 'Dashboard',
        'dept_stats': stats['department_stats'],
        'monthly_trend': stats['monthly_trend'],
        'top_punctual': stats['top_punctual'],
        'top_late': stats['top_late'],
        'at_risk': stats['at_risk_workers'],
    }
    return render(request, 'dashboard.html', context)


# ─── 3. WORKER VIEWS ─────────────────────────────────────────────────────────

@login_required
def workers_view(request):
    """Lists all workers with search/filter support."""
    col = get_collection('workers')
    query = {}
    search = request.GET.get('search', '').strip()
    dept_filter = request.GET.get('department', '').strip()

    workers_list = list(col.find(query))

    # Filter in Python if using mock
    if search:
        search_lower = search.lower()
        workers_list = [w for w in workers_list if
                        search_lower in w.get('worker_name', '').lower() or
                        search_lower in w.get('worker_id', '').lower() or
                        search_lower in w.get('job_role', '').lower()]
    if dept_filter:
        workers_list = [w for w in workers_list if w.get('department') == dept_filter]

    # If MongoDB is empty, load from CSV
    if not workers_list:
        df = preprocess_data()
        worker_df = df[['worker_id', 'worker_name', 'age', 'gender', 'department',
                         'job_role', 'location', 'supervisor_name', 'salary_per_day']].drop_duplicates('worker_id')
        if search:
            mask = (worker_df['worker_name'].str.contains(search, case=False) |
                    worker_df['worker_id'].str.contains(search, case=False) |
                    worker_df['job_role'].str.contains(search, case=False))
            worker_df = worker_df[mask]
        if dept_filter:
            worker_df = worker_df[worker_df['department'] == dept_filter]
        workers_list = worker_df.to_dict('records')

    filter_options = get_filter_options()
    return render(request, 'workers.html', {
        'workers': workers_list,
        'departments': filter_options['departments'],
        'search': search,
        'dept_filter': dept_filter,
        'total_count': len(workers_list),
        'page_title': 'Workers',
    })


@login_required
def worker_detail_view(request, worker_id):
    """Individual worker profile with their attendance history."""
    df = preprocess_data()
    worker_df = df[df['worker_id'] == worker_id]

    if worker_df.empty:
        messages.error(request, f"Worker {worker_id} not found.")
        return redirect('workers')

    worker_info = worker_df.iloc[0]
    attendance_records = worker_df.sort_values('date', ascending=False).head(30).to_dict('records')
    for rec in attendance_records:
        if hasattr(rec.get('date'), 'strftime'):
            rec['date'] = rec['date'].strftime('%Y-%m-%d')

    # Worker stats
    total = len(worker_df)
    present = worker_df['is_present'].sum()
    absent = worker_df['is_absent'].sum()
    late = worker_df['is_late'].sum()
    att_pct = round(present / total * 100, 1) if total else 0
    avg_hours = round(worker_df[worker_df['working_hours'] > 0]['working_hours'].mean(), 2) if not worker_df[worker_df['working_hours'] > 0].empty else 0

    # Monthly chart for this worker
    monthly = worker_df.groupby(['month', 'month_name']).agg(
        present=('is_present', 'sum'),
        total=('worker_id', 'count'),
    ).reset_index().sort_values('month')
    monthly['rate'] = (monthly['present'] / monthly['total'] * 100).round(1)
    worker_monthly_chart = json.dumps({
        'type': 'line',
        'labels': monthly['month_name'].tolist(),
        'datasets': [{'label': 'Attendance %', 'data': monthly['rate'].tolist(),
                      'borderColor': '#6366f1', 'fill': False}]
    })

    return render(request, 'worker_detail.html', {
        'worker': {
            'worker_id': worker_info['worker_id'],
            'worker_name': worker_info['worker_name'],
            'age': worker_info['age'],
            'gender': worker_info['gender'],
            'department': worker_info['department'],
            'job_role': worker_info['job_role'],
            'location': worker_info['location'],
            'supervisor_name': worker_info['supervisor_name'],
            'salary_per_day': worker_info['salary_per_day'],
        },
        'stats': {
            'total': total, 'present': present, 'absent': absent,
            'late': late, 'att_pct': att_pct, 'avg_hours': avg_hours,
            'total_overtime': round(worker_df['overtime_hours'].sum(), 1),
            'salary_loss': round(worker_df['salary_loss'].sum(), 2),
        },
        'attendance_records': attendance_records,
        'worker_monthly_chart': worker_monthly_chart,
        'page_title': f"Worker: {worker_info['worker_name']}",
    })


@login_required
@role_required('admin', 'supervisor')
def add_worker_view(request):
    """Add a new worker to MongoDB."""
    if request.method == 'POST':
        col = get_collection('workers')
        worker_data = {
            'worker_id': request.POST.get('worker_id', '').strip(),
            'worker_name': request.POST.get('worker_name', '').strip(),
            'age': int(request.POST.get('age', 25)),
            'gender': request.POST.get('gender', 'Male'),
            'department': request.POST.get('department', ''),
            'job_role': request.POST.get('job_role', ''),
            'location': request.POST.get('location', ''),
            'supervisor_name': request.POST.get('supervisor_name', ''),
            'salary_per_day': float(request.POST.get('salary_per_day', 600)),
            'created_at': datetime.now().isoformat(),
        }
        existing = col.find_one({'worker_id': worker_data['worker_id']})
        if existing:
            messages.error(request, f"Worker ID {worker_data['worker_id']} already exists.")
        else:
            col.insert_one(worker_data)
            messages.success(request, f"Worker {worker_data['worker_name']} added successfully.")
            return redirect('workers')

    filter_options = get_filter_options()
    return render(request, 'add_worker.html', {
        'departments': filter_options['departments'],
        'locations': filter_options['locations'],
        'page_title': 'Add Worker',
    })


# ─── 4. ATTENDANCE VIEWS ─────────────────────────────────────────────────────

@login_required
def attendance_view(request):
    """View and filter attendance records."""
    df = preprocess_data()
    filters = _get_filters_from_request(request)
    from .utils import _apply_filters
    df = _apply_filters(df, filters)
    df_sorted = df.sort_values('date', ascending=False).head(100)

    records = df_sorted.to_dict('records')
    for rec in records:
        if hasattr(rec.get('date'), 'strftime'):
            rec['date'] = rec['date'].strftime('%Y-%m-%d')

    filter_options = get_filter_options()
    return render(request, 'attendance.html', {
        'records': records,
        'filter_options': filter_options,
        'active_filters': filters,
        'total_count': len(df),
        'page_title': 'Attendance Records',
    })


@login_required
@role_required('admin', 'supervisor')
def mark_attendance_view(request):
    """Mark/record attendance for a worker."""
    if request.method == 'POST':
        col = get_collection('attendance')
        worker_id = request.POST.get('worker_id', '').strip()
        att_date = request.POST.get('date', date.today().isoformat())
        status = request.POST.get('attendance_status', 'Present')
        check_in = request.POST.get('check_in_time', '')
        check_out = request.POST.get('check_out_time', '')
        shift = request.POST.get('shift_type', 'Morning')
        late_minutes = int(request.POST.get('late_minutes', 0))
        working_hours = float(request.POST.get('working_hours', 0))
        overtime_hours = max(0, working_hours - 8)

        # Load worker info from CSV
        df = preprocess_data()
        worker_row = df[df['worker_id'] == worker_id]
        worker_name = worker_row.iloc[0]['worker_name'] if not worker_row.empty else 'Unknown'
        department = worker_row.iloc[0]['department'] if not worker_row.empty else ''

        record = {
            'worker_id': worker_id,
            'worker_name': worker_name,
            'department': department,
            'date': att_date,
            'shift_type': shift,
            'check_in_time': check_in,
            'check_out_time': check_out,
            'attendance_status': status,
            'late_minutes': late_minutes,
            'working_hours': working_hours,
            'overtime_hours': overtime_hours,
            'marked_by': request.user.username,
            'created_at': datetime.now().isoformat(),
        }
        col.update_one({'worker_id': worker_id, 'date': att_date}, {'$set': record}, upsert=True)
        messages.success(request, f"Attendance marked for {worker_name} on {att_date}.")
        return redirect('attendance')

    filter_options = get_filter_options()
    return render(request, 'mark_attendance.html', {
        'filter_options': filter_options,
        'today': date.today().isoformat(),
        'page_title': 'Mark Attendance',
    })


# ─── 5. SUPERVISOR VIEWS ─────────────────────────────────────────────────────

@login_required
@role_required('admin', 'supervisor')
def supervisor_view(request):
    """Supervisor dashboard: assigned workers + attendance monitoring."""
    df = preprocess_data()
    supervisor_filter = {}
    if request.user.role == 'supervisor':
        supervisor_name = request.user.get_full_name()
        df = df[df['supervisor_name'].str.contains(supervisor_name, case=False, na=False)]

    dept = request.GET.get('department', '').strip()
    if dept:
        df = df[df['department'] == dept]

    worker_stats = df.groupby(['worker_id', 'worker_name', 'department']).agg(
        total=('date', 'count'),
        present=('is_present', 'sum'),
        absent=('is_absent', 'sum'),
        late=('is_late', 'sum'),
        avg_hours=('working_hours', 'mean'),
    ).reset_index()
    worker_stats['att_pct'] = (worker_stats['present'] / worker_stats['total'] * 100).round(1)
    worker_stats = worker_stats.sort_values('att_pct').to_dict('records')

    # Today's attendance from MongoDB
    today = date.today().isoformat()
    today_col = get_collection('attendance')
    today_records = list(today_col.find({'date': today}))

    filter_options = get_filter_options()
    return render(request, 'supervisor.html', {
        'worker_stats': worker_stats,
        'today_records': today_records,
        'departments': filter_options['departments'],
        'dept_filter': dept,
        'late_workers': [w for w in worker_stats if w['late'] > 0],
        'absent_workers': [w for w in worker_stats if w['att_pct'] < 70],
        'page_title': 'Supervisor Panel',
    })


# ─── 6. ANALYTICS VIEW ───────────────────────────────────────────────────────

@login_required
def analytics_view(request):
    """Advanced analytics page with all interactive charts."""
    filters = _get_filters_from_request(request)
    filter_options = get_filter_options()
    stats = analyze_attendance(filters=filters)
    charts = generate_visualizations(filters)
    corr_data = get_correlation_data(filters)
    scatter_data = get_scatter_data(filters)
    boxplot_data = get_boxplot_data(filters)
    predictions = predict_absenteeism()

    return render(request, 'analytics.html', {
        'stats': stats,
        'summary': stats['summary'],
        'charts': charts,
        'filter_options': filter_options,
        'active_filters': filters,
        'corr_data': json.dumps(corr_data),
        'scatter_data': json.dumps(scatter_data),
        'boxplot_data': json.dumps(boxplot_data),
        'predictions': predictions[:15],
        'page_title': 'Analytics',
        'at_risk': stats['at_risk_workers'],
    })


# ─── 7. API JSON ENDPOINTS ───────────────────────────────────────────────────

@login_required
def api_dashboard_summary(request):
    """GET /api/dashboard-summary/ — Returns summary KPIs as JSON."""
    filters = _get_filters_from_request(request)
    stats = generate_dashboard_data(filters)
    return JsonResponse({'success': True, 'data': stats['summary']})


@login_required
def api_attendance_trends(request):
    """GET /api/attendance-trends/ — Monthly trend data."""
    filters = _get_filters_from_request(request)
    stats = generate_dashboard_data(filters)
    return JsonResponse({'success': True, 'data': stats['monthly_trend']})


@login_required
def api_department_analysis(request):
    """GET /api/department-analysis/ — Department-wise stats."""
    filters = _get_filters_from_request(request)
    stats = generate_dashboard_data(filters)
    return JsonResponse({'success': True, 'data': stats['department_stats']})


@login_required
def api_worker_performance(request):
    """GET /api/worker-performance/ — Worker-level performance stats."""
    filters = _get_filters_from_request(request)
    stats = generate_dashboard_data(filters)
    return JsonResponse({'success': True, 'data': stats['worker_stats'][:50]})


@login_required
def api_filter_attendance(request):
    """GET /api/filter-attendance/ — Returns filtered chart data."""
    filters = _get_filters_from_request(request)
    stats = generate_dashboard_data(filters)
    charts = generate_visualizations(filters)
    return JsonResponse({
        'success': True,
        'summary': stats['summary'],
        'charts': charts,
        'department_stats': stats['department_stats'],
        'monthly_trend': stats['monthly_trend'],
    })


@login_required
def api_charts(request):
    """GET /api/charts/ — All chart data JSON."""
    filters = _get_filters_from_request(request)
    charts = generate_visualizations(filters)
    extra = {
        'correlation': get_correlation_data(filters),
        'scatter': get_scatter_data(filters),
        'boxplot': get_boxplot_data(filters),
    }
    return JsonResponse({'success': True, 'charts': charts, 'extra': extra})


@login_required
def api_predictions(request):
    """GET /api/predictions/ — Absenteeism predictions."""
    predictions = predict_absenteeism()
    return JsonResponse({'success': True, 'data': predictions})


# ─── 8. REPORT GENERATION ────────────────────────────────────────────────────

@login_required
def export_pdf_report(request):
    """GET /export/pdf/ — Downloads a PDF attendance report."""
    filters = _get_filters_from_request(request)
    try:
        buffer = generate_pdf_report(filters)
        response = HttpResponse(buffer.read(), content_type='application/pdf')
        filename = f"attendance_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response
    except Exception as e:
        messages.error(request, f"PDF generation failed: {str(e)}")
        return redirect('analytics')


@login_required
def export_csv_report(request):
    """GET /export/csv/ — Downloads a CSV attendance report."""
    filters = _get_filters_from_request(request)
    csv_content = generate_csv_report(filters)
    response = HttpResponse(csv_content, content_type='text/csv')
    filename = f"attendance_report_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
