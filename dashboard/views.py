"""Public website views, Admin Portal dashboard, reports export, global search, and custom error handlers."""

from datetime import datetime, timezone
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from pymongo.errors import PyMongoError

from accounts.decorators import login_required_role
from academics.services import enrich_courses, get_departments_map
from dashboard.services import (
    build_csv_bytes,
    build_pdf_report_bytes,
    compute_admin_analytics,
    get_report_dataset,
)
from database.mongo import get_collection, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import safe_regex_query, sanitize_text, validate_email, validate_int


# -------------------- Public Website Views --------------------

def home_view(request):
    """Public college landing page powered by live MongoDB data."""
    db_error = False
    try:
        departments = serialize_list(list(get_collection("departments").find().sort("name", 1).limit(6)))
        courses = enrich_courses(serialize_list(list(get_collection("courses").find().sort("name", 1).limit(6))))
        events = serialize_list(list(get_collection("events").find().sort("event_date", 1).limit(4)))
        announcements = serialize_list(
            list(get_collection("announcements").find({"is_public": True}).sort("created_at", -1).limit(4))
        )
        stats = {
            "students": get_collection("students").count_documents({}),
            "faculty": get_collection("faculty").count_documents({}),
            "departments": get_collection("departments").count_documents({}),
            "courses": get_collection("courses").count_documents({}),
        }
    except PyMongoError:
        db_error = True
        departments, courses, events, announcements = [], [], [], []
        stats = {"students": 0, "faculty": 0, "departments": 0, "courses": 0}

    return render(
        request,
        "site/home.html",
        {
            "departments": departments,
            "courses": courses,
            "events": events,
            "announcements": announcements,
            "stats": stats,
            "db_error": db_error,
        },
    )


def about_view(request):
    try:
        stats = {
            "students": get_collection("students").count_documents({}),
            "faculty": get_collection("faculty").count_documents({}),
            "departments": get_collection("departments").count_documents({}),
            "courses": get_collection("courses").count_documents({}),
        }
    except PyMongoError:
        stats = {"students": 0, "faculty": 0, "departments": 0, "courses": 0}
    return render(request, "site/about.html", {"stats": stats})


def public_departments_view(request):
    try:
        departments = serialize_list(list(get_collection("departments").find().sort("name", 1)))
        courses = serialize_list(list(get_collection("courses").find()))
        for d in departments:
            d["course_count"] = sum(1 for c in courses if c.get("department_id") == d["id"])
    except PyMongoError:
        departments = []
    return render(request, "site/departments.html", {"departments": departments})


def public_courses_view(request):
    dept_filter = sanitize_text(request.GET.get("department_id", ""), 40)
    q = sanitize_text(request.GET.get("q", ""), 100)
    query = {}
    if dept_filter and to_object_id(dept_filter):
        query["department_id"] = to_object_id(dept_filter)
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"name": rx}, {"code": rx}, {"description": rx}]
    try:
        courses = enrich_courses(serialize_list(list(get_collection("courses").find(query).sort("name", 1))))
        departments = list(get_departments_map().values())
    except PyMongoError:
        courses, departments = [], []
    return render(
        request,
        "site/courses.html",
        {
            "courses": courses,
            "departments": departments,
            "dept_filter": dept_filter,
            "q": q,
        },
    )


def public_faculty_view(request):
    dept_filter = sanitize_text(request.GET.get("department_id", ""), 40)
    query = {}
    if dept_filter and to_object_id(dept_filter):
        query["department_id"] = to_object_id(dept_filter)
    try:
        faculty_list = serialize_list(list(get_collection("faculty").find(query).sort("full_name", 1)))
        dept_map = get_departments_map()
        for f in faculty_list:
            d = dept_map.get(f.get("department_id", ""), {})
            f["department_name"] = d.get("name", "-")
        departments = list(dept_map.values())
    except PyMongoError:
        faculty_list, departments = [], []
    return render(
        request,
        "site/faculty.html",
        {
            "faculty_list": faculty_list,
            "departments": departments,
            "dept_filter": dept_filter,
        },
    )


def admissions_info_view(request):
    try:
        courses = enrich_courses(serialize_list(list(get_collection("courses").find().sort("name", 1))))
    except PyMongoError:
        courses = []
    return render(request, "site/admissions_info.html", {"courses": courses})


def gallery_view(request):
    gallery_items = [
        {
            "title": "Main Academic Innovation Block",
            "category": "Campus",
            "image": "/static/images/campus-main.svg",
            "caption": "Smart lecture halls and collaborative learning studios.",
        },
        {
            "title": "AI & Robotics Research Center",
            "category": "Labs",
            "image": "/static/images/campus-lab.svg",
            "caption": "High-performance GPU workstations and IoT prototyping bays.",
        },
        {
            "title": "Central Digital Library",
            "category": "Library",
            "image": "/static/images/campus-library.svg",
            "caption": "24/7 digital archive, quiet reading pods, and 45,000+ volumes.",
        },
        {
            "title": "Grand Convocation Auditorium",
            "category": "Events",
            "image": "/static/images/campus-auditorium.svg",
            "caption": "1,200-seat amphitheater hosting annual tech summits & hackathons.",
        },
    ]
    return render(request, "site/gallery.html", {"gallery_items": gallery_items})


def public_events_view(request):
    try:
        events = serialize_list(list(get_collection("events").find().sort("event_date", 1)))
        announcements = serialize_list(
            list(get_collection("announcements").find({"is_public": True}).sort("created_at", -1).limit(12))
        )
    except PyMongoError:
        events, announcements = [], []
    return render(
        request,
        "site/events.html",
        {"events": events, "announcements": announcements},
    )


def contact_view(request):
    if request.method == "POST":
        name = sanitize_text(request.POST.get("name"), 120)
        ok_email, email = validate_email(request.POST.get("email", ""))
        subject = sanitize_text(request.POST.get("subject"), 160)
        message_text = sanitize_text(request.POST.get("message"), 2000)

        if not name or not subject or not message_text:
            messages.error(request, "Name, subject, and message are required.")
        elif not ok_email:
            messages.error(request, email)
        else:
            try:
                get_collection("contact_messages").insert_one(
                    {
                        "name": name,
                        "email": email,
                        "subject": subject,
                        "message": message_text,
                        "status": "unread",
                        "created_at": datetime.now(timezone.utc),
                    }
                )
                messages.success(request, "Thank you! Your inquiry has been received and stored.")
                return redirect("contact")
            except PyMongoError:
                messages.error(request, "Database unavailable. Please configure MONGODB_URI first.")

    return render(request, "site/contact.html")


# -------------------- Admin Portal Views --------------------

@login_required_role("admin")
def admin_dashboard_view(request):
    analytics = compute_admin_analytics()
    recent_admissions = serialize_list(
        list(get_collection("admissions").find().sort("created_at", -1).limit(5))
    )
    recent_announcements = serialize_list(
        list(get_collection("announcements").find().sort("created_at", -1).limit(5))
    )
    return render(
        request,
        "dashboard/admin_dashboard.html",
        {
            "analytics": analytics,
            "recent_admissions": recent_admissions,
            "recent_announcements": recent_announcements,
        },
    )


@login_required_role("admin", "faculty")
def reports_center_view(request):
    if not request.mongo_user.has_permission("export_reports") and request.mongo_user.role != "admin":
        return render(request, "errors/403.html", status=403)
    return render(request, "dashboard/reports.html")


@login_required_role("admin", "faculty")
def export_report_view(request, report_type, fmt):
    if not request.mongo_user.has_permission("export_reports") and request.mongo_user.role != "admin":
        return render(request, "errors/403.html", status=403)

    if report_type not in ("students", "attendance", "fees", "admissions", "results", "library"):
        report_type = "students"

    title, headers, rows = get_report_dataset(report_type)
    if fmt == "csv":
        data = build_csv_bytes(headers, rows)
        resp = HttpResponse(data, content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="campusnexus_{report_type}.csv"'
        return resp
    elif fmt == "pdf":
        data = build_pdf_report_bytes(title, headers, rows)
        resp = HttpResponse(data, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="campusnexus_{report_type}.pdf"'
        return resp
    return redirect("reports_center")


@login_required_role("admin")
def contact_messages_view(request):
    col = get_collection("contact_messages")
    if request.method == "POST":
        mid = to_object_id(request.POST.get("message_id"))
        action = sanitize_text(request.POST.get("action"), 20)
        if mid and action == "mark_read":
            col.update_one({"_id": mid}, {"$set": {"status": "read"}})
            messages.success(request, "Message marked as read.")
        elif mid and action == "delete":
            col.delete_one({"_id": mid})
            messages.success(request, "Message deleted.")
        return redirect("contact_messages")

    page = validate_int(request.GET.get("page", 1), 1, 1)
    pagination = paginate_collection(col, {}, sort=[("created_at", -1)], page=page, per_page=15)
    return render(request, "dashboard/contact_messages.html", {"pagination": pagination})


@login_required_role("admin", "faculty", "student")
def global_search_view(request):
    q = sanitize_text(request.GET.get("q", ""), 100)
    results = {
        "courses": [],
        "books": [],
        "announcements": [],
        "events": [],
        "students": [],
        "faculty": [],
    }
    if q:
        rx = safe_regex_query(q)
        results["courses"] = serialize_list(
            list(get_collection("courses").find({"$or": [{"name": rx}, {"code": rx}]}).limit(8))
        )
        results["books"] = serialize_list(
            list(get_collection("books").find({"$or": [{"title": rx}, {"author": rx}, {"isbn": rx}]}).limit(8))
        )
        results["announcements"] = serialize_list(
            list(get_collection("announcements").find({"$or": [{"title": rx}, {"content": rx}]}).limit(8))
        )
        results["events"] = serialize_list(
            list(get_collection("events").find({"$or": [{"title": rx}, {"venue": rx}]}).limit(8))
        )
        if request.mongo_user.role in ("admin", "faculty"):
            results["students"] = serialize_list(
                list(get_collection("students").find({"$or": [{"full_name": rx}, {"student_id": rx}]}).limit(8))
            )
            results["faculty"] = serialize_list(
                list(get_collection("faculty").find({"$or": [{"full_name": rx}, {"employee_id": rx}]}).limit(8))
            )

    return render(request, "dashboard/global_search.html", {"q": q, "results": results})


# -------------------- Error Pages --------------------

def error_400(request, exception=None):
    return render(request, "errors/400.html", status=400)


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)
