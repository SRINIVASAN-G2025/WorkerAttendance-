"""
URL Configuration for attendance_app
"""
from django.urls import path
from . import views

urlpatterns = [
    # ── Authentication ──────────────────────────────────────────────────
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register_user_view, name='register'),
    path('users/', views.manage_users_view, name='manage_users'),

    # ── Dashboard ───────────────────────────────────────────────────────
    path('dashboard/', views.dashboard_view, name='dashboard'),

    # ── Workers ─────────────────────────────────────────────────────────
    path('workers/', views.workers_view, name='workers'),
    path('workers/add/', views.add_worker_view, name='add_worker'),
    path('workers/<str:worker_id>/', views.worker_detail_view, name='worker_detail'),

    # ── Attendance ──────────────────────────────────────────────────────
    path('attendance/', views.attendance_view, name='attendance'),
    path('attendance/mark/', views.mark_attendance_view, name='mark_attendance'),

    # ── Supervisor ──────────────────────────────────────────────────────
    path('supervisor/', views.supervisor_view, name='supervisor'),

    # ── Analytics ───────────────────────────────────────────────────────
    path('analytics/', views.analytics_view, name='analytics'),

    # ── API Endpoints ───────────────────────────────────────────────────
    path('api/dashboard-summary/', views.api_dashboard_summary, name='api_dashboard_summary'),
    path('api/attendance-trends/', views.api_attendance_trends, name='api_attendance_trends'),
    path('api/department-analysis/', views.api_department_analysis, name='api_department_analysis'),
    path('api/worker-performance/', views.api_worker_performance, name='api_worker_performance'),
    path('api/filter-attendance/', views.api_filter_attendance, name='api_filter_attendance'),
    path('api/charts/', views.api_charts, name='api_charts'),
    path('api/predictions/', views.api_predictions, name='api_predictions'),

    # ── Export / Reports ────────────────────────────────────────────────
    path('export/pdf/', views.export_pdf_report, name='export_pdf'),
    path('export/csv/', views.export_csv_report, name='export_csv'),
]
