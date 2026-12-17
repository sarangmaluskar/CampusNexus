"""Attendance percentage calculation and low-attendance alert helpers."""

from bson import ObjectId
from academics.services import get_subjects_map
from database.mongo import get_collection


def calculate_student_attendance(student_oid: ObjectId) -> dict:
    """Compute subject-wise and overall attendance percentages for a student."""
    records = list(get_collection("attendance").find({"student_id": student_oid}))
    subj_map = get_subjects_map()

    grouped = {}
    for rec in records:
        sid = str(rec["subject_id"])
        bucket = grouped.setdefault(sid, {"total": 0, "present": 0, "absent": 0, "late": 0})
        bucket["total"] += 1
        status = rec.get("status", "present")
        if status == "present":
            bucket["present"] += 1
        elif status == "late":
            bucket["late"] += 1
            bucket["present"] += 1  # Late counts as attended
        else:
            bucket["absent"] += 1

    subject_rows = []
    total_classes = 0
    total_present = 0
    low_attendance_subjects = []

    for sid, counts in grouped.items():
        subj = subj_map.get(sid, {})
        pct = round((counts["present"] / counts["total"]) * 100, 1) if counts["total"] else 0.0
        total_classes += counts["total"]
        total_present += counts["present"]
        row = {
            "subject_id": sid,
            "subject_code": subj.get("code", "-"),
            "subject_name": subj.get("name", "Unknown Subject"),
            "total": counts["total"],
            "present": counts["present"],
            "absent": counts["absent"],
            "late": counts["late"],
            "percentage": pct,
            "is_low": pct < 75.0,
        }
        subject_rows.append(row)
        if pct < 75.0:
            low_attendance_subjects.append(row)

    subject_rows.sort(key=lambda r: r["subject_code"])
    overall_pct = round((total_present / total_classes) * 100, 1) if total_classes else 0.0

    return {
        "subjects": subject_rows,
        "total_classes": total_classes,
        "total_present": total_present,
        "overall_percentage": overall_pct,
        "low_attendance_alerts": low_attendance_subjects,
    }
