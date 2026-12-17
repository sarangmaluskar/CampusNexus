"""Student portal views (dashboard, profile, digital ID card, assignments) and Admin Student CRUD."""

from datetime import date, datetime, timezone
from pathlib import Path
from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from pymongo.errors import DuplicateKeyError

from accounts.auth import hash_password
from accounts.decorators import login_required_role
from academics.services import (
    get_courses_map,
    get_departments_map,
    get_student_by_user,
    get_subjects_map,
)
from admissions.views import generate_unique_student_id
from attendance.services import calculate_student_attendance
from database.mongo import get_collection, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import (
    safe_regex_query,
    sanitize_text,
    save_uploaded_file,
    validate_email,
    validate_int,
    validate_phone,
)
from examinations.services import calculate_sgpa_cgpa


@login_required_role("student")
def student_dashboard_view(request):
    """Student personal dashboard with live MongoDB metrics and alerts."""
    stu = get_student_by_user(request.mongo_user.object_id)
    if not stu:
        messages.error(request, "Student academic profile not found.")
        return redirect("logout")

    stu_oid = to_object_id(stu["id"])
    course_map = get_courses_map()
    dept_map = get_departments_map()
    course = course_map.get(stu.get("course_id", ""), {})
    dept = dept_map.get(stu.get("department_id", ""), {})

    # Attendance stats
    att_summary = calculate_student_attendance(stu_oid)

    # Academic performance (CGPA)
    results = serialize_list(list(get_collection("results").find({"student_id": stu_oid})))
    grade_summary = calculate_sgpa_cgpa(results)

    # Fees summary
    fees = list(get_collection("fees").find({"student_id": stu_oid}))
    pending_fee_balance = sum(
        max(0.0, float(f.get("amount", 0)) - float(f.get("paid_amount", 0))) for f in fees
    )

    # Pending assignments
    course_oid = to_object_id(stu.get("course_id"))
    semester = int(stu.get("semester", 1))
    assignments = serialize_list(
        list(
            get_collection("assignments")
            .find({"course_id": course_oid, "semester": semester})
            .sort("due_date", 1)
        )
    )
    submitted_ids = {
        str(s["assignment_id"])
        for s in get_collection("submissions").find({"student_id": stu_oid})
    }
    subj_map = get_subjects_map()
    pending_assignments = []
    for a in assignments:
        a["is_submitted"] = a["id"] in submitted_ids
        s = subj_map.get(a.get("subject_id", ""))
        a["subject_name"] = f"{s['code']} - {s['name']}" if s else "-"
        if not a["is_submitted"]:
            pending_assignments.append(a)

    # Library overdue alerts
    today_iso = date.today().isoformat()
    borrowed = serialize_list(
        list(
            get_collection("library_transactions").find(
                {"user_id": request.mongo_user.object_id, "status": "issued"}
            )
        )
    )
    overdue_books = [b for b in borrowed if b.get("due_date", "9999-99-99") < today_iso]

    # Announcements
    announcements = serialize_list(
        list(
            get_collection("announcements")
            .find({"target_role": {"$in": ["all", "student"]}})
            .sort("created_at", -1)
            .limit(4)
        )
    )

    return render(
        request,
        "students/dashboard.html",
        {
            "student": stu,
            "course": course,
            "department": dept,
            "att_summary": att_summary,
            "grade_summary": grade_summary,
            "pending_fee_balance": round(pending_fee_balance, 2),
            "pending_assignments": pending_assignments[:5],
            "pending_assignments_count": len(pending_assignments),
            "borrowed_count": len(borrowed),
            "overdue_books": overdue_books,
            "announcements": announcements,
        },
    )


@login_required_role("student")
def student_profile_view(request):
    """View and update personal contact details and profile picture."""
    stu = get_student_by_user(request.mongo_user.object_id)
    if not stu:
        return redirect("student_dashboard")

    if request.method == "POST":
        ok_phone, phone = validate_phone(request.POST.get("phone", ""))
        address = sanitize_text(request.POST.get("address", ""), 300)
        guardian_name = sanitize_text(request.POST.get("guardian_name", ""), 120)
        guardian_phone = sanitize_text(request.POST.get("guardian_phone", ""), 24)
        if not ok_phone:
            messages.error(request, phone)
        else:
            get_collection("students").update_one(
                {"_id": to_object_id(stu["id"])},
                {
                    "$set": {
                        "phone": phone,
                        "address": address,
                        "guardian_name": guardian_name,
                        "guardian_phone": guardian_phone,
                        "updated_at": datetime.now(timezone.utc),
                    }
                },
            )
            messages.success(request, "Profile updated successfully.")
            return redirect("student_profile")

    course = get_courses_map().get(stu.get("course_id", ""), {})
    dept = get_departments_map().get(stu.get("department_id", ""), {})
    return render(
        request,
        "students/profile.html",
        {"student": stu, "course": course, "department": dept},
    )


@login_required_role("student")
def student_id_card_view(request):
    """Digital Student ID Card view."""
    stu = get_student_by_user(request.mongo_user.object_id)
    if not stu:
        return redirect("student_dashboard")
    course = get_courses_map().get(stu.get("course_id", ""), {})
    dept = get_departments_map().get(stu.get("department_id", ""), {})
    return render(
        request,
        "students/id_card.html",
        {"student": stu, "course": course, "department": dept},
    )


@login_required_role("student")
def student_assignments_view(request):
    """List assignments for the student's course/semester and handle submission uploads."""
    stu = get_student_by_user(request.mongo_user.object_id)
    if not stu:
        return redirect("student_dashboard")

    stu_oid = to_object_id(stu["id"])
    sub_col = get_collection("submissions")

    if request.method == "POST":
        assign_oid = to_object_id(request.POST.get("assignment_id"))
        assign_doc = get_collection("assignments").find_one({"_id": assign_oid}) if assign_oid else None
        if not assign_doc:
            messages.error(request, "Assignment not found.")
            return redirect("student_assignments")

        if str(assign_doc.get("course_id")) != stu.get("course_id"):
            messages.error(request, "You cannot submit to an assignment outside your course.")
            return redirect("student_assignments")

        notes = sanitize_text(request.POST.get("notes", ""), 1000)
        file_obj = request.FILES.get("file")
        file_path = ""
        original_name = ""
        if file_obj:
            ok, res = save_uploaded_file(file_obj, "assignments", image_only=False)
            if not ok:
                messages.error(request, res)
                return redirect("student_assignments")
            file_path = res
            original_name = sanitize_text(file_obj.name, 160)

        now = datetime.now(timezone.utc)
        today_iso = date.today().isoformat()
        is_late = today_iso > str(assign_doc.get("due_date", "9999-99-99"))

        existing = sub_col.find_one({"assignment_id": assign_oid, "student_id": stu_oid})
        update_data = {
            "assignment_id": assign_oid,
            "student_id": stu_oid,
            "student_code": stu["student_id"],
            "student_name": stu["full_name"],
            "notes": notes,
            "is_late": is_late,
            "status": "submitted",
            "submitted_at": now,
        }
        if file_path:
            update_data["file_path"] = file_path
            update_data["original_filename"] = original_name

        if existing:
            sub_col.update_one({"_id": existing["_id"]}, {"$set": update_data})
            messages.success(request, "Assignment submission updated.")
        else:
            if not file_path and not notes:
                messages.error(request, "Please attach a file or enter submission notes.")
                return redirect("student_assignments")
            update_data["marks_awarded"] = None
            update_data["feedback"] = ""
            sub_col.insert_one(update_data)
            messages.success(request, "Assignment submitted successfully.")
        return redirect("student_assignments")

    assignments = serialize_list(
        list(
            get_collection("assignments")
            .find(
                {
                    "course_id": to_object_id(stu.get("course_id")),
                    "semester": int(stu.get("semester", 1)),
                }
            )
            .sort("due_date", 1)
        )
    )
    submissions = {
        str(s["assignment_id"]): s
        for s in serialize_list(list(sub_col.find({"student_id": stu_oid})))
    }
    subj_map = get_subjects_map()
    today_iso = date.today().isoformat()

    for a in assignments:
        su = subj_map.get(a.get("subject_id", ""), {})
        a["subject_name"] = f"{su['code']} - {su['name']}" if su else "-"
        a["submission"] = submissions.get(a["id"])
        a["is_overdue"] = (not a["submission"]) and (a.get("due_date", "9999-99-99") < today_iso)

    return render(
        request,
        "students/assignments.html",
        {"student": stu, "assignments": assignments},
    )


@login_required_role("admin")
def manage_students_view(request):
    """Admin CRUD management for students."""
    stu_col = get_collection("students")
    users_col = get_collection("users")

    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            sid = to_object_id(request.POST.get("student_id"))
            stu_doc = stu_col.find_one({"_id": sid}) if sid else None
            if stu_doc:
                stu_col.delete_one({"_id": sid})
                if stu_doc.get("user_id"):
                    users_col.delete_one({"_id": stu_doc["user_id"]})
                messages.success(request, "Student record and login removed.")
        elif action in ("create", "update"):
            full_name = sanitize_text(request.POST.get("full_name"), 120)
            ok_email, email = validate_email(request.POST.get("email", ""))
            ok_phone, phone = validate_phone(request.POST.get("phone", ""))
            course_oid = to_object_id(request.POST.get("course_id"))
            semester = validate_int(request.POST.get("semester", 1), 1, 1, 12)
            batch_year = validate_int(request.POST.get("batch_year", datetime.now().year), datetime.now().year, 2000, 2035)
            gender = sanitize_text(request.POST.get("gender", "Male"), 20)
            dob = sanitize_text(request.POST.get("dob", "2004-01-01"), 20)
            address = sanitize_text(request.POST.get("address", ""), 300)
            status = sanitize_text(request.POST.get("enrollment_status", "active"), 20)

            course_doc = get_collection("courses").find_one({"_id": course_oid}) if course_oid else None
            if not full_name or not course_doc:
                messages.error(request, "Full name and valid course are required.")
            elif not ok_email:
                messages.error(request, email)
            elif not ok_phone:
                messages.error(request, phone)
            else:
                if action == "create":
                    if users_col.find_one({"email": email}):
                        messages.error(request, "A user with this email already exists.")
                        return redirect("manage_students")
                    username = email.split("@")[0][:24]
                    base = username
                    n = 1
                    while users_col.find_one({"username": username}):
                        username = f"{base}{n}"
                        n += 1
                    password = request.POST.get("password") or "Student@123"
                    user_id = users_col.insert_one(
                        {
                            "username": username,
                            "email": email,
                            "full_name": full_name,
                            "role": "student",
                            "password_hash": hash_password(password),
                            "permissions": [],
                            "is_active": True,
                            "avatar_url": "",
                            "created_at": datetime.now(timezone.utc),
                            "updated_at": datetime.now(timezone.utc),
                        }
                    ).inserted_id
                    student_code = generate_unique_student_id(course_doc["code"])
                    stu_col.insert_one(
                        {
                            "student_id": student_code,
                            "user_id": user_id,
                            "full_name": full_name,
                            "email": email,
                            "phone": phone,
                            "dob": dob,
                            "gender": gender,
                            "address": address,
                            "department_id": course_doc["department_id"],
                            "course_id": course_oid,
                            "semester": semester,
                            "batch_year": batch_year,
                            "enrollment_status": status if status in ("active", "inactive", "graduated") else "active",
                            "avatar_url": "",
                            "created_at": datetime.now(timezone.utc),
                        }
                    )
                    messages.success(request, f"Student {student_code} created (password: {password}).")
                else:
                    sid = to_object_id(request.POST.get("record_id"))
                    stu_doc = stu_col.find_one({"_id": sid}) if sid else None
                    if stu_doc:
                        stu_col.update_one(
                            {"_id": sid},
                            {
                                "$set": {
                                    "full_name": full_name,
                                    "email": email,
                                    "phone": phone,
                                    "dob": dob,
                                    "gender": gender,
                                    "address": address,
                                    "department_id": course_doc["department_id"],
                                    "course_id": course_oid,
                                    "semester": semester,
                                    "batch_year": batch_year,
                                    "enrollment_status": status if status in ("active", "inactive", "graduated") else "active",
                                    "updated_at": datetime.now(timezone.utc),
                                }
                            },
                        )
                        users_col.update_one(
                            {"_id": stu_doc["user_id"]},
                            {"$set": {"full_name": full_name, "email": email}},
                        )
                        messages.success(request, "Student details updated.")
        return redirect("manage_students")

    q = sanitize_text(request.GET.get("q", ""), 100)
    course_filter = sanitize_text(request.GET.get("course_id", ""), 40)
    sem_filter = sanitize_text(request.GET.get("semester", ""), 10)
    page = validate_int(request.GET.get("page", 1), 1, 1)

    query = {}
    if course_filter and to_object_id(course_filter):
        query["course_id"] = to_object_id(course_filter)
    if sem_filter:
        query["semester"] = validate_int(sem_filter, 1, 1, 12)
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"full_name": rx}, {"student_id": rx}, {"email": rx}]

    pagination = paginate_collection(stu_col, query, sort=[("student_id", 1)], page=page, per_page=12)
    course_map = get_courses_map()
    dept_map = get_departments_map()
    for s in pagination["items"]:
        c = course_map.get(s.get("course_id", ""), {})
        d = dept_map.get(s.get("department_id", ""), {})
        s["course_name"] = c.get("name", "-")
        s["course_code"] = c.get("code", "-")
        s["department_name"] = d.get("name", "-")

    return render(
        request,
        "students/manage_students.html",
        {
            "pagination": pagination,
            "courses": list(course_map.values()),
            "q": q,
            "course_filter": course_filter,
            "sem_filter": sem_filter,
        },
    )
