"""MongoDB collection creation, unique constraints, and index definitions."""

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.errors import PyMongoError

from database.mongo import COLLECTIONS, get_db


def ensure_collections_and_indexes(db=None):
    """Create all 24 collections and enforce required unique constraints and indexes."""
    if db is None:
        db = get_db()

    existing = set(db.list_collection_names())
    for name in COLLECTIONS:
        if name not in existing:
            try:
                db.create_collection(name)
            except PyMongoError:
                pass

    index_specs = {
        "users": [
            IndexModel([("email", ASCENDING)], unique=True, name="uniq_users_email"),
            IndexModel([("username", ASCENDING)], unique=True, name="uniq_users_username"),
            IndexModel([("role", ASCENDING), ("is_active", ASCENDING)], name="idx_users_role_active"),
        ],
        "sessions": [
            IndexModel([("session_key", ASCENDING)], unique=True, name="uniq_sessions_key"),
            IndexModel([("expire_date", ASCENDING)], expireAfterSeconds=0, name="ttl_sessions_expire"),
        ],
        "students": [
            IndexModel([("student_id", ASCENDING)], unique=True, name="uniq_students_id"),
            IndexModel([("user_id", ASCENDING)], unique=True, name="uniq_students_user"),
            IndexModel([("department_id", ASCENDING), ("course_id", ASCENDING), ("semester", ASCENDING)], name="idx_students_academic"),
        ],
        "faculty": [
            IndexModel([("employee_id", ASCENDING)], unique=True, name="uniq_faculty_emp"),
            IndexModel([("user_id", ASCENDING)], unique=True, name="uniq_faculty_user"),
            IndexModel([("department_id", ASCENDING)], name="idx_faculty_dept"),
        ],
        "departments": [
            IndexModel([("code", ASCENDING)], unique=True, name="uniq_departments_code"),
            IndexModel([("name", ASCENDING)], unique=True, name="uniq_departments_name"),
        ],
        "courses": [
            IndexModel([("code", ASCENDING)], unique=True, name="uniq_courses_code"),
            IndexModel([("department_id", ASCENDING)], name="idx_courses_dept"),
        ],
        "subjects": [
            IndexModel([("code", ASCENDING)], unique=True, name="uniq_subjects_code"),
            IndexModel([("course_id", ASCENDING), ("semester", ASCENDING)], name="idx_subjects_course_sem"),
            IndexModel([("faculty_id", ASCENDING)], name="idx_subjects_faculty"),
        ],
        "admissions": [
            IndexModel([("application_number", ASCENDING)], unique=True, name="uniq_admissions_app_no"),
            IndexModel([("status", ASCENDING), ("created_at", DESCENDING)], name="idx_admissions_status"),
            IndexModel([("email", ASCENDING)], name="idx_admissions_email"),
        ],
        "attendance": [
            IndexModel(
                [("student_id", ASCENDING), ("subject_id", ASCENDING), ("date", ASCENDING)],
                unique=True,
                name="uniq_attendance_student_subject_date",
            ),
            IndexModel([("subject_id", ASCENDING), ("date", DESCENDING)], name="idx_attendance_subject_date"),
            IndexModel([("student_id", ASCENDING), ("date", DESCENDING)], name="idx_attendance_student_date"),
        ],
        "examinations": [
            IndexModel([("exam_code", ASCENDING)], unique=True, name="uniq_exams_code"),
            IndexModel([("course_id", ASCENDING), ("semester", ASCENDING)], name="idx_exams_course_sem"),
        ],
        "results": [
            IndexModel(
                [("examination_id", ASCENDING), ("student_id", ASCENDING), ("subject_id", ASCENDING)],
                unique=True,
                name="uniq_results_exam_student_subject",
            ),
            IndexModel([("student_id", ASCENDING)], name="idx_results_student"),
        ],
        "fees": [
            IndexModel([("invoice_number", ASCENDING)], unique=True, name="uniq_fees_invoice"),
            IndexModel([("student_id", ASCENDING), ("status", ASCENDING)], name="idx_fees_student_status"),
        ],
        "payments": [
            IndexModel([("receipt_number", ASCENDING)], unique=True, name="uniq_payments_receipt"),
            IndexModel([("student_id", ASCENDING), ("paid_at", DESCENDING)], name="idx_payments_student_date"),
            IndexModel([("fee_id", ASCENDING)], name="idx_payments_fee"),
        ],
        "timetable": [
            IndexModel([("course_id", ASCENDING), ("semester", ASCENDING), ("day_of_week", ASCENDING)], name="idx_timetable_course_sem_day"),
            IndexModel([("faculty_id", ASCENDING), ("day_of_week", ASCENDING)], name="idx_timetable_faculty_day"),
        ],
        "assignments": [
            IndexModel([("subject_id", ASCENDING), ("due_date", ASCENDING)], name="idx_assignments_subject_due"),
            IndexModel([("faculty_id", ASCENDING)], name="idx_assignments_faculty"),
        ],
        "submissions": [
            IndexModel(
                [("assignment_id", ASCENDING), ("student_id", ASCENDING)],
                unique=True,
                name="uniq_submissions_assign_student",
            ),
            IndexModel([("student_id", ASCENDING)], name="idx_submissions_student"),
        ],
        "study_materials": [
            IndexModel([("subject_id", ASCENDING), ("created_at", DESCENDING)], name="idx_materials_subject"),
            IndexModel([("course_id", ASCENDING), ("semester", ASCENDING)], name="idx_materials_course_sem"),
        ],
        "books": [
            IndexModel([("isbn", ASCENDING)], unique=True, name="uniq_books_isbn"),
            IndexModel([("category", ASCENDING), ("title", ASCENDING)], name="idx_books_cat_title"),
        ],
        "library_transactions": [
            IndexModel([("book_id", ASCENDING), ("status", ASCENDING)], name="idx_lib_tx_book_status"),
            IndexModel([("user_id", ASCENDING), ("status", ASCENDING)], name="idx_lib_tx_user_status"),
            IndexModel([("due_date", ASCENDING)], name="idx_lib_tx_due"),
        ],
        "leave_requests": [
            IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="idx_leave_user"),
            IndexModel([("status", ASCENDING), ("role", ASCENDING)], name="idx_leave_status_role"),
        ],
        "announcements": [
            IndexModel([("target_role", ASCENDING), ("created_at", DESCENDING)], name="idx_announcements_role_date"),
        ],
        "notifications": [
            IndexModel([("user_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)], name="idx_notifications_user_read"),
        ],
        "events": [
            IndexModel([("event_date", ASCENDING)], name="idx_events_date"),
            IndexModel([("category", ASCENDING)], name="idx_events_category"),
        ],
        "contact_messages": [
            IndexModel([("status", ASCENDING), ("created_at", DESCENDING)], name="idx_contact_status_date"),
        ],
    }

    for col_name, models in index_specs.items():
        if models:
            db[col_name].create_indexes(models)
