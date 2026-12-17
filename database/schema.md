# CampusNexus MongoDB Database Schema (`campusnexus_db`)

All persistent application data is stored in **MongoDB** (`campusnexus_db`) across **24 collections**, using PyMongo with `ObjectId` relationships, unique constraints, TTL expiration, and query indexes defined in [database/indexes.py](file:///d:/project/CampusNexus/database/indexes.py).

---

## Entity-Relationship Overview

```mermaid
erDiagram
    users ||--o| students : "user_id"
    users ||--o| faculty : "user_id"
    users ||--o{ notifications : "user_id"
    users ||--o{ leave_requests : "user_id"
    users ||--o{ library_transactions : "user_id"

    departments ||--o{ courses : "department_id"
    departments ||--o{ faculty : "department_id"
    departments ||--o{ students : "department_id"

    courses ||--o{ subjects : "course_id"
    courses ||--o{ students : "course_id"
    courses ||--o{ timetable : "course_id"
    courses ||--o{ examinations : "course_id"

    faculty ||--o{ subjects : "faculty_id"
    faculty ||--o{ assignments : "faculty_id"
    faculty ||--o{ study_materials : "faculty_id"

    students ||--o{ attendance : "student_id"
    students ||--o{ results : "student_id"
    students ||--o{ fees : "student_id"
    students ||--o{ payments : "student_id"
    students ||--o{ submissions : "student_id"

    subjects ||--o{ attendance : "subject_id"
    subjects ||--o{ results : "subject_id"
    subjects ||--o{ assignments : "subject_id"
    subjects ||--o{ study_materials : "subject_id"

    examinations ||--o{ results : "examination_id"
    fees ||--o{ payments : "fee_id"
    assignments ||--o{ submissions : "assignment_id"
    books ||--o{ library_transactions : "book_id"
```

---

## Collection Schemas (24 Collections)

### 1. `users`
Authentication accounts and RBAC permissions for Admin, Faculty, and Students.
- `_id`: `ObjectId` (PK)
- `username`: `string` (**unique**)
- `email`: `string` (**unique**, lowercase)
- `full_name`: `string`
- `role`: `string` (`"admin" | "faculty" | "student"`)
- `password_hash`: `string` (bcrypt hash)
- `permissions`: `array[string]` (e.g. `export_reports`, `manage_admissions`, `manage_fees`, `manage_library`, `publish_announcements`, `manage_exams`)
- `is_active`: `boolean`
- `avatar_url`: `string`
- `last_login`: `datetime` (optional)
- `created_at`: `datetime`
- `updated_at`: `datetime`
- **Indexes**: `uniq_users_email` (`email`), `uniq_users_username` (`username`), `idx_users_role_active` (`role`, `is_active`)

### 2. `sessions`
Custom Django MongoDB-backed sessions (`accounts.session_backend`) and TTL login rate-limit records.
- `_id`: `ObjectId` (PK)
- `session_key`: `string` (**unique**)
- `session_data`: `string` (encoded session payload; omitted on rate-limit records)
- `type`: `string` (optional `"rate_limit"` for IP/identifier throttling)
- `attempts`: `int` (optional, for rate-limit records)
- `expire_date`: `datetime` (**TTL index**, `expireAfterSeconds=0`)
- `updated_at`: `datetime`
- **Indexes**: `uniq_sessions_key` (`session_key`), `ttl_sessions_expire` (`expire_date`)

### 3. `students`
Enrolled student academic profiles.
- `_id`: `ObjectId` (PK)
- `student_id`: `string` (**unique**, e.g. `CN2026CSE001`)
- `user_id`: `ObjectId` -> `users._id` (**unique**)
- `full_name`: `string`
- `email`: `string`
- `phone`: `string`
- `dob`: `string` (`YYYY-MM-DD`)
- `gender`: `string`
- `address`: `string`
- `guardian_name`: `string`
- `guardian_phone`: `string`
- `department_id`: `ObjectId` -> `departments._id`
- `course_id`: `ObjectId` -> `courses._id`
- `semester`: `int` (1–12)
- `batch_year`: `int`
- `enrollment_status`: `string` (`"active" | "inactive" | "graduated"`)
- `avatar_url`: `string`
- `created_at`: `datetime`
- `updated_at`: `datetime` (optional)
- **Indexes**: `uniq_students_id` (`student_id`), `uniq_students_user` (`user_id`), `idx_students_academic` (`department_id`, `course_id`, `semester`)

### 4. `faculty`
Faculty profiles and department assignments.
- `_id`: `ObjectId` (PK)
- `employee_id`: `string` (**unique**, e.g. `FAC2026001`)
- `user_id`: `ObjectId` -> `users._id` (**unique**)
- `full_name`: `string`
- `email`: `string`
- `phone`: `string`
- `department_id`: `ObjectId` -> `departments._id`
- `designation`: `string`
- `qualification`: `string`
- `specialization`: `string`
- `experience_years`: `int`
- `avatar_url`: `string`
- `created_at`: `datetime`
- `updated_at`: `datetime` (optional)
- **Indexes**: `uniq_faculty_emp` (`employee_id`), `uniq_faculty_user` (`user_id`), `idx_faculty_dept` (`department_id`)

### 5. `departments`
Academic departments.
- `_id`: `ObjectId` (PK)
- `name`: `string` (**unique**)
- `code`: `string` (**unique**, uppercase e.g. `CSE`)
- `hod_name`: `string`
- `established_year`: `int`
- `description`: `string`
- `created_at`: `datetime`
- **Indexes**: `uniq_departments_code` (`code`), `uniq_departments_name` (`name`)

### 6. `courses`
Degree programs offered by departments.
- `_id`: `ObjectId` (PK)
- `name`: `string`
- `code`: `string` (**unique**, e.g. `BTECH-CSE`)
- `department_id`: `ObjectId` -> `departments._id`
- `duration_years`: `int`
- `total_semesters`: `int`
- `tuition_fee`: `number`
- `description`: `string`
- `created_at`: `datetime`
- **Indexes**: `uniq_courses_code` (`code`), `idx_courses_dept` (`department_id`)

### 7. `subjects`
Course subjects assigned to semesters and instructors.
- `_id`: `ObjectId` (PK)
- `name`: `string`
- `code`: `string` (**unique**, e.g. `CS301`)
- `course_id`: `ObjectId` -> `courses._id`
- `department_id`: `ObjectId` -> `departments._id`
- `faculty_id`: `ObjectId | null` -> `faculty._id`
- `semester`: `int`
- `credits`: `int`
- `created_at`: `datetime`
- **Indexes**: `uniq_subjects_code` (`code`), `idx_subjects_course_sem` (`course_id`, `semester`), `idx_subjects_faculty` (`faculty_id`)

### 8. `admissions`
Online admission applications submitted on the public portal.
- `_id`: `ObjectId` (PK)
- `application_number`: `string` (**unique**, e.g. `ADM-2026-10421`)
- `full_name`: `string`
- `email`: `string`
- `phone`: `string`
- `dob`: `string`
- `gender`: `string`
- `address`: `string`
- `guardian_name`: `string`
- `guardian_phone`: `string`
- `course_id`: `ObjectId` -> `courses._id`
- `department_id`: `ObjectId` -> `departments._id`
- `course_name`: `string`
- `previous_school`: `string`
- `previous_percentage`: `float`
- `statement`: `string`
- `status`: `string` (`"pending" | "approved" | "rejected"`)
- `remarks`: `string`
- `generated_student_id`: `string` (set upon approval)
- `reviewed_by`: `string` (optional)
- `created_at`: `datetime`
- `updated_at`: `datetime`
- **Indexes**: `uniq_admissions_app_no` (`application_number`), `idx_admissions_status` (`status`, `created_at`), `idx_admissions_email` (`email`)

### 9. `attendance`
Daily subject-wise student attendance records.
- `_id`: `ObjectId` (PK)
- `student_id`: `ObjectId` -> `students._id`
- `subject_id`: `ObjectId` -> `subjects._id`
- `course_id`: `ObjectId` -> `courses._id`
- `semester`: `int`
- `date`: `string` (`YYYY-MM-DD`)
- `status`: `string` (`"present" | "absent" | "late"`)
- `remarks`: `string`
- `marked_by`: `ObjectId` -> `users._id`
- `marked_by_name`: `string`
- `created_at`: `datetime`
- `updated_at`: `datetime`
- **Indexes**: `uniq_attendance_student_subject_date` (`student_id`, `subject_id`, `date`), `idx_attendance_subject_date` (`subject_id`, `date`), `idx_attendance_student_date` (`student_id`, `date`)

### 10. `examinations`
Scheduled examinations.
- `_id`: `ObjectId` (PK)
- `title`: `string`
- `exam_code`: `string` (**unique**, e.g. `EXM-2026-MID`)
- `exam_type`: `string` (`"Midterm" | "End-Semester" | "Practical"`)
- `course_id`: `ObjectId` -> `courses._id`
- `subject_id`: `ObjectId | null` -> `subjects._id`
- `semester`: `int`
- `exam_date`: `string` (`YYYY-MM-DD`)
- `max_marks`: `int`
- `created_at`: `datetime`
- **Indexes**: `uniq_exams_code` (`exam_code`), `idx_exams_course_sem` (`course_id`, `semester`)

### 11. `results`
Student marks, computed percentages, letter grades, and GPA points.
- `_id`: `ObjectId` (PK)
- `examination_id`: `ObjectId` -> `examinations._id`
- `student_id`: `ObjectId` -> `students._id`
- `subject_id`: `ObjectId` -> `subjects._id`
- `course_id`: `ObjectId` -> `courses._id`
- `semester`: `int`
- `credits`: `int`
- `marks_obtained`: `float`
- `max_marks`: `float`
- `percentage`: `float`
- `grade`: `string` (`"O" | "A+" | "A" | "B+" | "B" | "C" | "F"`)
- `grade_points`: `float` (0.0–10.0)
- `status`: `string` (`"Pass" | "Fail"`)
- `remarks`: `string`
- `graded_by`: `ObjectId` -> `users._id`
- `created_at`: `datetime`
- `updated_at`: `datetime`
- **Indexes**: `uniq_results_exam_student_subject` (`examination_id`, `student_id`, `subject_id`), `idx_results_student` (`student_id`)

### 12. `fees`
Student fee invoices.
- `_id`: `ObjectId` (PK)
- `invoice_number`: `string` (**unique**, e.g. `INV-2026-CN2026CSE001`)
- `student_id`: `ObjectId` -> `students._id`
- `student_code`: `string`
- `title`: `string`
- `semester`: `int`
- `amount`: `float`
- `paid_amount`: `float`
- `due_date`: `string` (`YYYY-MM-DD`)
- `status`: `string` (`"pending" | "partial" | "paid"`)
- `created_at`: `datetime`
- `updated_at`: `datetime` (optional)
- **Indexes**: `uniq_fees_invoice` (`invoice_number`), `idx_fees_student_status` (`student_id`, `status`)

### 13. `payments`
Recorded fee payment transactions and receipt metadata.
- `_id`: `ObjectId` (PK)
- `receipt_number`: `string` (**unique**, e.g. `RCP-2026-10000`)
- `fee_id`: `ObjectId` -> `fees._id`
- `invoice_number`: `string`
- `student_id`: `ObjectId` -> `students._id`
- `student_code`: `string`
- `amount`: `float`
- `payment_method`: `string`
- `reference_no`: `string`
- `recorded_by`: `string`
- `paid_at`: `datetime`
- `paid_month`: `string` (`YYYY-MM`)
- **Indexes**: `uniq_payments_receipt` (`receipt_number`), `idx_payments_student_date` (`student_id`, `paid_at`), `idx_payments_fee` (`fee_id`)

### 14. `timetable`
Weekly class schedule slots.
- `_id`: `ObjectId` (PK)
- `course_id`: `ObjectId` -> `courses._id`
- `subject_id`: `ObjectId` -> `subjects._id`
- `faculty_id`: `ObjectId | null` -> `faculty._id`
- `semester`: `int`
- `day_of_week`: `string` (`Monday`–`Saturday`)
- `start_time`: `string` (`HH:MM`)
- `end_time`: `string` (`HH:MM`)
- `room`: `string`
- `created_at`: `datetime`
- **Indexes**: `idx_timetable_course_sem_day` (`course_id`, `semester`, `day_of_week`), `idx_timetable_faculty_day` (`faculty_id`, `day_of_week`)

### 15. `assignments`
Faculty-published coursework assignments.
- `_id`: `ObjectId` (PK)
- `title`: `string`
- `description`: `string`
- `subject_id`: `ObjectId` -> `subjects._id`
- `course_id`: `ObjectId` -> `courses._id`
- `semester`: `int`
- `faculty_id`: `ObjectId` -> `faculty._id`
- `due_date`: `string` (`YYYY-MM-DD`)
- `max_marks`: `int`
- `created_at`: `datetime`
- **Indexes**: `idx_assignments_subject_due` (`subject_id`, `due_date`), `idx_assignments_faculty` (`faculty_id`)

### 16. `submissions`
Student assignment submissions and grades.
- `_id`: `ObjectId` (PK)
- `assignment_id`: `ObjectId` -> `assignments._id`
- `student_id`: `ObjectId` -> `students._id`
- `student_code`: `string`
- `student_name`: `string`
- `notes`: `string`
- `file_path`: `string`
- `original_filename`: `string`
- `is_late`: `boolean`
- `status`: `string` (`"submitted" | "graded"`)
- `marks_awarded`: `float | null`
- `feedback`: `string`
- `submitted_at`: `datetime`
- `graded_at`: `datetime` (optional)
- **Indexes**: `uniq_submissions_assign_student` (`assignment_id`, `student_id`), `idx_submissions_student` (`student_id`)

### 17. `study_materials`
Uploaded lecture notes and reference files.
- `_id`: `ObjectId` (PK)
- `title`: `string`
- `description`: `string`
- `subject_id`: `ObjectId` -> `subjects._id`
- `course_id`: `ObjectId` -> `courses._id`
- `semester`: `int`
- `faculty_id`: `ObjectId | null` -> `faculty._id`
- `uploaded_by_name`: `string`
- `file_path`: `string`
- `original_filename`: `string`
- `created_at`: `datetime`
- **Indexes**: `idx_materials_subject` (`subject_id`, `created_at`), `idx_materials_course_sem` (`course_id`, `semester`)

### 18. `books`
Library book inventory.
- `_id`: `ObjectId` (PK)
- `title`: `string`
- `author`: `string`
- `isbn`: `string` (**unique**)
- `category`: `string`
- `total_copies`: `int`
- `available_copies`: `int`
- `shelf_location`: `string`
- `created_at`: `datetime`
- **Indexes**: `uniq_books_isbn` (`isbn`), `idx_books_cat_title` (`category`, `title`)

### 19. `library_transactions`
Library book borrow/return logs and overdue fine tracking.
- `_id`: `ObjectId` (PK)
- `book_id`: `ObjectId` -> `books._id`
- `book_title`: `string`
- `isbn`: `string`
- `user_id`: `ObjectId` -> `users._id`
- `borrower_name`: `string`
- `borrower_role`: `string` (`"student" | "faculty"`)
- `issue_date`: `string` (`YYYY-MM-DD`)
- `due_date`: `string` (`YYYY-MM-DD`)
- `return_date`: `string`
- `fine_amount`: `number`
- `status`: `string` (`"issued" | "returned"`)
- `created_at`: `datetime`
- `updated_at`: `datetime` (optional)
- **Indexes**: `idx_lib_tx_book_status` (`book_id`, `status`), `idx_lib_tx_user_status` (`user_id`, `status`), `idx_lib_tx_due` (`due_date`)

### 20. `leave_requests`
Student and faculty leave applications.
- `_id`: `ObjectId` (PK)
- `user_id`: `ObjectId` -> `users._id`
- `applicant_name`: `string`
- `role`: `string` (`"student" | "faculty"`)
- `department_id`: `ObjectId | null` -> `departments._id`
- `leave_type`: `string`
- `start_date`: `string` (`YYYY-MM-DD`)
- `end_date`: `string` (`YYYY-MM-DD`)
- `reason`: `string`
- `status`: `string` (`"pending" | "approved" | "rejected"`)
- `reviewed_by`: `string`
- `remarks`: `string`
- `created_at`: `datetime`
- `reviewed_at`: `datetime` (optional)
- **Indexes**: `idx_leave_user` (`user_id`, `created_at`), `idx_leave_status_role` (`status`, `role`)

### 21. `announcements`
Public and role-targeted campus notices.
- `_id`: `ObjectId` (PK)
- `title`: `string`
- `content`: `string`
- `target_role`: `string` (`"all" | "student" | "faculty" | "admin"`)
- `priority`: `string` (`"normal" | "important" | "urgent"`)
- `author_id`: `ObjectId` -> `users._id`
- `author_name`: `string`
- `author_role`: `string`
- `is_public`: `boolean`
- `created_at`: `datetime`
- **Indexes**: `idx_announcements_role_date` (`target_role`, `created_at`)

### 22. `notifications`
Per-user notification center items.
- `_id`: `ObjectId` (PK)
- `user_id`: `ObjectId` -> `users._id`
- `title`: `string`
- `message`: `string`
- `category`: `string` (`"info" | "warning" | "announcement" | "assignment" | "result" | "fee" | "library" | "leave"`)
- `link`: `string`
- `is_read`: `boolean`
- `created_at`: `datetime`
- **Indexes**: `idx_notifications_user_read` (`user_id`, `is_read`, `created_at`)

### 23. `events`
Public and calendar campus events.
- `_id`: `ObjectId` (PK)
- `title`: `string`
- `category`: `string`
- `event_date`: `string` (`YYYY-MM-DD`)
- `venue`: `string`
- `description`: `string`
- `created_at`: `datetime`
- **Indexes**: `idx_events_date` (`event_date`), `idx_events_category` (`category`)

### 24. `contact_messages`
Submissions from the public Contact Us form and `/api/contact/`.
- `_id`: `ObjectId` (PK)
- `name`: `string`
- `email`: `string`
- `subject`: `string`
- `message`: `string`
- `status`: `string` (`"unread" | "read"`)
- `created_at`: `datetime`
- **Indexes**: `idx_contact_status_date` (`status`, `created_at`)
