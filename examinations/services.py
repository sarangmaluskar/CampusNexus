"""Grade computation, SGPA/CGPA calculation with configurable rules, and PDF report cards."""

import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DEFAULT_GRADING_RULES = [
    {"grade": "O", "min_pct": 90, "points": 10.0, "label": "Outstanding"},
    {"grade": "A+", "min_pct": 80, "points": 9.0, "label": "Excellent"},
    {"grade": "A", "min_pct": 70, "points": 8.0, "label": "Very Good"},
    {"grade": "B+", "min_pct": 60, "points": 7.0, "label": "Good"},
    {"grade": "B", "min_pct": 50, "points": 6.0, "label": "Above Average"},
    {"grade": "C", "min_pct": 40, "points": 5.0, "label": "Pass"},
    {"grade": "F", "min_pct": 0, "points": 0.0, "label": "Fail"},
]


def compute_grade(percentage: float, rules: list[dict] | None = None) -> tuple[str, float, str]:
    """Return (grade_letter, grade_point, status) based on percentage and grading rules."""
    active_rules = sorted(rules or DEFAULT_GRADING_RULES, key=lambda r: float(r["min_pct"]), reverse=True)
    for rule in active_rules:
        if percentage >= float(rule["min_pct"]):
            pts = float(rule["points"])
            status = "Pass" if pts > 0 else "Fail"
            return rule["grade"], pts, status
    return "F", 0.0, "Fail"


def calculate_sgpa_cgpa(results: list[dict], rules: list[dict] | None = None) -> dict:
    """Compute semester-wise SGPA and overall CGPA from student result records."""
    sem_buckets = {}
    total_credits = 0.0
    total_weighted_points = 0.0

    for res in results:
        credits = float(res.get("credits", 4) or 4)
        max_marks = float(res.get("max_marks", 100) or 100)
        obtained = float(res.get("marks_obtained", 0) or 0)
        pct = round((obtained / max_marks) * 100, 2) if max_marks else 0.0
        grade, points, status = compute_grade(pct, rules)

        res["percentage"] = pct
        res["computed_grade"] = grade
        res["computed_points"] = points
        res["computed_status"] = status

        sem = int(res.get("semester", 1) or 1)
        bucket = sem_buckets.setdefault(sem, {"credits": 0.0, "weighted": 0.0, "rows": []})
        bucket["credits"] += credits
        bucket["weighted"] += credits * points
        bucket["rows"].append(res)

        total_credits += credits
        total_weighted_points += credits * points

    semester_sgpas = []
    for sem in sorted(sem_buckets.keys()):
        b = sem_buckets[sem]
        sgpa = round(b["weighted"] / b["credits"], 2) if b["credits"] else 0.0
        semester_sgpas.append(
            {
                "semester": sem,
                "credits": int(b["credits"]),
                "sgpa": sgpa,
                "subjects_count": len(b["rows"]),
            }
        )

    cgpa = round(total_weighted_points / total_credits, 2) if total_credits else 0.0
    return {
        "cgpa": cgpa,
        "total_credits": int(total_credits),
        "semester_sgpas": semester_sgpas,
    }


def build_report_card_pdf(student: dict, course_name: str, results: list[dict], summary: dict) -> bytes:
    """Generate a formatted PDF examination report card for a student."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>CampusNexus Institute of Technology</b>", styles["Title"]))
    elements.append(Paragraph("Official Academic Examination Report Card", styles["Heading2"]))
    elements.append(Spacer(1, 12))

    info_data = [
        ["Student Name:", student.get("full_name", "-"), "Student ID:", student.get("student_id", "-")],
        ["Course:", course_name, "Current Semester:", f"Semester {student.get('semester', 1)}"],
        ["Overall CGPA:", f"{summary['cgpa']} / 10.0", "Total Credits:", str(summary["total_credits"])],
    ]
    info_table = Table(info_data, colWidths=[100, 175, 100, 145])
    info_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F6FB")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#102A43")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(info_table)
    elements.append(Spacer(1, 18))

    rows = [["Sem", "Code", "Subject", "Marks", "Max", "%", "Grade", "Result"]]
    for r in results:
        rows.append(
            [
                str(r.get("semester", 1)),
                r.get("subject_code", "-"),
                r.get("subject_name", "-")[:32],
                str(r.get("marks_obtained", 0)),
                str(r.get("max_marks", 100)),
                f"{r.get('percentage', 0)}%",
                r.get("computed_grade", r.get("grade", "-")),
                r.get("computed_status", r.get("status", "-")),
            ]
        )

    res_table = Table(rows, colWidths=[35, 65, 175, 45, 40, 50, 50, 60])
    res_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E1B4B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("ALIGN", (2, 1), (2, -1), "LEFT"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(res_table)
    elements.append(Spacer(1, 20))
    elements.append(Paragraph("Generated electronically by CampusNexus Smart College ERP.", styles["Normal"]))

    doc.build(elements)
    buffer.seek(0)
    return buffer.read()
