"""Analytics aggregation and PDF/CSV report export services."""

import csv
import io
from datetime import date
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from academics.services import get_courses_map, get_departments_map, get_subjects_map
from database.mongo import get_collection


def compute_admin_analytics() -> dict:
    """Compute real-time MongoDB analytics for all 8 dashboard charts and KPIs."""
    students_col = get_collection("students")
    faculty_col = get_collection("faculty")
    depts_col = get_collection("departments")
    att_col = get_collection("attendance")
    results_col = get_collection("results")
    payments_col = get_collection("payments")
    admissions_col = get_collection("admissions")
    books_col = get_collection("books")
    lib_tx_col = get_collection("library_transactions")

    total_students = students_col.count_documents({})
    total_faculty = faculty_col.count_documents({})
    total_departments = depts_col.count_documents({})
    total_courses = get_collection("courses").count_documents({})
    pending_admissions = admissions_col.count_documents({"status": "pending"})
    pending_leaves = get_collection("leave_requests").count_documents({"status": "pending"})

    # 1. Department-wise student distribution
    dept_map = get_departments_map()
    dept_counts = {}
    for row in students_col.aggregate([{"$group": {"_id": "$department_id", "count": {"$sum": 1}}}]):
        did = str(row["_id"])
        name = dept_map.get(did, {}).get("code", "GEN")
        dept_counts[name] = row["count"]

    # 2. Attendance statistics (Present, Late, Absent)
    att_stats = {"present": 0, "late": 0, "absent": 0}
    for row in att_col.aggregate([{"$group": {"_id": "$status", "count": {"$sum": 1}}}]):
        k = row["_id"]
        if k in att_stats:
            att_stats[k] = row["count"]

    # 3. Student academic performance (Grade distribution)
    grade_order = ["O", "A+", "A", "B+", "B", "C", "F"]
    grade_counts = {g: 0 for g in grade_order}
    pass_count = 0
    fail_count = 0
    for row in results_col.aggregate([{"$group": {"_id": "$grade", "count": {"$sum": 1}}}]):
        g = row["_id"]
        if g in grade_counts:
            grade_counts[g] = row["count"]
    for row in results_col.aggregate([{"$group": {"_id": "$status", "count": {"$sum": 1}}}]):
        if row["_id"] == "Pass":
            pass_count = row["count"]
        elif row["_id"] == "Fail":
            fail_count = row["count"]

    # 4. Monthly fee collection
    monthly_fees = {}
    for row in payments_col.aggregate(
        [
            {"$group": {"_id": "$paid_month", "total": {"$sum": "$amount"}}},
            {"$sort": {"_id": 1}},
        ]
    ):
        if row["_id"]:
            monthly_fees[row["_id"]] = round(float(row["total"]), 2)

    # 5. Admission statistics
    adm_stats = {"pending": 0, "approved": 0, "rejected": 0}
    for row in admissions_col.aggregate([{"$group": {"_id": "$status", "count": {"$sum": 1}}}]):
        if row["_id"] in adm_stats:
            adm_stats[row["_id"]] = row["count"]

    # 6. Library statistics
    total_copies = 0
    available_copies = 0
    for b in books_col.find({}, {"total_copies": 1, "available_copies": 1}):
        total_copies += int(b.get("total_copies", 0))
        available_copies += int(b.get("available_copies", 0))
    issued_copies = max(0, total_copies - available_copies)
    today_iso = date.today().isoformat()
    overdue_copies = lib_tx_col.count_documents({"status": "issued", "due_date": {"$lt": today_iso}})

    return {
        "kpis": {
            "total_students": total_students,
            "total_faculty": total_faculty,
            "total_departments": total_departments,
            "total_courses": total_courses,
            "pending_admissions": pending_admissions,
            "pending_leaves": pending_leaves,
            "total_fee_collected": round(sum(monthly_fees.values()), 2),
            "overdue_books": overdue_copies,
        },
        "charts": {
            "people": {
                "labels": ["Students", "Faculty"],
                "data": [total_students, total_faculty],
            },
            "department_distribution": {
                "labels": list(dept_counts.keys()) or ["No Data"],
                "data": list(dept_counts.values()) or [0],
            },
            "attendance": {
                "labels": ["Present", "Late", "Absent"],
                "data": [att_stats["present"], att_stats["late"], att_stats["absent"]],
            },
            "performance": {
                "labels": grade_order,
                "data": [grade_counts[g] for g in grade_order],
            },
            "monthly_fees": {
                "labels": list(monthly_fees.keys()) or [date.today().strftime("%Y-%m")],
                "data": list(monthly_fees.values()) or [0],
            },
            "admissions": {
                "labels": ["Pending", "Approved", "Rejected"],
                "data": [adm_stats["pending"], adm_stats["approved"], adm_stats["rejected"]],
            },
            "pass_fail": {
                "labels": ["Pass", "Fail"],
                "data": [pass_count, fail_count],
            },
            "library": {
                "labels": ["Available", "Issued (On Time)", "Overdue"],
                "data": [available_copies, max(0, issued_copies - overdue_copies), overdue_copies],
            },
        },
    }


def get_report_dataset(report_type: str) -> tuple[str, list[str], list[list[str]]]:
    """Build headers and rows from live MongoDB data for CSV/PDF export."""
    dept_map = get_departments_map()
    course_map = get_courses_map()
    subj_map = get_subjects_map()

    if report_type == "students":
        headers = ["Student ID", "Full Name", "Email", "Department", "Course", "Semester", "Status"]
        rows = []
        for s in get_collection("students").find().sort("student_id", 1):
            d = dept_map.get(str(s.get("department_id", "")), {})
            c = course_map.get(str(s.get("course_id", "")), {})
            rows.append([
                s.get("student_id", ""),
                s.get("full_name", ""),
                s.get("email", ""),
                d.get("code", "-"),
                c.get("code", "-"),
                str(s.get("semester", 1)),
                s.get("enrollment_status", "active"),
            ])
        return "Students Directory Report", headers, rows

    if report_type == "fees":
        headers = ["Invoice #", "Student ID", "Title", "Total (INR)", "Paid (INR)", "Status", "Due Date"]
        rows = []
        for f in get_collection("fees").find().sort("created_at", -1):
            rows.append([
                f.get("invoice_number", ""),
                f.get("student_code", ""),
                f.get("title", "")[:34],
                f"{f.get('amount', 0):,.2f}",
                f"{f.get('paid_amount', 0):,.2f}",
                f.get("status", ""),
                f.get("due_date", ""),
            ])
        return "Fee Collection & Invoices Report", headers, rows

    if report_type == "admissions":
        headers = ["App #", "Applicant", "Email", "Course", "Prev %", "Status"]
        rows = []
        for a in get_collection("admissions").find().sort("created_at", -1):
            rows.append([
                a.get("application_number", ""),
                a.get("full_name", ""),
                a.get("email", ""),
                a.get("course_name", "")[:28],
                str(a.get("previous_percentage", "")),
                a.get("status", ""),
            ])
        return "Admissions Applications Report", headers, rows

    if report_type == "results":
        headers = ["Student ID", "Subject", "Marks", "Max", "%", "Grade", "Status"]
        stu_map = {str(s["_id"]): s for s in get_collection("students").find()}
        rows = []
        for r in get_collection("results").find().sort("semester", 1):
            stu = stu_map.get(str(r.get("student_id", "")), {})
            su = subj_map.get(str(r.get("subject_id", "")), {})
            rows.append([
                stu.get("student_id", "-"),
                su.get("code", "-"),
                str(r.get("marks_obtained", 0)),
                str(r.get("max_marks", 100)),
                f"{r.get('percentage', 0)}%",
                r.get("grade", "-"),
                r.get("status", "-"),
            ])
        return "Examination Results Report", headers, rows

    if report_type == "library":
        headers = ["ISBN", "Title", "Author", "Category", "Total", "Available"]
        rows = []
        for b in get_collection("books").find().sort("title", 1):
            rows.append([
                b.get("isbn", ""),
                b.get("title", "")[:32],
                b.get("author", "")[:22],
                b.get("category", ""),
                str(b.get("total_copies", 0)),
                str(b.get("available_copies", 0)),
            ])
        return "Library Inventory Report", headers, rows

    # Default: attendance summary
    headers = ["Date", "Subject", "Student ID", "Status", "Marked By"]
    stu_map = {str(s["_id"]): s for s in get_collection("students").find()}
    rows = []
    for a in get_collection("attendance").find().sort("date", -1).limit(500):
        stu = stu_map.get(str(a.get("student_id", "")), {})
        su = subj_map.get(str(a.get("subject_id", "")), {})
        rows.append([
            a.get("date", ""),
            su.get("code", "-"),
            stu.get("student_id", "-"),
            a.get("status", ""),
            a.get("marked_by_name", "-"),
        ])
    return "Attendance Log Report", headers, rows


def build_csv_bytes(headers: list[str], rows: list[list[str]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def build_pdf_report_bytes(title: str, headers: list[str], rows: list[list[str]]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=30, bottomMargin=30)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>CampusNexus - {title}</b>", styles["Title"]),
        Paragraph(f"Generated on {date.today().isoformat()} | Total Records: {len(rows)}", styles["Normal"]),
        Spacer(1, 14),
    ]
    data = [headers] + (rows[:250] if rows else [["No records available"] + [""] * (len(headers) - 1)])
    tbl = Table(data, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E1B4B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(tbl)
    doc.build(elements)
    buf.seek(0)
    return buf.read()
