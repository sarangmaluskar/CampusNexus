"""Faculty portal views and Admin Faculty CRUD management."""

from datetime import datetime, timezone
from pathlib import Path
from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render

from accounts.auth import create_notification, hash_password
from accounts.decorators import login_required_role
from academics.services import (
    enrich_subjects,
    get_courses_map,
    get_departments_map,
    get_faculty_by_user,
    get_subjects_map,
)
from database.mongo import get_collection, serialize_doc, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import (
    safe_regex_query,
    sanitize_text,
    validate_email,
    validate_float,
    validate_int,
    validate_phone,
)


@login_required_role("faculty")
def faculty_dashboard_view(request):
    """Faculty dashboard showing assigned classes, pending reviews, leave requests, and quick metrics."""
    fac = get_faculty_by_user(request.mongo_user.object_id)
    if not fac:
        messages.error(request, "Faculty profile not linked.")
        return redirect("logout")

    fac_oid = to_object_id(fac["id"])
    dept = get_departments_map().get(fac.get("department_id", ""), {})
    assigned_subjects = enrich_subjects(
        serialize_list(list(get_collection("subjects").find({"faculty_id": fac_oid}).sort("code", 1)))
    )

    # Count unique students in assigned (course_id, semester) pairs
    class_pairs = {(to_object_id(s["course_id"]), int(s["semester"])) for s in assigned_subjects}
    student_count = 0
    if class_pairs:
        or_filters = [{"course_id": cid, "semester": sem} for cid, sem in class_pairs if cid]
        if or_filters:
            student_count = get_collection("students").count_documents(
                {"$or": or_filters, "enrollment_status": "active"}
            )

    assignments = serialize_list(
        list(get_collection("assignments").find({"faculty_id": fac_oid}).sort("due_date", 1))
    )
    assign_oids = [to_object_id(a["id"]) for a in assignments]
    ungraded_submissions = 0
    if assign_oids:
        ungraded_submissions = get_collection("submissions").count_documents(
            {"assignment_id": {"$in": assign_oids}, "marks_awarded": None}
        )

    pending_leaves = get_collection("leave_requests").count_documents(
        {
            "role": "student",
            "status": "pending",
            "department_id": to_object_id(fac.get("department_id")),
        }
    )

    announcements = serialize_list(
        list(
            get_collection("announcements")
            .find({"target_role": {"$in": ["all", "faculty"]}})
            .sort("created_at", -1)
            .limit(4)
        )
    )

    return render(
        request,
        "faculty/dashboard.html",
        {
            "faculty": fac,
            "department": dept,
            "assigned_subjects": assigned_subjects,
            "student_count": student_count,
            "assignments_count": len(assignments),
            "ungraded_submissions": ungraded_submissions,
            "pending_leaves": pending_leaves,
            "announcements": announcements,
        },
    )


@login_required_role("faculty")
def faculty_classes_view(request):
    """Assigned classes, subjects, and student directory for those classes."""
    fac = get_faculty_by_user(request.mongo_user.object_id)
    if not fac:
        return redirect("faculty_dashboard")

    fac_oid = to_object_id(fac["id"])
    assigned_subjects = enrich_subjects(
        serialize_list(list(get_collection("subjects").find({"faculty_id": fac_oid}).sort("code", 1)))
    )

    selected_subject_id = sanitize_text(request.GET.get("subject_id", ""), 40)
    if not selected_subject_id and assigned_subjects:
        selected_subject_id = assigned_subjects[0]["id"]

    students = []
    selected_subject = None
    for s in assigned_subjects:
        if s["id"] == selected_subject_id:
            selected_subject = s
            break

    if selected_subject:
        q = sanitize_text(request.GET.get("q", ""), 100)
        stu_query = {
            "course_id": to_object_id(selected_subject["course_id"]),
            "semester": int(selected_subject["semester"]),
            "enrollment_status": "active",
        }
        if q:
            rx = safe_regex_query(q)
            stu_query["$or"] = [{"full_name": rx}, {"student_id": rx}, {"email": rx}]
        students = serialize_list(list(get_collection("students").find(stu_query).sort("student_id", 1)))

    return render(
        request,
        "faculty/classes.html",
        {
            "assigned_subjects": assigned_subjects,
            "selected_subject": selected_subject,
            "students": students,
            "q": request.GET.get("q", ""),
        },
    )


@login_required_role("faculty")
def faculty_assignments_view(request):
    """Create assignments and review/grade student submissions."""
    fac = get_faculty_by_user(request.mongo_user.object_id)
    if not fac:
        return redirect("faculty_dashboard")

    fac_oid = to_object_id(fac["id"])
    assign_col = get_collection("assignments")

    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            aid = to_object_id(request.POST.get("assignment_id"))
            if aid:
                assign_col.delete_one({"_id": aid, "faculty_id": fac_oid})
                messages.success(request, "Assignment deleted.")
        else:
            title = sanitize_text(request.POST.get("title"), 150)
            description = sanitize_text(request.POST.get("description"), 1500)
            subject_oid = to_object_id(request.POST.get("subject_id"))
            due_date = sanitize_text(request.POST.get("due_date"), 20)
            max_marks = validate_int(request.POST.get("max_marks", 20), 20, 5, 200)
            subj = get_collection("subjects").find_one({"_id": subject_oid, "faculty_id": fac_oid}) if subject_oid else None

            if not title or not subj or not due_date:
                messages.error(request, "Title, assigned subject, and due date are required.")
            else:
                assign_col.insert_one(
                    {
                        "title": title,
                        "description": description,
                        "subject_id": subject_oid,
                        "course_id": subj["course_id"],
                        "semester": subj["semester"],
                        "faculty_id": fac_oid,
                        "due_date": due_date,
                        "max_marks": max_marks,
                        "created_at": datetime.now(timezone.utc),
                    }
                )
                # Notify enrolled students
                for stu in get_collection("students").find(
                    {"course_id": subj["course_id"], "semester": subj["semester"], "enrollment_status": "active"}
                ):
                    create_notification(
                        stu["user_id"],
                        f"New Assignment: {subj['code']}",
                        f"{title} (Due: {due_date})",
                        category="assignment",
                        link="/student/assignments/",
                    )
                messages.success(request, f"Assignment '{title}' published.")
        return redirect("faculty_assignments")

    assigned_subjects = enrich_subjects(
        serialize_list(list(get_collection("subjects").find({"faculty_id": fac_oid}).sort("code", 1)))
    )
    assignments = serialize_list(list(assign_col.find({"faculty_id": fac_oid}).sort("due_date", -1)))
    subj_map = get_subjects_map()
    sub_col = get_collection("submissions")
    for a in assignments:
        su = subj_map.get(a.get("subject_id", ""), {})
        a["subject_name"] = f"{su['code']} - {su['name']}" if su else "-"
        a["submission_count"] = sub_col.count_documents({"assignment_id": to_object_id(a["id"])})

    return render(
        request,
        "faculty/assignments.html",
        {"assigned_subjects": assigned_subjects, "assignments": assignments},
    )


@login_required_role("faculty")
def review_submissions_view(request, assignment_id):
    """Review and grade student submissions for an assignment."""
    fac = get_faculty_by_user(request.mongo_user.object_id)
    aid = to_object_id(assignment_id)
    assign_doc = (
        get_collection("assignments").find_one({"_id": aid, "faculty_id": to_object_id(fac["id"])})
        if (fac and aid)
        else None
    )
    if not assign_doc:
        messages.error(request, "Assignment not found or access denied.")
        return redirect("faculty_assignments")

    sub_col = get_collection("submissions")
    if request.method == "POST":
        sub_oid = to_object_id(request.POST.get("submission_id"))
        max_m = float(assign_doc.get("max_marks", 20))
        marks = validate_float(request.POST.get("marks_awarded", 0), 0.0, 0.0, max_m)
        feedback = sanitize_text(request.POST.get("feedback", ""), 400)
        sub_doc = sub_col.find_one({"_id": sub_oid, "assignment_id": aid}) if sub_oid else None
        if sub_doc:
            sub_col.update_one(
                {"_id": sub_oid},
                {
                    "$set": {
                        "marks_awarded": marks,
                        "feedback": feedback,
                        "status": "graded",
                        "graded_at": datetime.now(timezone.utc),
                    }
                },
            )
            stu = get_collection("students").find_one({"_id": sub_doc["student_id"]})
            if stu:
                create_notification(
                    stu["user_id"],
                    f"Assignment Graded: {assign_doc['title']}",
                    f"Score: {marks}/{int(max_m)}.",
                    category="assignment",
                    link="/student/assignments/",
                )
            messages.success(request, "Submission graded.")
        return redirect("review_submissions", assignment_id=assignment_id)

    submissions = serialize_list(list(sub_col.find({"assignment_id": aid}).sort("submitted_at", -1)))
    return render(
        request,
        "faculty/review_submissions.html",
        {"assignment": serialize_doc(assign_doc), "submissions": submissions},
    )


@login_required_role("faculty", "student", "admin")
def download_submission_view(request, submission_id):
    oid = to_object_id(submission_id)
    doc = get_collection("submissions").find_one({"_id": oid}) if oid else None
    if not doc or not doc.get("file_path"):
        raise Http404("Submission file not found.")
    if request.mongo_user.role == "student":
        stu = get_collection("students").find_one({"user_id": request.mongo_user.object_id})
        if not stu or doc["student_id"] != stu["_id"]:
            raise Http404("Access denied.")
    abs_path = (Path(settings.MEDIA_ROOT) / doc["file_path"]).resolve()
    media_root = Path(settings.MEDIA_ROOT).resolve()
    if not str(abs_path).startswith(str(media_root)) or not abs_path.exists():
        raise Http404("File missing.")
    return FileResponse(open(abs_path, "rb"), as_attachment=True, filename=doc.get("original_filename") or abs_path.name)


@login_required_role("faculty")
def faculty_analytics_view(request):
    """Student performance analytics for faculty's assigned subjects."""
    fac = get_faculty_by_user(request.mongo_user.object_id)
    if not fac:
        return redirect("faculty_dashboard")

    fac_oid = to_object_id(fac["id"])
    assigned_subjects = enrich_subjects(
        serialize_list(list(get_collection("subjects").find({"faculty_id": fac_oid}).sort("code", 1)))
    )
    subj_oids = [to_object_id(s["id"]) for s in assigned_subjects]

    subject_stats = []
    for s in assigned_subjects:
        soid = to_object_id(s["id"])
        res_list = list(get_collection("results").find({"subject_id": soid}))
        att_list = list(get_collection("attendance").find({"subject_id": soid}))

        avg_pct = round(sum(r.get("percentage", 0) for r in res_list) / len(res_list), 1) if res_list else 0.0
        pass_cnt = sum(1 for r in res_list if r.get("status") == "Pass")
        pass_pct = round((pass_cnt / len(res_list)) * 100, 1) if res_list else 0.0
        att_present = sum(1 for a in att_list if a.get("status") in ("present", "late"))
        att_pct = round((att_present / len(att_list)) * 100, 1) if att_list else 0.0

        subject_stats.append(
            {
                "code": s["code"],
                "name": s["name"],
                "avg_marks": avg_pct,
                "pass_rate": pass_pct,
                "attendance_rate": att_pct,
                "graded_count": len(res_list),
            }
        )

    return render(
        request,
        "faculty/analytics.html",
        {"faculty": fac, "subject_stats": subject_stats},
    )


def _generate_employee_id() -> str:
    year = datetime.now().year
    col = get_collection("faculty")
    count = col.count_documents({}) + 1
    while True:
        candidate = f"FAC{year}{count:03d}"
        if not col.find_one({"employee_id": candidate}):
            return candidate
        count += 1


@login_required_role("admin")
def manage_faculty_view(request):
    """Admin CRUD management for faculty members."""
    fac_col = get_collection("faculty")
    users_col = get_collection("users")

    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            fid = to_object_id(request.POST.get("faculty_id"))
            fac_doc = fac_col.find_one({"_id": fid}) if fid else None
            if fac_doc:
                fac_col.delete_one({"_id": fid})
                if fac_doc.get("user_id"):
                    users_col.delete_one({"_id": fac_doc["user_id"]})
                messages.success(request, "Faculty record removed.")
        elif action in ("create", "update"):
            full_name = sanitize_text(request.POST.get("full_name"), 120)
            ok_email, email = validate_email(request.POST.get("email", ""))
            ok_phone, phone = validate_phone(request.POST.get("phone", ""))
            dept_oid = to_object_id(request.POST.get("department_id"))
            designation = sanitize_text(request.POST.get("designation", "Assistant Professor"), 80)
            qualification = sanitize_text(request.POST.get("qualification", "Ph.D."), 100)
            specialization = sanitize_text(request.POST.get("specialization", ""), 140)
            experience_years = validate_int(request.POST.get("experience_years", 5), 5, 0, 50)

            if not full_name or not dept_oid:
                messages.error(request, "Full name and department are required.")
            elif not ok_email:
                messages.error(request, email)
            elif not ok_phone:
                messages.error(request, phone)
            else:
                if action == "create":
                    if users_col.find_one({"email": email}):
                        messages.error(request, "A user with this email already exists.")
                        return redirect("manage_faculty")
                    username = email.split("@")[0][:24]
                    base = username
                    n = 1
                    while users_col.find_one({"username": username}):
                        username = f"{base}{n}"
                        n += 1
                    password = request.POST.get("password") or "Faculty@123"
                    user_id = users_col.insert_one(
                        {
                            "username": username,
                            "email": email,
                            "full_name": full_name,
                            "role": "faculty",
                            "password_hash": hash_password(password),
                            "permissions": ["publish_announcements"],
                            "is_active": True,
                            "avatar_url": "",
                            "created_at": datetime.now(timezone.utc),
                            "updated_at": datetime.now(timezone.utc),
                        }
                    ).inserted_id
                    emp_id = _generate_employee_id()
                    fac_col.insert_one(
                        {
                            "employee_id": emp_id,
                            "user_id": user_id,
                            "full_name": full_name,
                            "email": email,
                            "phone": phone,
                            "department_id": dept_oid,
                            "designation": designation,
                            "qualification": qualification,
                            "specialization": specialization,
                            "experience_years": experience_years,
                            "avatar_url": "",
                            "created_at": datetime.now(timezone.utc),
                        }
                    )
                    messages.success(request, f"Faculty {emp_id} created (password: {password}).")
                else:
                    fid = to_object_id(request.POST.get("record_id"))
                    fac_doc = fac_col.find_one({"_id": fid}) if fid else None
                    if fac_doc:
                        fac_col.update_one(
                            {"_id": fid},
                            {
                                "$set": {
                                    "full_name": full_name,
                                    "email": email,
                                    "phone": phone,
                                    "department_id": dept_oid,
                                    "designation": designation,
                                    "qualification": qualification,
                                    "specialization": specialization,
                                    "experience_years": experience_years,
                                    "updated_at": datetime.now(timezone.utc),
                                }
                            },
                        )
                        users_col.update_one(
                            {"_id": fac_doc["user_id"]},
                            {"$set": {"full_name": full_name, "email": email}},
                        )
                        messages.success(request, "Faculty record updated.")
        return redirect("manage_faculty")

    q = sanitize_text(request.GET.get("q", ""), 100)
    dept_filter = sanitize_text(request.GET.get("department_id", ""), 40)
    page = validate_int(request.GET.get("page", 1), 1, 1)

    query = {}
    if dept_filter and to_object_id(dept_filter):
        query["department_id"] = to_object_id(dept_filter)
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"full_name": rx}, {"employee_id": rx}, {"email": rx}, {"specialization": rx}]

    pagination = paginate_collection(fac_col, query, sort=[("employee_id", 1)], page=page, per_page=12)
    dept_map = get_departments_map()
    for f in pagination["items"]:
        d = dept_map.get(f.get("department_id", ""), {})
        f["department_name"] = d.get("name", "-")

    return render(
        request,
        "faculty/manage_faculty.html",
        {
            "pagination": pagination,
            "departments": list(dept_map.values()),
            "q": q,
            "dept_filter": dept_filter,
        },
    )
