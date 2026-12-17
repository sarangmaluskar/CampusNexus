"""Attendance management views for Admin, Faculty, and Students."""

from datetime import date, datetime, timezone
from django.contrib import messages
from django.shortcuts import redirect, render
from pymongo import UpdateOne

from accounts.auth import create_notification
from accounts.decorators import login_required_role
from academics.services import enrich_subjects, get_faculty_by_user, get_student_by_user, get_subjects_map
from attendance.services import calculate_student_attendance
from database.mongo import get_collection, serialize_list, to_object_id
from database.validators import sanitize_text


@login_required_role("admin", "faculty")
def mark_attendance_view(request):
    """Mark or update attendance for a subject on a selected date."""
    user = request.mongo_user
    subj_col = get_collection("subjects")

    if user.role == "faculty":
        fac = get_faculty_by_user(user.object_id)
        subj_query = {"faculty_id": to_object_id(fac["id"])} if fac else {"_id": None}
    else:
        subj_query = {}

    subjects = enrich_subjects(serialize_list(list(subj_col.find(subj_query).sort("code", 1))))
    selected_subject_id = sanitize_text(
        request.GET.get("subject_id") or request.POST.get("subject_id", ""),
        40,
    )
    if not selected_subject_id and subjects:
        selected_subject_id = subjects[0]["id"]

    selected_date = sanitize_text(
        request.GET.get("date") or request.POST.get("date") or date.today().isoformat(),
        20,
    )

    subject_oid = to_object_id(selected_subject_id)
    subject_doc = subj_col.find_one({"_id": subject_oid}) if subject_oid else None

    if request.method == "POST" and subject_doc:
        # Ensure faculty can only mark their assigned subjects
        if user.role == "faculty":
            fac = get_faculty_by_user(user.object_id)
            if not fac or str(subject_doc.get("faculty_id")) != fac["id"]:
                messages.error(request, "You can only mark attendance for your assigned subjects.")
                return redirect("mark_attendance")

        students_in_class = list(
            get_collection("students")
            .find(
                {
                    "course_id": subject_doc["course_id"],
                    "semester": subject_doc["semester"],
                    "enrollment_status": "active",
                }
            )
            .sort("student_id", 1)
        )

        ops = []
        now = datetime.now(timezone.utc)
        for stu in students_in_class:
            sid_str = str(stu["_id"])
            status = sanitize_text(request.POST.get(f"status_{sid_str}", "present"), 20)
            if status not in ("present", "absent", "late"):
                status = "present"
            remarks = sanitize_text(request.POST.get(f"remarks_{sid_str}", ""), 120)
            ops.append(
                UpdateOne(
                    {
                        "student_id": stu["_id"],
                        "subject_id": subject_doc["_id"],
                        "date": selected_date,
                    },
                    {
                        "$set": {
                            "student_id": stu["_id"],
                            "subject_id": subject_doc["_id"],
                            "course_id": subject_doc["course_id"],
                            "semester": subject_doc["semester"],
                            "date": selected_date,
                            "status": status,
                            "remarks": remarks,
                            "marked_by": user.object_id,
                            "marked_by_name": user.full_name,
                            "updated_at": now,
                        },
                        "$setOnInsert": {"created_at": now},
                    },
                    upsert=True,
                )
            )

        if ops:
            get_collection("attendance").bulk_write(ops)
            # Check low attendance and notify absent students if below 75%
            for stu in students_in_class:
                sid_str = str(stu["_id"])
                if request.POST.get(f"status_{sid_str}") == "absent":
                    stats = calculate_student_attendance(stu["_id"])
                    for row in stats["low_attendance_alerts"]:
                        if row["subject_id"] == str(subject_doc["_id"]):
                            create_notification(
                                stu["user_id"],
                                f"Low Attendance Alert: {subject_doc['code']}",
                                f"Your attendance in {subject_doc['name']} is {row['percentage']}% (below 75%).",
                                category="warning",
                                link="/attendance/my/",
                            )
            messages.success(
                request,
                f"Attendance saved for {subject_doc['code']} on {selected_date} ({len(ops)} students).",
            )
        else:
            messages.warning(request, "No active students found in this course and semester.")

        return redirect(f"/attendance/mark/?subject_id={selected_subject_id}&date={selected_date}")

    students_rows = []
    if subject_doc:
        students = serialize_list(
            list(
                get_collection("students")
                .find(
                    {
                        "course_id": subject_doc["course_id"],
                        "semester": subject_doc["semester"],
                        "enrollment_status": "active",
                    }
                )
                .sort("student_id", 1)
            )
        )
        existing_records = {
            str(r["student_id"]): r
            for r in get_collection("attendance").find(
                {"subject_id": subject_doc["_id"], "date": selected_date}
            )
        }
        for s in students:
            rec = existing_records.get(s["id"])
            s["attendance_status"] = rec.get("status", "present") if rec else "present"
            s["attendance_remarks"] = rec.get("remarks", "") if rec else ""
            students_rows.append(s)

    return render(
        request,
        "attendance/mark_attendance.html",
        {
            "subjects": subjects,
            "selected_subject_id": selected_subject_id,
            "selected_date": selected_date,
            "students_rows": students_rows,
        },
    )


@login_required_role("student")
def student_attendance_view(request):
    """Student personal attendance summary, subject-wise breakdown, and recent logs."""
    stu = get_student_by_user(request.mongo_user.object_id)
    if not stu:
        messages.error(request, "Student profile not linked.")
        return redirect("student_dashboard")

    stu_oid = to_object_id(stu["id"])
    summary = calculate_student_attendance(stu_oid)
    subj_map = get_subjects_map()
    recent_logs = serialize_list(
        list(get_collection("attendance").find({"student_id": stu_oid}).sort("date", -1).limit(30))
    )
    for log in recent_logs:
        s = subj_map.get(log.get("subject_id", ""))
        log["subject_name"] = f"{s['code']} - {s['name']}" if s else "-"

    return render(
        request,
        "attendance/student_attendance.html",
        {"student": stu, "summary": summary, "recent_logs": recent_logs},
    )
