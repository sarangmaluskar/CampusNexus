# CampusNexus – Smart College Management System

A full-stack, production-style College ERP & Public Portal built with **Python Django**, **PyMongo**, **MongoDB**, **Bootstrap 5**, **Chart.js**, and **ReportLab**.

All persistent application data—including users, sessions (custom PyMongo session engine), academic records, attendance, results, fees, payments, library transactions, admissions, and notifications—is stored in **MongoDB (`campusnexus_db`)** with zero SQL/SQLite fallback.

---

## Key Features

- **Public College Website**: Hero landing page, About, Departments, Courses, Faculty Directory, Admissions Info, Online Admission Application, Application Status Tracker, Campus Gallery, Events & Announcements, Contact Us form (persisted in MongoDB), and role-specific Login pages.
- **Admin Portal**: Real-time analytics dashboard with 8 dynamic Chart.js visualizations, Student & Faculty CRUD, Department/Course/Subject management, Admission approval workflow (auto-generates unique Student ID, login account, and Semester 1 fee invoice), Attendance, Examinations & Results, Fee invoicing & payment receipt generation, Library catalog & circulation, Timetable builder, Announcements & Events, Leave review, User & permission management, Global Search, and PDF/CSV Report Exports.
- **Student Portal**: Personal dashboard with live attendance/GPA/fee KPIs, Digital Student ID Card (printable), Subject-wise attendance & low-attendance alerts (<75%), Examination results, interactive SGPA & CGPA calculator with configurable grading rules, PDF Report Card download, Class Timetable, Assignment upload/submission, Study Material downloads, Fee status & PDF receipts, Library records & overdue alerts, Leave application, Notification Center, and Change Password.
- **Faculty Portal**: Dashboard, Assigned classes & student rosters, Mark/update attendance, Upload exam marks with automatic grading, Create assignments & grade student submissions, Upload study materials, Student performance analytics (Chart.js), Timetable management, Leave request approval, and Class announcements.
- **Security**: `bcrypt` password hashing, CSRF protection, custom MongoDB TTL session store, login rate limiting, role-based access control (HTML + REST API), NoSQL injection sanitization, escaped regex queries, and validated file uploads.

---

## Tech Stack

- **Backend**: Python, Django 5, PyMongo
- **Database**: MongoDB (`campusnexus_db` with 24 collections & unique/TTL/performance indexes)
- **Frontend**: HTML5, CSS3, JavaScript, Bootstrap 5, Font Awesome, Chart.js
- **PDF Generation**: ReportLab

---

## Demo Login Credentials

| Role | Email | Password | Portal URL |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@campusnexus.edu` | `Admin@123` | `/accounts/login/admin/` |
| **Faculty** | `faculty@campusnexus.edu` | `Faculty@123` | `/accounts/login/faculty/` |
| **Student** | `student@campusnexus.edu` | `Student@123` | `/accounts/login/student/` |

---

## Windows Local Setup Instructions

### 1. Prerequisites
- Python 3.11+ (tested on Python 3.15)
- MongoDB Community Server (running locally on `mongodb://localhost:27017/`) or a MongoDB Atlas cluster

To install MongoDB Community Server on Windows via `winget`:
```powershell
winget install --id MongoDB.Server --source winget
```

### 2. Clone & Create Virtual Environment
```powershell
git clone <your-repo-url> CampusNexus
cd CampusNexus
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and update `DJANGO_SECRET_KEY` and `MONGODB_URI`:
```powershell
Copy-Item .env.example .env
```

- **Local MongoDB**:
  ```env
  MONGODB_URI=mongodb://localhost:27017/
  MONGODB_DB_NAME=campusnexus_db
  ```
- **MongoDB Atlas**:
  ```env
  MONGODB_URI=mongodb+srv://<username>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
  MONGODB_DB_NAME=campusnexus_db
  ```

### 4. Seed the MongoDB Database
```powershell
.\venv\Scripts\python.exe seed.py
```

### 5. Run the Development Server
```powershell
.\venv\Scripts\python.exe manage.py runserver
```
Open `http://127.0.0.1:8000/` in your browser.

---

## Running Automated Tests

Run the Django test suite (uses an isolated `campusnexus_test_db` or `mongomock` when `USE_MONGOMOCK=1`):
```powershell
.\venv\Scripts\python.exe manage.py test tests
```

---

## GitHub Deployment Notes

1. Never commit `.env` or uploaded `media/` files (already excluded in `.gitignore`).
2. Set `DJANGO_DEBUG=False`, configure a strong `DJANGO_SECRET_KEY`, set `DJANGO_ALLOWED_HOSTS` to your domain, and enable `SESSION_COOKIE_SECURE=True` & `CSRF_COOKIE_SECURE=True` behind HTTPS.
3. Run `python manage.py collectstatic --noinput` before launching with Gunicorn/Waitress + WhiteNoise.
