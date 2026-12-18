"""Academic management views: departments, courses, subjects, timetable, materials, calendar, leave, announcements."""

from datetime import datetime, timezone
from pathlib import Path
from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from pymongo.errors import DuplicateKeyError

from accounts.auth import create_notification
from accounts.decorators import login_required_role
from academics.services import (
    enrich_courses,
    enrich_subjects,
    enrich_timetable,
    get_courses_map,
    get_departments_map,
    get_faculty_by_user,
    get_faculty_map,
    get_student_by_user,
    get_subjects_map,
)
from database.mongo import get_collection, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import (
    safe_regex_query,
    sanitize_text,
    save_uploaded_file,
    validate_int,
)

DAYS_OF_WEEK = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


@login_required_role("admin")
def manage_departments_view(request):
    col = get_collection("departments")
    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            did = to_object_id(request.POST.get("department_id"))
            if did:
                col.delete_one({"_id": did})
                messages.success(request, "Department removed.")
        elif action in ("create", "update"):
            name = sanitize_text(request.POST.get("name"), 120)
            code = sanitize_text(request.POST.get("code"), 20).upper()
            hod_name = sanitize_text(request.POST.get("hod_name"), 100)
            description = sanitize_text(request.POST.get("description"), 600)
            established_year = validate_int(request.POST.get("established_year", 2010), 2010, 1950, 2030)
            if not name or not code:
                messages.error(request, "Department name and code are required.")
            else:
                try:
                    if action == "create":
                        col.insert_one(
                            {
                                "name": name,
                                "code": code,
                                "hod_name": hod_name,
                                "description": description,
                                "established_year": established_year,
                                "created_at": datetime.now(timezone.utc),
                            }
                        )
                        messages.success(request, f"Department '{name}' created.")
                    else:
                        did = to_object_id(request.POST.get("department_id"))
                        if did:
                            col.update_one(
                                {"_id": did},
                                {
                                    "$set": {
                                        "name": name,
                                        "code": code,
                                        "hod_name": hod_name,
                                        "description": description,
                                        "established_year": established_year,
                                    }
                                },
                            )
                            messages.success(request, f"Department '{name}' updated.")
                except DuplicateKeyError:
                    messages.error(request, "A department with this name or code already exists.")
        return redirect("manage_departments")

    q = sanitize_text(request.GET.get("q", ""), 100)
    page = validate_int(request.GET.get("page", 1), 1, 1)
    query = {}
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"name": rx}, {"code": rx}, {"hod_name": rx}]
    pagination = paginate_collection(col, query, sort=[("name", 1)], page=page, per_page=12)
    return render(request, "academics/departments.html", {"pagination": pagination, "q": q})


@login_required_role("admin")
def manage_courses_view(request):
    col = get_collection("courses")
    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            cid = to_object_id(request.POST.get("course_id"))
            if cid:
                col.delete_one({"_id": cid})
                messages.success(request, "Course deleted.")
        elif action in ("create", "update"):
            name = sanitize_text(request.POST.get("name"), 120)
            code = sanitize_text(request.POST.get("code"), 20).upper()
            dept_id = to_object_id(request.POST.get("department_id"))
            duration_years = validate_int(request.POST.get("duration_years", 4), 4, 1, 6)
            total_semesters = validate_int(request.POST.get("total_semesters", 8), 8, 1, 12)
            tuition_fee = validate_int(request.POST.get("tuition_fee", 125000), 125000, 0, 5000000)
            description = sanitize_text(request.POST.get("description"), 600)
            if not name or not code or not dept_id:
                messages.error(request, "Course name, code, and department are required.")
            else:
                payload = {
                    "name": name,
                    "code": code,
                    "department_id": dept_id,
                    "duration_years": duration_years,
                    "total_semesters": total_semesters,
                    "tuition_fee": tuition_fee,
                    "description": description,
                }
                try:
                    if action == "create":
                        payload["created_at"] = datetime.now(timezone.utc)
                        col.insert_one(payload)
                        messages.success(request, f"Course '{name}' added.")
                    else:
                        cid = to_object_id(request.POST.get("course_id"))
                        if cid:
                            col.update_one({"_id": cid}, {"$set": payload})
                            messages.success(request, f"Course '{name}' updated.")
                except DuplicateKeyError:
                    messages.error(request, "A course with this code already exists.")
        return redirect("manage_courses")

    q = sanitize_text(request.GET.get("q", ""), 100)
    dept_filter = sanitize_text(request.GET.get("department_id", ""), 40)
    page = validate_int(request.GET.get("page", 1), 1, 1)
    query = {}
    if dept_filter and to_object_id(dept_filter):
        query["department_id"] = to_object_id(dept_filter)
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"name": rx}, {"code": rx}]
    pagination = paginate_collection(col, query, sort=[("name", 1)], page=page, per_page=12)
    pagination["items"] = enrich_courses(pagination["items"])
    return render(
        request,
        "academics/courses.html",
        {
            "pagination": pagination,
            "departments": list(get_departments_map().values()),
            "q": q,
            "dept_filter": dept_filter,
        },
    )


@login_required_role("admin")
def manage_subjects_view(request):
    col = get_collection("subjects")
    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            sid = to_object_id(request.POST.get("subject_id"))
            if sid:
                col.delete_one({"_id": sid})
                messages.success(request, "Subject removed.")
        elif action in ("create", "update"):
            name = sanitize_text(request.POST.get("name"), 120)
            code = sanitize_text(request.POST.get("code"), 20).upper()
            course_id = to_object_id(request.POST.get("course_id"))
            faculty_id = to_object_id(request.POST.get("faculty_id"))
            semester = validate_int(request.POST.get("semester", 1), 1, 1, 12)
            credits = validate_int(request.POST.get("credits", 4), 4, 1, 10)
            course_doc = get_collection("courses").find_one({"_id": course_id}) if course_id else None
            if not name or not code or not course_doc:
                messages.error(request, "Subject name, code, and valid course are required.")
            else:
                payload = {
                    "name": name,
                    "code": code,
                    "course_id": course_id,
                    "department_id": course_doc["department_id"],
                    "faculty_id": faculty_id,
                    "semester": semester,
                    "credits": credits,
                }
                try:
                    if action == "create":
                        payload["created_at"] = datetime.now(timezone.utc)
                        col.insert_one(payload)
                        messages.success(request, f"Subject '{code} - {name}' created.")
                    else:
                        sid = to_object_id(request.POST.get("subject_id"))
                        if sid:
                            col.update_one({"_id": sid}, {"$set": payload})
                            messages.success(request, f"Subject '{code}' updated.")
                except DuplicateKeyError:
                    messages.error(request, "Subject code must be unique.")
        return redirect("manage_subjects")

    q = sanitize_text(request.GET.get("q", ""), 100)
    course_filter = sanitize_text(request.GET.get("course_id", ""), 40)
    page = validate_int(request.GET.get("page", 1), 1, 1)
    query = {}
    if course_filter and to_object_id(course_filter):
        query["course_id"] = to_object_id(course_filter)
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"name": rx}, {"code": rx}]
    pagination = paginate_collection(col, query, sort=[("semester", 1), ("code", 1)], page=page, per_page=15)
    pagination["items"] = enrich_subjects(pagination["items"])
    return render(
        request,
        "academics/subjects.html",
        {
            "pagination": pagination,
            "courses": list(get_courses_map().values()),
            "faculty_list": list(get_faculty_map().values()),
            "q": q,
            "course_filter": course_filter,
        },
    )


@login_required_role("admin", "faculty", "student")
def timetable_view(request):
    """Academic timetable viewer (all roles) and builder (admin/faculty)."""
    user = request.mongo_user
    tt_col = get_collection("timetable")

    if request.method == "POST":
        if user.role not in ("admin", "faculty"):
            messages.error(request, "Only Admin or Faculty can modify timetable slots.")
            return redirect("timetable")

        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            tid = to_object_id(request.POST.get("slot_id"))
            if tid:
                query = {"_id": tid}
                if user.role == "faculty":
                    fac = get_faculty_by_user(user.object_id)
                    if fac:
                        query["faculty_id"] = to_object_id(fac["id"])
                res = tt_col.delete_one(query)
                if res.deleted_count:
                    messages.success(request, "Timetable slot deleted.")
                else:
                    messages.error(request, "Unable to delete slot or permission denied.")
        elif action == "create":
            course_id = to_object_id(request.POST.get("course_id"))
            subject_id = to_object_id(request.POST.get("subject_id"))
            faculty_id = to_object_id(request.POST.get("faculty_id"))
            semester = validate_int(request.POST.get("semester", 1), 1, 1, 12)
            day = sanitize_text(request.POST.get("day_of_week"), 20)
            start_time = sanitize_text(request.POST.get("start_time"), 10)
            end_time = sanitize_text(request.POST.get("end_time"), 10)
            room = sanitize_text(request.POST.get("room"), 30)

            if user.role == "faculty":
                fac = get_faculty_by_user(user.object_id)
                if fac:
                    faculty_id = to_object_id(fac["id"])

            if not course_id or not subject_id or day not in DAYS_OF_WEEK or not start_time or not end_time:
                messages.error(request, "Course, subject, day, start time, and end time are required.")
            else:
                tt_col.insert_one(
                    {
                        "course_id": course_id,
                        "subject_id": subject_id,
                        "faculty_id": faculty_id,
                        "semester": semester,
                        "day_of_week": day,
                        "start_time": start_time,
                        "end_time": end_time,
                        "room": room or "Room 101",
                        "created_at": datetime.now(timezone.utc),
                    }
                )
                messages.success(request, "Timetable slot scheduled.")
        return redirect("timetable")

    query = {}
    selected_course = sanitize_text(request.GET.get("course_id", ""), 40)
    selected_semester = sanitize_text(request.GET.get("semester", ""), 10)

    if user.role == "student":
        stu = get_student_by_user(user.object_id)
        if stu:
            query["course_id"] = to_object_id(stu.get("course_id"))
            query["semester"] = int(stu.get("semester", 1))
    elif user.role == "faculty" and not selected_course:
        fac = get_faculty_by_user(user.object_id)
        if fac:
            query["faculty_id"] = to_object_id(fac["id"])
    else:
        if selected_course and to_object_id(selected_course):
            query["course_id"] = to_object_id(selected_course)
        if selected_semester:
            query["semester"] = validate_int(selected_semester, 1, 1, 12)

    slots = serialize_list(list(tt_col.find(query).sort([("start_time", 1)])))
    slots = enrich_timetable(slots)
    by_day = {day: [s for s in slots if s.get("day_of_week") == day] for day in DAYS_OF_WEEK}

    return render(
        request,
        "academics/timetable.html",
        {
            "by_day": by_day,
            "days": DAYS_OF_WEEK,
            "courses": list(get_courses_map().values()),
            "subjects": enrich_subjects(list(get_subjects_map().values())),
            "faculty_list": list(get_faculty_map().values()),
            "selected_course": selected_course,
            "selected_semester": selected_semester,
            "can_edit": user.role in ("admin", "faculty"),
        },
    )


@login_required_role("admin", "faculty", "student")
def study_materials_view(request):
    """Upload, filter, and download study materials."""
    user = request.mongo_user
    mat_col = get_collection("study_materials")

    if request.method == "POST":
        if user.role not in ("admin", "faculty"):
            messages.error(request, "Only faculty or admin can upload study materials.")
            return redirect("study_materials")

        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            mid = to_object_id(request.POST.get("material_id"))
            if mid:
                mat_col.delete_one({"_id": mid})
                messages.success(request, "Study material removed.")
        else:
            title = sanitize_text(request.POST.get("title"), 150)
            description = sanitize_text(request.POST.get("description"), 500)
            subject_id = to_object_id(request.POST.get("subject_id"))
            subj = get_collection("subjects").find_one({"_id": subject_id}) if subject_id else None
            file_obj = request.FILES.get("file")

            if not title or not subj or not file_obj:
                messages.error(request, "Title, subject, and file are required.")
            else:
                ok, path_or_err = save_uploaded_file(file_obj, "materials", image_only=False)
                if not ok:
                    messages.error(request, path_or_err)
                else:
                    fac = get_faculty_by_user(user.object_id) if user.role == "faculty" else None
                    mat_col.insert_one(
                        {
                            "title": title,
                            "description": description,
                            "subject_id": subject_id,
                            "course_id": subj["course_id"],
                            "semester": subj["semester"],
                            "faculty_id": to_object_id(fac["id"]) if fac else subj.get("faculty_id"),
                            "uploaded_by_name": user.full_name,
                            "file_path": path_or_err,
                            "original_filename": sanitize_text(file_obj.name, 160),
                            "created_at": datetime.now(timezone.utc),
                        }
                    )
                    messages.success(request, f"Study material '{title}' uploaded.")
        return redirect("study_materials")

    q = sanitize_text(request.GET.get("q", ""), 100)
    subject_filter = sanitize_text(request.GET.get("subject_id", ""), 40)
    page = validate_int(request.GET.get("page", 1), 1, 1)

    query = {}
    if user.role == "student":
        stu = get_student_by_user(user.object_id)
        if stu:
            query["course_id"] = to_object_id(stu.get("course_id"))
    if subject_filter and to_object_id(subject_filter):
        query["subject_id"] = to_object_id(subject_filter)
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"title": rx}, {"description": rx}]

    pagination = paginate_collection(mat_col, query, sort=[("created_at", -1)], page=page, per_page=12)
    subj_map = get_subjects_map()
    for item in pagination["items"]:
        s = subj_map.get(item.get("subject_id", ""))
        item["subject_name"] = f"{s['code']} - {s['name']}" if s else "-"

    return render(
        request,
        "academics/study_materials.html",
        {
            "pagination": pagination,
            "subjects": enrich_subjects(list(subj_map.values())),
            "q": q,
            "subject_filter": subject_filter,
            "can_upload": user.role in ("admin", "faculty"),
        },
    )


@login_required_role("admin", "faculty", "student")
def download_material_view(request, material_id):
    oid = to_object_id(material_id)
    doc = get_collection("study_materials").find_one({"_id": oid}) if oid else None
    if not doc or not doc.get("file_path"):
        raise Http404("Study material not found.")
    abs_path = (Path(settings.MEDIA_ROOT) / doc["file_path"]).resolve()
    media_root = Path(settings.MEDIA_ROOT).resolve()
    if not str(abs_path).startswith(str(media_root)) or not abs_path.exists():
        raise Http404("File missing from storage.")
    return FileResponse(
        open(abs_path, "rb"),
        as_attachment=True,
        filename=doc.get("original_filename") or abs_path.name,
    )


@login_required_role("admin", "faculty", "student")
def announcements_manage_view(request):
    """Announcements hub (admin & faculty can publish; all authenticated users can read)."""
    user = request.mongo_user
    col = get_collection("announcements")

    if request.method == "POST":
        if user.role not in ("admin", "faculty"):
            messages.error(request, "Permission denied.")
            return redirect("announcements_hub")

        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            aid = to_object_id(request.POST.get("announcement_id"))
            if aid:
                col.delete_one({"_id": aid})
                messages.success(request, "Announcement deleted.")
        else:
            title = sanitize_text(request.POST.get("title"), 160)
            content = sanitize_text(request.POST.get("content"), 2000)
            target_role = sanitize_text(request.POST.get("target_role", "all"), 20)
            priority = sanitize_text(request.POST.get("priority", "normal"), 20)
            if target_role not in ("all", "student", "faculty", "admin"):
                target_role = "all"
            if priority not in ("normal", "important", "urgent"):
                priority = "normal"

            if not title or not content:
                messages.error(request, "Title and content are required.")
            else:
                col.insert_one(
                    {
                        "title": title,
                        "content": content,
                        "target_role": target_role,
                        "priority": priority,
                        "author_id": user.object_id,
                        "author_name": user.full_name,
                        "author_role": user.role,
                        "is_public": target_role == "all",
                        "created_at": datetime.now(timezone.utc),
                    }
                )
                # Push notifications to targeted users
                user_query = {"is_active": True}
                if target_role != "all":
                    user_query["role"] = target_role
                for u in get_collection("users").find(user_query, {"_id": 1}):
                    if u["_id"] != user.object_id:
                        create_notification(
                            u["_id"],
                            f"Announcement: {title}",
                            content[:140],
                            category="announcement",
                            link="/academics/announcements/",
                        )
                messages.success(request, "Announcement published and notifications sent.")
        return redirect("announcements_hub")

    query = {}
    if user.role != "admin":
        query["$or"] = [{"target_role": "all"}, {"target_role": user.role}]
    page = validate_int(request.GET.get("page", 1), 1, 1)
    pagination = paginate_collection(col, query, sort=[("created_at", -1)], page=page, per_page=10)
    return render(
        request,
        "academics/announcements.html",
        {
            "pagination": pagination,
            "can_publish": user.role in ("admin", "faculty"),
        },
    )


@login_required_role("admin")
def manage_events_view(request):
    col = get_collection("events")
    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            eid = to_object_id(request.POST.get("event_id"))
            if eid:
                col.delete_one({"_id": eid})
                messages.success(request, "Event deleted.")
        else:
            title = sanitize_text(request.POST.get("title"), 150)
            category = sanitize_text(request.POST.get("category", "Academic"), 50)
            event_date = sanitize_text(request.POST.get("event_date"), 20)
            venue = sanitize_text(request.POST.get("venue"), 120)
            description = sanitize_text(request.POST.get("description"), 1000)
            if not title or not event_date:
                messages.error(request, "Event title and date are required.")
            else:
                col.insert_one(
                    {
                        "title": title,
                        "category": category,
                        "event_date": event_date,
                        "venue": venue or "Main Auditorium",
                        "description": description,
                        "created_at": datetime.now(timezone.utc),
                    }
                )
                messages.success(request, f"Event '{title}' published.")
        return redirect("manage_events")

    page = validate_int(request.GET.get("page", 1), 1, 1)
    pagination = paginate_collection(col, {}, sort=[("event_date", 1)], page=page, per_page=12)
    return render(request, "academics/events.html", {"pagination": pagination})


@login_required_role("admin", "faculty", "student")
def academic_calendar_view(request):
    """Unified academic calendar showing events, exams, and upcoming assignments."""
    events = serialize_list(list(get_collection("events").find().sort("event_date", 1)))
    exams = serialize_list(list(get_collection("examinations").find().sort("exam_date", 1)))
    assignments = serialize_list(list(get_collection("assignments").find().sort("due_date", 1)))

    calendar_items = []
    for e in events:
        calendar_items.append(
            {
                "date": e.get("event_date", ""),
                "title": e.get("title", ""),
                "type": "Event",
                "badge": "primary",
                "details": f"{e.get('category', '')} • {e.get('venue', '')}",
            }
        )
    for ex in exams:
        calendar_items.append(
            {
                "date": ex.get("exam_date", ""),
                "title": ex.get("title", ""),
                "type": "Examination",
                "badge": "danger",
                "details": f"Code: {ex.get('exam_code', '')} • Sem {ex.get('semester', '')}",
            }
        )
    for a in assignments:
        calendar_items.append(
            {
                "date": a.get("due_date", ""),
                "title": f"Due: {a.get('title', '')}",
                "type": "Assignment",
                "badge": "warning",
                "details": f"Max Marks: {a.get('max_marks', 20)}",
            }
        )
    calendar_items.sort(key=lambda x: x["date"] or "9999-99-99")
    return render(request, "academics/calendar.html", {"calendar_items": calendar_items})


@login_required_role("admin", "faculty", "student")
def leave_requests_view(request):
    """Apply for leave (student/faculty) and review/approve/reject (admin/faculty)."""
    user = request.mongo_user
    col = get_collection("leave_requests")

    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", "apply"), 20)
        if action == "apply":
            if user.role not in ("student", "faculty"):
                messages.error(request, "Only students or faculty submit leave requests.")
                return redirect("leave_requests")
            start_date = sanitize_text(request.POST.get("start_date"), 20)
            end_date = sanitize_text(request.POST.get("end_date"), 20)
            leave_type = sanitize_text(request.POST.get("leave_type", "Medical"), 40)
            reason = sanitize_text(request.POST.get("reason"), 800)
            if not start_date or not end_date or not reason:
                messages.error(request, "Start date, end date, and reason are required.")
            else:
                dept_id = None
                if user.role == "student":
                    stu = get_student_by_user(user.object_id)
                    dept_id = to_object_id(stu["department_id"]) if stu else None
                elif user.role == "faculty":
                    fac = get_faculty_by_user(user.object_id)
                    dept_id = to_object_id(fac["department_id"]) if fac else None
                col.insert_one(
                    {
                        "user_id": user.object_id,
                        "applicant_name": user.full_name,
                        "role": user.role,
                        "department_id": dept_id,
                        "leave_type": leave_type,
                        "start_date": start_date,
                        "end_date": end_date,
                        "reason": reason,
                        "status": "pending",
                        "reviewed_by": "",
                        "remarks": "",
                        "created_at": datetime.now(timezone.utc),
                    }
                )
                messages.success(request, "Leave application submitted.")
        elif action in ("approve", "reject"):
            if user.role not in ("admin", "faculty"):
                messages.error(request, "Unauthorized.")
                return redirect("leave_requests")
            lid = to_object_id(request.POST.get("leave_id"))
            remarks = sanitize_text(request.POST.get("remarks"), 300)
            doc = col.find_one({"_id": lid}) if lid else None
            if doc:
                if user.role == "faculty" and doc.get("role") != "student":
                    messages.error(request, "Faculty can only review student leave requests.")
                    return redirect("leave_requests")
                new_status = "approved" if action == "approve" else "rejected"
                col.update_one(
                    {"_id": lid},
                    {
                        "$set": {
                            "status": new_status,
                            "reviewed_by": user.full_name,
                            "remarks": remarks,
                            "reviewed_at": datetime.now(timezone.utc),
                        }
                    },
                )
                create_notification(
                    doc["user_id"],
                    f"Leave Request {new_status.title()}",
                    f"Your leave ({doc['start_date']} to {doc['end_date']}) was {new_status}.",
                    category="leave",
                    link="/academics/leave/",
                )
                messages.success(request, f"Leave request {new_status}.")
        return redirect("leave_requests")

    query = {}
    if user.role == "student":
        query["user_id"] = user.object_id
    elif user.role == "faculty":
        fac = get_faculty_by_user(user.object_id)
        dept_oid = to_object_id(fac["department_id"]) if fac else None
        or_clauses = [{"user_id": user.object_id}]
        if dept_oid:
            or_clauses.append({"role": "student", "department_id": dept_oid})
        else:
            or_clauses.append({"role": "student"})
        query["$or"] = or_clauses

    status_filter = sanitize_text(request.GET.get("status", ""), 20)
    if status_filter in ("pending", "approved", "rejected"):
        query["status"] = status_filter

    page = validate_int(request.GET.get("page", 1), 1, 1)
    pagination = paginate_collection(col, query, sort=[("created_at", -1)], page=page, per_page=12)
    return render(
        request,
        "academics/leave_requests.html",
        {
            "pagination": pagination,
            "status_filter": status_filter,
            "can_apply": user.role in ("student", "faculty"),
            "can_review": user.role in ("admin", "faculty"),
        },
    )
