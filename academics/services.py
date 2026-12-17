"""Shared lookup and enrichment helpers for academic entities."""

from database.mongo import get_collection, serialize_doc, serialize_list


def get_departments_map() -> dict[str, dict]:
    docs = serialize_list(list(get_collection("departments").find().sort("name", 1)))
    return {d["id"]: d for d in docs}


def get_courses_map() -> dict[str, dict]:
    docs = serialize_list(list(get_collection("courses").find().sort("name", 1)))
    return {c["id"]: c for c in docs}


def get_subjects_map() -> dict[str, dict]:
    docs = serialize_list(list(get_collection("subjects").find().sort("code", 1)))
    return {s["id"]: s for s in docs}


def get_faculty_map() -> dict[str, dict]:
    docs = serialize_list(list(get_collection("faculty").find().sort("full_name", 1)))
    return {f["id"]: f for f in docs}


def get_students_map() -> dict[str, dict]:
    docs = serialize_list(list(get_collection("students").find().sort("student_id", 1)))
    return {s["id"]: s for s in docs}


def enrich_courses(courses: list[dict]) -> list[dict]:
    dept_map = get_departments_map()
    for c in courses:
        dept = dept_map.get(c.get("department_id", ""))
        c["department_name"] = dept["name"] if dept else "General"
        c["department_code"] = dept["code"] if dept else "-"
    return courses


def enrich_subjects(subjects: list[dict]) -> list[dict]:
    dept_map = get_departments_map()
    course_map = get_courses_map()
    faculty_map = get_faculty_map()
    for s in subjects:
        dept = dept_map.get(s.get("department_id", ""))
        course = course_map.get(s.get("course_id", ""))
        fac = faculty_map.get(s.get("faculty_id", ""))
        s["department_name"] = dept["name"] if dept else "-"
        s["course_name"] = course["name"] if course else "-"
        s["course_code"] = course["code"] if course else "-"
        s["faculty_name"] = fac["full_name"] if fac else "Unassigned"
    return subjects


def enrich_timetable(entries: list[dict]) -> list[dict]:
    course_map = get_courses_map()
    subject_map = get_subjects_map()
    faculty_map = get_faculty_map()
    for e in entries:
        c = course_map.get(e.get("course_id", ""))
        s = subject_map.get(e.get("subject_id", ""))
        f = faculty_map.get(e.get("faculty_id", ""))
        e["course_name"] = c["name"] if c else "-"
        e["course_code"] = c["code"] if c else "-"
        e["subject_name"] = s["name"] if s else "-"
        e["subject_code"] = s["code"] if s else "-"
        e["faculty_name"] = f["full_name"] if f else "-"
    return entries


def get_student_by_user(user_id) -> dict | None:
    doc = get_collection("students").find_one({"user_id": user_id})
    return serialize_doc(doc)


def get_faculty_by_user(user_id) -> dict | None:
    doc = get_collection("faculty").find_one({"user_id": user_id})
    return serialize_doc(doc)
