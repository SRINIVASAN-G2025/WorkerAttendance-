# Worker Attendance System — Setup Guide

## Tech Stack
- Python 3.10+ | Django 4.2 | MongoDB (pymongo) | Pandas | NumPy | Chart.js

## Quick Start

### 1. Install Python Dependencies
```bash
pip install Django==4.2.7 pymongo==4.6.1 pandas numpy matplotlib seaborn plotly reportlab scikit-learn
```

### 2. (Optional) Start MongoDB
```bash
# If MongoDB is installed locally:
mongod --dbpath /data/db

# The system works WITHOUT MongoDB (uses in-memory mock automatically)
```

### 3. Apply Migrations
```bash
cd worker_attendance_system
python manage.py makemigrations attendance_app
python manage.py migrate
```

### 4. Create Demo Users (Already done if running fresh)
```bash
python manage.py shell -c "
from attendance_app.models import CustomUser
CustomUser.objects.create_superuser('admin', 'admin@example.com', 'admin123').role == 'admin'
"
```

### 5. Run the Server
```bash
python manage.py runserver 8000
```

Open: **http://localhost:8000**

---

## Demo Login Credentials
| Role       | Username   | Password   |
|------------|------------|------------|
| Admin      | admin      | admin123   |
| Supervisor | supervisor | super123   |
| Worker     | worker     | work123    |

---

## Project Structure
```
worker_attendance_system/
├── manage.py
├── requirements.txt
├── worker_attendance_data.csv          ← 1711 records (auto-generated)
│
├── attendance_project/
│   ├── settings.py                     ← Django configuration
│   └── urls.py                         ← Root URL routing
│
├── attendance_app/
│   ├── models.py                       ← CustomUser model (roles)
│   ├── views.py                        ← All view functions
│   ├── urls.py                         ← App URL patterns
│   ├── utils.py                        ← CSV loading, preprocessing, analysis
│   ├── analytics.py                    ← Reports, heatmap, PDF/CSV export
│   └── mongo_client.py                 ← MongoDB connection + mock fallback
│
├── templates/
│   ├── base.html                       ← Master layout + sidebar
│   ├── login.html                      ← Login page
│   ├── dashboard.html                  ← Main dashboard + 8 charts
│   ├── analytics.html                  ← Advanced analytics + 12 charts
│   ├── workers.html                    ← Worker grid with search
│   ├── worker_detail.html              ← Individual worker profile
│   ├── attendance.html                 ← Attendance table with filters
│   ├── mark_attendance.html            ← Mark attendance form
│   ├── supervisor.html                 ← Supervisor panel
│   ├── add_worker.html                 ← Add new worker form
│   ├── register.html                   ← Register user form
│   └── manage_users.html               ← User management table
│
├── static/
│   ├── css/style.css                   ← Complete dark theme CSS
│   └── js/dashboard.js                 ← Chart.js helpers + AJAX
│
└── reports/                            ← Generated PDF/CSV reports saved here
```

---

## API Endpoints
| Endpoint | Description |
|----------|-------------|
| `GET /api/dashboard-summary/` | Summary KPIs as JSON |
| `GET /api/attendance-trends/` | Monthly trend data |
| `GET /api/department-analysis/` | Department-wise stats |
| `GET /api/worker-performance/` | Worker performance data |
| `GET /api/filter-attendance/` | Filtered data + chart JSON |
| `GET /api/charts/` | All 12 chart configs |
| `GET /api/predictions/` | Absenteeism risk predictions |
| `GET /export/csv/` | Download CSV report |
| `GET /export/pdf/` | Download PDF report |

All endpoints support query filters: `department`, `shift_type`, `status`,
`location`, `worker_id`, `date_from`, `date_to`, `gender`

---

## Key Features Implemented
- ✅ 1711 records in worker_attendance_data.csv (no upload needed)
- ✅ Authentication with 3 roles: Admin, Supervisor, Worker
- ✅ Dashboard with 8 interactive Chart.js charts
- ✅ Analytics page with 12 charts + heatmap + scatter
- ✅ Attendance filtering by 6 dimensions (dept, shift, status, location, date, worker)
- ✅ Worker profiles with attendance history
- ✅ Supervisor panel with at-risk worker detection
- ✅ Absenteeism risk prediction (rule-based ML)
- ✅ PDF report export (ReportLab)
- ✅ CSV report export
- ✅ MongoDB integration with in-memory fallback
- ✅ Salary loss calculation + overtime pay estimation
- ✅ Responsive dark theme UI (Syne + DM Sans fonts)
- ✅ REST API endpoints for all data
