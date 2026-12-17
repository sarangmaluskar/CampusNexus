"""Examinations, marks entry, results, SGPA/CGPA calculator, and PDF report card views."""

from datetime import datetime, timezone
import json
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from pymongo import UpdateOne
from pymongo.errors import DuplicateKeyError

from accounts.auth import create_notification
from accounts.decorators import login_required_role
from academics.services import (
    enrich_subjects,
    get_courses_map,
    get_faculty_by_user,
    get_student_by_user,
    get_subjects_map,
)
from database.mongo import get_collection, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import sanitize_text, validate_float, validate_int
from examinations.services import (
    DEFAULT_GRADING_RULES,
    build_report_card_pdf,
    calculate_sgpa_cgpa,
    compute_grade,
)


@login_required_role("admin", "faculty")
def manage_exams_view(request):
    """Create and view examination schedules."""
    col = get_collection("examinations")
    user = request.mongo_user

    if request.method == "POST":
        if user.role != "admin":
            messages.error(request, "Only administrators can create or delete examinations.")
            return redirect("manage_exams")
        action = sanitize_text(request.POST.get("action", "create"), 20)
        if action == "delete":
            eid = to_object_id(request.POST.get("exam_id"))
            if eid:
                col.delete_one({"_id": eid})
                messages.success(request, "Examination removed.")
        else:
            title = sanitize_text(request.POST.get("title"), 150)
            exam_code = sanitize_text(request.POST.get("exam_code"), 30).upper()
            exam_type = sanitize_text(request.POST.get("exam_type", "Midterm"), 40)
            course_id = to_object_id(request.POST.get("course_id"))
            subject_id = to_object_id(request.POST.get("subject_id"))
            semester = validate_int(request.POST.get("semester", 1), 1, 1, 12)
            exam_date = sanitize_text(request.POST.get("exam_date"), 20)
            max_marks = validate_int(request.POST.get("max_marks", 100), 100, 10, 500)

            if not title or not exam_code or not course_id or not exam_date:
                messages.error(request, "Title, exam code, course, and date are required.")
            else:
                try:
                    col.insert_one(
                        {
                            "title": title,
                            "exam_code": exam_code,
                            "exam_type": exam_type,
                            "course_id": course_id,
                            "subject_id": subject_id,
                            "semester": semester,
                            "exam_date": exam_date,
                            "max_marks": max_marks,
                            "created_at": datetime.now(timezone.utc),
                        }
                    )
                    messages.success(request, f"Examination '{title}' scheduled.")
                except DuplicateKeyError:
                    messages.error(request, "Exam code must be unique.")
        return redirect("manage_exams")

    page = validate_int(request.GET.get("page", 1), 1, 1)
    pagination = paginate_collection(col, {}, sort=[("exam_date", 1)], page=page, per_page=12)
    course_map = get_courses_map()
    subj_map = get_subjects_map()
    for ex in pagination["items"]:
        c = course_map.get(ex.get("course_id", ""))
        s = subj_map.get(ex.get("subject_id", ""))
        ex["course_name"] = c["name"] if c else "-"
        ex["subject_name"] = f"{s['code']} - {s['name']}" if s else "All Subjects"

    return render(
        request,
        "examinations/manage_exams.html",
        {
            "pagination": pagination,
            "courses": list(course_map.values()),
            "subjects": enrich_subjects(list(subj_map.values())),
            "can_create": user.role == "admin",
        },
    )


@login_required_role("admin", "faculty")
def upload_marks_view(request):
    """Upload or update student examination marks with automatic grade calculation."""
    user = request.mongo_user
    exams = serialize_list(list(get_collection("examinations").find().sort("exam_date", -1)))

    if user.role == "faculty":
        fac = get_faculty_by_user(user.object_id)
        subj_query = {"faculty_id": to_object_id(fac["id"])} if fac else {"_id": None}
    else:
        subj_query = {}
    subjects = enrich_subjects(serialize_list(list(get_collection("subjects").find(subj_query).sort("code", 1))))

    selected_exam_id = sanitize_text(request.GET.get("exam_id") or request.POST.get("exam_id", ""), 40)
    selected_subject_id = sanitize_text(request.GET.get("subject_id") or request.POST.get("subject_id", ""), 40)

    if not selected_exam_id and exams:
        selected_exam_id = exams[0]["id"]
    if not selected_subject_id and subjects:
        selected_subject_id = subjects[0]["id"]

    exam_oid = to_object_id(selected_exam_id)
    subj_oid = to_object_id(selected_subject_id)
    exam_doc = get_collection("examinations").find_one({"_id": exam_oid}) if exam_oid else None
    subj_doc = get_collection("subjects").find_one({"_id": subj_oid}) if subj_oid else None

    if request.method == "POST" and exam_doc and subj_doc:
        if user.role == "faculty":
            fac = get_faculty_by_user(user.object_id)
            if not fac or str(subj_doc.get("faculty_id")) != fac["id"]:
                messages.error(request, "You can only upload marks for your assigned subjects.")
                return redirect("upload_marks")

        max_marks = float(exam_doc.get("max_marks", 100))
        students = list(
            get_collection("students")
            .find(
                {
                    "course_id": subj_doc["course_id"],
                    "semester": subj_doc["semester"],
                    "enrollment_status": "active",
                }
            )
            .sort("student_id", 1)
        )

        ops = []
        now = datetime.now(timezone.utc)
        for stu in students:
            sid_str = str(stu["_id"])
            raw_marks = request.POST.get(f"marks_{sid_str}", "")
            if raw_marks == "":
                continue
            obtained = validate_float(raw_marks, 0.0, 0.0, max_marks)
            pct = round((obtained / max_marks) * 100, 2) if max_marks else 0.0
            grade, points, status = compute_grade(pct)
            remarks = sanitize_text(request.POST.get(f"remarks_{sid_str}", ""), 120)

            ops.append(
                UpdateOne(
                    {
                        "examination_id": exam_doc["_id"],
                        "student_id": stu["_id"],
                        "subject_id": subj_doc["_id"],
                    },
                    {
                        "$set": {
                            "examination_id": exam_doc["_id"],
                            "student_id": stu["_id"],
                            "subject_id": subj_doc["_id"],
                            "course_id": subj_doc["course_id"],
                            "semester": subj_doc["semester"],
                            "credits": subj_doc.get("credits", 4),
                            "marks_obtained": obtained,
                            "max_marks": max_marks,
                            "percentage": pct,
                            "grade": grade,
                            "grade_points": points,
                            "status": status,
                            "remarks": remarks,
                            "graded_by": user.object_id,
                            "updated_at": now,
                        },
                        "$setOnInsert": {"created_at": now},
                    },
                    upsert=True,
                )
            )
            create_notification(
                stu["user_id"],
                f"Result Published: {subj_doc['code']}",
                f"You scored {obtained}/{int(max_marks)} ({grade}) in {exam_doc['title']}.",
                category="result",
                link="/examinations/my-results/",
            )

        if ops:
            get_collection("results").bulk_write(ops)
            messages.success(request, f"Marks saved and graded for {len(ops)} students.")
        else:
            messages.warning(request, "No marks entered.")
        return redirect(f"/examinations/marks/?exam_id={selected_exam_id}&subject_id={selected_subject_id}")

    student_rows = []
    if exam_doc and subj_doc:
        students = serialize_list(
            list(
                get_collection("students")
                .find(
                    {
                        "course_id": subj_doc["course_id"],
                        "semester": subj_doc["semester"],
                        "enrollment_status": "active",
                    }
                )
                .sort("student_id", 1)
            )
        )
        existing = {
            str(r["student_id"]): r
            for r in get_collection("results").find(
                {"examination_id": exam_doc["_id"], "subject_id": subj_doc["_id"]}
            )
        }
        for stu in students:
            res = existing.get(stu["id"])
            stu["marks_obtained"] = res.get("marks_obtained", "") if res else ""
            stu["grade"] = res.get("grade", "-") if res else "-"
            stu["status"] = res.get("status", "-") if res else "-"
            stu["remarks"] = res.get("remarks", "") if res else ""
            student_rows.append(stu)

    return render(
        request,
        "examinations/upload_marks.html",
        {
            "exams": exams,
            "subjects": subjects,
            "selected_exam_id": selected_exam_id,
            "selected_subject_id": selected_subject_id,
            "exam_doc": exam_doc,
            "student_rows": student_rows,
        },
    )


@login_required_role("student")
def student_results_view(request):
    """Student personal results, interactive configurable SGPA/CGPA calculator, and report card."""
    stu = get_student_by_user(request.mongo_user.object_id)
    if not stu:
        messages.error(request, "Student profile not found.")
        return redirect("student_dashboard")

    stu_oid = to_object_id(stu["id"])
    results = serialize_list(list(get_collection("results").find({"student_id": stu_oid}).sort("semester", 1)))
    exam_map = {str(e["_id"]): e for e in get_collection("examinations").find()}
    subj_map = get_subjects_map()

    for r in results:
        ex = exam_map.get(r.get("examination_id", ""), {})
        su = subj_map.get(r.get("subject_id", ""), {})
        r["exam_title"] = ex.get("title", "Examination")
        r["exam_type"] = ex.get("exam_type", "-")
        r["subject_code"] = su.get("code", "-")
        r["subject_name"] = su.get("name", "Subject")

    # Optional custom grading rules submitted via query/session
    custom_rules = DEFAULT_GRADING_RULES
    rules_json = request.GET.get("rules")
    if rules_json:
        try:
            parsed = json.loads(rules_json)
            if isinstance(parsed, list) and parsed:
                custom_rules = parsed
        except Exception:
            custom_rules = DEFAULT_GRADING_RULES

    summary = calculate_sgpa_cgpa(results, custom_rules)
    return render(
        request,
        "examinations/student_results.html",
        {
            "student": stu,
            "results": results,
            "summary": summary,
            "default_rules_json": json.dumps(DEFAULT_GRADING_RULES),
        },
    )


@login_required_role("student", "admin")
def download_report_card_pdf_view(request, student_id=None):
    """Generate and download a PDF examination report card."""
    user = request.mongo_user
    if user.role == "student":
        stu = get_student_by_user(user.object_id)
    else:
        stu_oid = to_object_id(student_id)
        doc = get_collection("students").find_one({"_id": stu_oid}) if stu_oid else None
        from database.mongo import serialize_doc

        stu = serialize_doc(doc)

    if not stu:
        messages.error(request, "Student record not found.")
        return redirect("home")

    stu_oid = to_object_id(stu["id"])
    results = serialize_list(list(get_collection("results").find({"student_id": stu_oid}).sort("semester", 1)))
    subj_map = get_subjects_map()
    course_map = get_courses_map()
    for r in results:
        su = subj_map.get(r.get("subject_id", ""), {})
        r["subject_code"] = su.get("code", "-")
        r["subject_name"] = su.get("name", "Subject")

    summary = calculate_sgpa_cgpa(results)
    course = course_map.get(stu.get("course_id", ""), {})
    pdf_bytes = build_report_card_pdf(stu, course.get("name", "Program"), results, summary)

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="ReportCard_{stu["student_id"]}.pdf"'
    return response
