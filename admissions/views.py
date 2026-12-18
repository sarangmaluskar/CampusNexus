"""Admission application, public tracker, and admin approval/rejection views."""

from datetime import datetime, timezone
import random
from django.contrib import messages
from django.shortcuts import redirect, render
from pymongo.errors import PyMongoError

from accounts.auth import hash_password
from accounts.decorators import login_required_role
from academics.services import get_courses_map, get_departments_map
from database.mongo import get_collection, serialize_doc, to_object_id
from database.pagination import paginate_collection
from database.validators import (
    safe_regex_query,
    sanitize_text,
    validate_email,
    validate_float,
    validate_int,
    validate_phone,
)


def generate_unique_student_id(course_code: str = "STU") -> str:
    """Generate a guaranteed-unique student ID such as CN2026CS001."""
    year = datetime.now().year
    prefix = f"CN{year}{course_code[:3].upper()}"
    students_col = get_collection("students")
    count = students_col.count_documents({}) + 1
    while True:
        candidate = f"{prefix}{count:03d}"
        if not students_col.find_one({"student_id": candidate}):
            return candidate
        count += 1


def generate_application_number() -> str:
    year = datetime.now().year
    col = get_collection("admissions")
    while True:
        candidate = f"ADM-{year}-{random.randint(10000, 99999)}"
        if not col.find_one({"application_number": candidate}):
            return candidate


def apply_admission_view(request):
    """Public online admission application form."""
    try:
        courses = list(get_courses_map().values())
        departments = get_departments_map()
        for c in courses:
            dept = departments.get(c.get("department_id", ""))
            c["department_name"] = dept["name"] if dept else ""
    except PyMongoError:
        courses = []

    submitted_app = None
    if request.method == "POST":
        full_name = sanitize_text(request.POST.get("full_name"), 120)
        ok_email, email = validate_email(request.POST.get("email", ""))
        ok_phone, phone = validate_phone(request.POST.get("phone", ""))
        dob = sanitize_text(request.POST.get("dob"), 20)
        gender = sanitize_text(request.POST.get("gender", "Prefer not to say"), 30)
        address = sanitize_text(request.POST.get("address"), 300)
        guardian_name = sanitize_text(request.POST.get("guardian_name"), 120)
        guardian_phone = sanitize_text(request.POST.get("guardian_phone"), 24)
        course_id = to_object_id(request.POST.get("course_id"))
        prev_school = sanitize_text(request.POST.get("previous_school"), 160)
        prev_percentage = validate_float(request.POST.get("previous_percentage", 0), 0.0, 0.0, 100.0)
        statement = sanitize_text(request.POST.get("statement"), 800)

        try:
            course_doc = get_collection("courses").find_one({"_id": course_id}) if course_id else None
        except PyMongoError:
            course_doc = None
            messages.error(request, "Database unavailable. Please configure MONGODB_URI first.")
            return render(
                request,
                "site/admission_apply.html",
                {"courses": courses, "submitted_app": submitted_app},
            )

        if not full_name or not course_doc or not dob:
            messages.error(request, "Full name, date of birth, and target course are required.")
        elif not ok_email:
            messages.error(request, email)
        elif not ok_phone:
            messages.error(request, phone)
        else:
            app_no = generate_application_number()
            doc = {
                "application_number": app_no,
                "full_name": full_name,
                "email": email,
                "phone": phone,
                "dob": dob,
                "gender": gender,
                "address": address,
                "guardian_name": guardian_name,
                "guardian_phone": guardian_phone,
                "course_id": course_id,
                "department_id": course_doc["department_id"],
                "course_name": course_doc["name"],
                "previous_school": prev_school,
                "previous_percentage": prev_percentage,
                "statement": statement,
                "status": "pending",
                "remarks": "",
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
            }
            get_collection("admissions").insert_one(doc)
            submitted_app = serialize_doc(doc)
            messages.success(
                request,
                f"Application submitted successfully! Your tracking ID is {app_no}.",
            )

    return render(
        request,
        "site/admission_apply.html",
        {"courses": courses, "submitted_app": submitted_app},
    )


def track_admission_view(request):
    """Public admission status tracker by application number and email."""
    app_no = sanitize_text(request.GET.get("application_number", ""), 40).upper()
    email = sanitize_text(request.GET.get("email", ""), 120).lower()
    application = None
    searched = False

    if app_no and email:
        searched = True
        try:
            doc = get_collection("admissions").find_one(
                {"application_number": app_no, "email": email}
            )
            application = serialize_doc(doc)
        except PyMongoError:
            messages.error(request, "Database unavailable. Please configure MONGODB_URI first.")

    return render(
        request,
        "site/admission_track.html",
        {
            "application": application,
            "searched": searched,
            "app_no": app_no,
            "email": email,
        },
    )


@login_required_role("admin")
def manage_admissions_view(request):
    """Admin review, approval (auto-enrolls student), and rejection of applications."""
    col = get_collection("admissions")

    if request.method == "POST":
        action = sanitize_text(request.POST.get("action"), 20)
        aid = to_object_id(request.POST.get("application_id"))
        remarks = sanitize_text(request.POST.get("remarks"), 300)
        app_doc = col.find_one({"_id": aid}) if aid else None

        if not app_doc:
            messages.error(request, "Application not found.")
            return redirect("manage_admissions")

        if action == "approve":
            if app_doc.get("status") == "approved":
                messages.info(request, "Application is already approved.")
                return redirect("manage_admissions")

            users_col = get_collection("users")
            students_col = get_collection("students")
            course_doc = get_collection("courses").find_one({"_id": app_doc["course_id"]})
            course_code = course_doc["code"] if course_doc else "GEN"

            existing_user = users_col.find_one({"email": app_doc["email"]})
            if existing_user:
                user_id = existing_user["_id"]
            else:
                base_username = app_doc["email"].split("@")[0][:20]
                username = base_username
                suffix = 1
                while users_col.find_one({"username": username}):
                    username = f"{base_username}{suffix}"
                    suffix += 1
                user_id = users_col.insert_one(
                    {
                        "username": username,
                        "email": app_doc["email"],
                        "full_name": app_doc["full_name"],
                        "role": "student",
                        "password_hash": hash_password("Student@123"),
                        "permissions": [],
                        "is_active": True,
                        "avatar_url": "",
                        "created_at": datetime.now(timezone.utc),
                        "updated_at": datetime.now(timezone.utc),
                    }
                ).inserted_id

            student_id = generate_unique_student_id(course_code)
            if not students_col.find_one({"user_id": user_id}):
                stu_oid = students_col.insert_one(
                    {
                        "student_id": student_id,
                        "user_id": user_id,
                        "full_name": app_doc["full_name"],
                        "email": app_doc["email"],
                        "phone": app_doc.get("phone", ""),
                        "dob": app_doc.get("dob", ""),
                        "gender": app_doc.get("gender", ""),
                        "address": app_doc.get("address", ""),
                        "guardian_name": app_doc.get("guardian_name", ""),
                        "guardian_phone": app_doc.get("guardian_phone", ""),
                        "department_id": app_doc["department_id"],
                        "course_id": app_doc["course_id"],
                        "semester": 1,
                        "batch_year": datetime.now().year,
                        "enrollment_status": "active",
                        "avatar_url": "",
                        "created_at": datetime.now(timezone.utc),
                    }
                ).inserted_id

                # Generate Semester 1 tuition invoice automatically
                tuition = int(course_doc.get("tuition_fee", 125000)) if course_doc else 125000
                inv_no = f"INV-{datetime.now().year}-{student_id}"
                get_collection("fees").insert_one(
                    {
                        "invoice_number": inv_no,
                        "student_id": stu_oid,
                        "student_code": student_id,
                        "title": "Semester 1 Tuition & Registration Fee",
                        "semester": 1,
                        "amount": tuition,
                        "paid_amount": 0,
                        "due_date": f"{datetime.now().year}-08-31",
                        "status": "pending",
                        "created_at": datetime.now(timezone.utc),
                    }
                )

            col.update_one(
                {"_id": aid},
                {
                    "$set": {
                        "status": "approved",
                        "remarks": remarks or f"Approved & enrolled as {student_id}",
                        "generated_student_id": student_id,
                        "reviewed_by": request.mongo_user.full_name,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            messages.success(
                request,
                f"Application approved! Student {student_id} created (default password: Student@123).",
            )
        elif action == "reject":
            col.update_one(
                {"_id": aid},
                {
                    "$set": {
                        "status": "rejected",
                        "remarks": remarks or "Application did not meet current criteria.",
                        "reviewed_by": request.mongo_user.full_name,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            messages.info(request, "Application rejected.")
        elif action == "delete":
            col.delete_one({"_id": aid})
            messages.success(request, "Application deleted.")
        return redirect("manage_admissions")

    q = sanitize_text(request.GET.get("q", ""), 100)
    status_filter = sanitize_text(request.GET.get("status", ""), 20)
    page = validate_int(request.GET.get("page", 1), 1, 1)

    query = {}
    if status_filter in ("pending", "approved", "rejected"):
        query["status"] = status_filter
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [
            {"full_name": rx},
            {"application_number": rx},
            {"email": rx},
            {"course_name": rx},
        ]

    pagination = paginate_collection(col, query, sort=[("created_at", -1)], page=page, per_page=12)
    return render(
        request,
        "admissions/manage_admissions.html",
        {"pagination": pagination, "q": q, "status_filter": status_filter},
    )
