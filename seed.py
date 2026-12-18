"""Database initialization and realistic fictional demo data seeder for CampusNexus."""

import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import random

from accounts.auth import hash_password
from database.indexes import ensure_collections_and_indexes
from database.mongo import COLLECTIONS, get_db
from examinations.services import compute_grade


def _ensure_sample_files():
    """Create sample downloadable study material and assignment files in media/."""
    media_root = Path(__file__).resolve().parent / "media"
    mat_dir = media_root / "materials"
    ass_dir = media_root / "assignments"
    mat_dir.mkdir(parents=True, exist_ok=True)
    ass_dir.mkdir(parents=True, exist_ok=True)

    sample_notes = mat_dir / "ds_algorithms_lecture_notes.txt"
    if not sample_notes.exists():
        sample_notes.write_text(
            "CampusNexus Institute of Technology\n"
            "CS301 - Data Structures & Algorithms\n"
            "Module 1: Asymptotic Analysis, Trees, Graphs, and Dynamic Programming.\n",
            encoding="utf-8",
        )

    sample_ai = mat_dir / "machine_learning_handbook.txt"
    if not sample_ai.exists():
        sample_ai.write_text(
            "CampusNexus Institute of Technology\n"
            "AI401 - Applied Machine Learning\n"
            "Supervised Learning, Gradient Descent, Regularization, and Evaluation Metrics.\n",
            encoding="utf-8",
        )

    sample_sub = ass_dir / "aarav_lab1_solution.txt"
    if not sample_sub.exists():
        sample_sub.write_text(
            "Student Submission: Aarav Sharma\n"
            "Balanced Binary Search Tree implementation and complexity proof.\n",
            encoding="utf-8",
        )


def seed_database(reset: bool = True):
    """Populate campusnexus_db with all 24 collections and realistic demo records."""
    db = get_db()
    if reset:
        for name in COLLECTIONS:
            db[name].drop()

    ensure_collections_and_indexes(db)
    _ensure_sample_files()
    now = datetime.now(timezone.utc)

    # 1. Departments
    dept_specs = [
        {
            "name": "Computer Science & Engineering",
            "code": "CSE",
            "hod_name": "Dr. Elena Vance",
            "established_year": 2006,
            "description": "Focuses on algorithms, distributed systems, cloud architecture, and software engineering.",
            "created_at": now,
        },
        {
            "name": "Artificial Intelligence & Data Science",
            "code": "AIDS",
            "hod_name": "Dr. Marcus Chen",
            "established_year": 2018,
            "description": "Specializes in deep learning, NLP, big data analytics, and intelligent robotics.",
            "created_at": now,
        },
        {
            "name": "Electronics & Communication",
            "code": "ECE",
            "hod_name": "Dr. Priya Nair",
            "established_year": 2008,
            "description": "Covers VLSI design, embedded systems, IoT networks, and signal processing.",
            "created_at": now,
        },
        {
            "name": "School of Management & Tech",
            "code": "MGMT",
            "hod_name": "Prof. David Sterling",
            "established_year": 2012,
            "description": "Blends technology leadership, product strategy, and financial analytics.",
            "created_at": now,
        },
    ]
    dept_ids = {}
    for d in dept_specs:
        res = db.departments.insert_one(d)
        dept_ids[d["code"]] = res.inserted_id

    # 2. Courses
    course_specs = [
        {
            "name": "B.Tech in Computer Science & Engineering",
            "code": "BTECH-CSE",
            "department_id": dept_ids["CSE"],
            "duration_years": 4,
            "total_semesters": 8,
            "tuition_fee": 145000,
            "description": "Core computer science degree covering systems, databases, security, and full-stack engineering.",
            "created_at": now,
        },
        {
            "name": "B.Tech in Artificial Intelligence & Data Science",
            "code": "BTECH-AI",
            "department_id": dept_ids["AIDS"],
            "duration_years": 4,
            "total_semesters": 8,
            "tuition_fee": 160000,
            "description": "Hands-on undergraduate program in machine learning, neural architectures, and data engineering.",
            "created_at": now,
        },
        {
            "name": "B.Tech in Electronics & IoT Systems",
            "code": "BTECH-ECE",
            "department_id": dept_ids["ECE"],
            "duration_years": 4,
            "total_semesters": 8,
            "tuition_fee": 135000,
            "description": "Hardware-software co-design, microcontrollers, VLSI, and wireless sensor networks.",
            "created_at": now,
        },
        {
            "name": "MBA in Technology Management",
            "code": "MBA-TECH",
            "department_id": dept_ids["MGMT"],
            "duration_years": 2,
            "total_semesters": 4,
            "tuition_fee": 185000,
            "description": "Executive business program for product managers and engineering leaders.",
            "created_at": now,
        },
    ]
    course_ids = {}
    for c in course_specs:
        res = db.courses.insert_one(c)
        course_ids[c["code"]] = res.inserted_id

    # 3. Admin Users
    admin_uid = db.users.insert_one(
        {
            "username": "admin",
            "email": "admin@campusnexus.edu",
            "full_name": "Dr. Evelyn Harper",
            "role": "admin",
            "password_hash": hash_password("Admin@123"),
            "permissions": [
                "export_reports",
                "manage_admissions",
                "manage_fees",
                "manage_library",
                "publish_announcements",
                "manage_exams",
            ],
            "is_active": True,
            "avatar_url": "",
            "created_at": now,
            "updated_at": now,
        }
    ).inserted_id
    db.users.insert_one(
        {
            "username": "sarang",
            "email": "saranggamer88@gmail.com",
            "full_name": "Sarang Maluskar",
            "role": "admin",
            "password_hash": hash_password("Admin@123"),
            "permissions": [
                "export_reports",
                "manage_admissions",
                "manage_fees",
                "manage_library",
                "publish_announcements",
                "manage_exams",
            ],
            "is_active": True,
            "avatar_url": "",
            "created_at": now,
            "updated_at": now,
        }
    )

    # 4. Faculty Users & Profiles
    faculty_specs = [
        ("prof_elena", "faculty@campusnexus.edu", "Dr. Elena Vance", "CSE", "FAC2026001", "Professor & HOD", "Ph.D. in Distributed Systems", "Cloud Computing & Algorithms", 14),
        ("prof_marcus", "marcus.chen@campusnexus.edu", "Dr. Marcus Chen", "AIDS", "FAC2026002", "Associate Professor", "Ph.D. in Machine Learning", "Deep Learning & Computer Vision", 11),
        ("prof_priya", "priya.nair@campusnexus.edu", "Dr. Priya Nair", "ECE", "FAC2026003", "Professor", "Ph.D. in VLSI", "Embedded IoT & Signal Processing", 13),
        ("prof_david", "david.sterling@campusnexus.edu", "Prof. David Sterling", "MGMT", "FAC2026004", "Assistant Professor", "MBA, Ph.D.", "Product Strategy & FinTech", 9),
    ]
    faculty_oids = {}
    faculty_user_oids = {}
    for uname, email, fname, dcode, emp_id, desig, qual, spec, exp in faculty_specs:
        uid = db.users.insert_one(
            {
                "username": uname,
                "email": email,
                "full_name": fname,
                "role": "faculty",
                "password_hash": hash_password("Faculty@123"),
                "permissions": ["publish_announcements", "export_reports"],
                "is_active": True,
                "avatar_url": "",
                "created_at": now,
                "updated_at": now,
            }
        ).inserted_id
        fid = db.faculty.insert_one(
            {
                "employee_id": emp_id,
                "user_id": uid,
                "full_name": fname,
                "email": email,
                "phone": "+1 555 210 8800",
                "department_id": dept_ids[dcode],
                "designation": desig,
                "qualification": qual,
                "specialization": spec,
                "experience_years": exp,
                "avatar_url": "",
                "created_at": now,
            }
        ).inserted_id
        faculty_oids[emp_id] = fid
        faculty_user_oids[emp_id] = uid

    # 5. Subjects
    subject_specs = [
        ("Data Structures & Algorithms", "CS301", "BTECH-CSE", "CSE", "FAC2026001", 3, 4),
        ("Database Management Systems", "CS302", "BTECH-CSE", "CSE", "FAC2026001", 3, 4),
        ("Operating Systems", "CS303", "BTECH-CSE", "CSE", "FAC2026001", 3, 3),
        ("Applied Machine Learning", "AI301", "BTECH-AI", "AIDS", "FAC2026002", 3, 4),
        ("Deep Neural Networks", "AI302", "BTECH-AI", "AIDS", "FAC2026002", 3, 4),
        ("Embedded IoT Architecture", "EC301", "BTECH-ECE", "ECE", "FAC2026003", 3, 4),
        ("Digital Signal Processing", "EC302", "BTECH-ECE", "ECE", "FAC2026003", 3, 3),
        ("Product Analytics & Strategy", "MG201", "MBA-TECH", "MGMT", "FAC2026004", 2, 4),
    ]
    subject_ids = {}
    for name, code, ccode, dcode, emp, sem, credits in subject_specs:
        sid = db.subjects.insert_one(
            {
                "name": name,
                "code": code,
                "course_id": course_ids[ccode],
                "department_id": dept_ids[dcode],
                "faculty_id": faculty_oids[emp],
                "semester": sem,
                "credits": credits,
                "created_at": now,
            }
        ).inserted_id
        subject_ids[code] = sid

    # 6. Students (50 realistic student records across all departments)
    student_password_hash = hash_password("Student@123")
    indian_names = [
        ("Aarav Sharma", "Male", "student@campusnexus.edu"),
        ("Ananya Iyer", "Female", "ananya.iyer@campusnexus.edu"),
        ("Rohan Kulkarni", "Male", "rohan.kulkarni@campusnexus.edu"),
        ("Diya Nair", "Female", "diya.nair@campusnexus.edu"),
        ("Vivaan Patel", "Male", "vivaan.patel@campusnexus.edu"),
        ("Ishita Verma", "Female", "ishita.verma@campusnexus.edu"),
        ("Aditya Deshmukh", "Male", "aditya.deshmukh@campusnexus.edu"),
        ("Kavya Menon", "Female", "kavya.menon@campusnexus.edu"),
        ("Arjun Reddy", "Male", "arjun.reddy@campusnexus.edu"),
        ("Meera Joshi", "Female", "meera.joshi@campusnexus.edu"),
        ("Siddharth Gupta", "Male", "siddharth.gupta@campusnexus.edu"),
        ("Neha Choudhary", "Female", "neha.choudhary@campusnexus.edu"),
        ("Kabir Malhotra", "Male", "kabir.malhotra@campusnexus.edu"),
        ("Pooja Bansal", "Female", "pooja.bansal@campusnexus.edu"),
        ("Pranav Kapoor", "Male", "pranav.kapoor@campusnexus.edu"),
        ("Riya Sen", "Female", "riya.sen@campusnexus.edu"),
        ("Karan Mehta", "Male", "karan.mehta@campusnexus.edu"),
        ("Sneha Tiwari", "Female", "sneha.tiwari@campusnexus.edu"),
        ("Harshvardhan Rao", "Male", "harsh.rao@campusnexus.edu"),
        ("Tanvi Gokhale", "Female", "tanvi.gokhale@campusnexus.edu"),
        ("Yash Agarwal", "Male", "yash.agarwal@campusnexus.edu"),
        ("Aditi Mishra", "Female", "aditi.mishra@campusnexus.edu"),
        ("NikhilSaxena", "Male", "nikhil.saxena@campusnexus.edu"),
        ("Shreya Banerjee", "Female", "shreya.banerjee@campusnexus.edu"),
        ("Devansh Bhatia", "Male", "devansh.bhatia@campusnexus.edu"),
        ("Aishwarya Hegde", "Female", "aishwarya.hegde@campusnexus.edu"),
        ("Omkar Pawar", "Male", "omkar.pawar@campusnexus.edu"),
        ("Nandini Pillai", "Female", "nandini.pillai@campusnexus.edu"),
        ("Reyansh Khanna", "Male", "reyansh.khanna@campusnexus.edu"),
        ("Sanya Chatterjee", "Female", "sanya.chatterjee@campusnexus.edu"),
        ("Varun Shetty", "Male", "varun.shetty@campusnexus.edu"),
        ("Kriti Sinha", "Female", "kriti.sinha@campusnexus.edu"),
        ("Aryan Chauhan", "Male", "aryan.chauhan@campusnexus.edu"),
        ("Mansi Kulkarni", "Female", "mansi.kulkarni@campusnexus.edu"),
        ("Tushar Deshpande", "Male", "tushar.deshpande@campusnexus.edu"),
        ("Pallavi Sawant", "Female", "pallavi.sawant@campusnexus.edu"),
        ("Manav Rathi", "Male", "manav.rathi@campusnexus.edu"),
        ("Bhavna Solanki", "Female", "bhavna.solanki@campusnexus.edu"),
        ("Rishabh Jain", "Male", "rishabh.jain@campusnexus.edu"),
        ("Garima Thakur", "Female", "garima.thakur@campusnexus.edu"),
        ("Mayank Dubey", "Male", "mayank.dubey@campusnexus.edu"),
        ("Zoya Khan", "Female", "zoya.khan@campusnexus.edu"),
        ("Samarth Patil", "Male", "samarth.patil@campusnexus.edu"),
        ("Nidhi Upadhyay", "Female", "nidhi.upadhyay@campusnexus.edu"),
        ("Akash Bhardwaj", "Male", "akash.bhardwaj@campusnexus.edu"),
        ("Ritika Ghosh", "Female", "ritika.ghosh@campusnexus.edu"),
        ("Chirag Vyas", "Male", "chirag.vyas@campusnexus.edu"),
        ("Simran Kaur", "Female", "simran.kaur@campusnexus.edu"),
        ("Vedant Gokhale", "Male", "vedant.gokhale@campusnexus.edu"),
        ("maya_lin", "Female", "maya.lin@campusnexus.edu"),
    ]
    # Clean display name for entry 23 & 50
    indian_names[22] = ("Nikhil Saxena", "Male", "nikhil.saxena@campusnexus.edu")
    indian_names[49] = ("Maya Lin", "Female", "maya.lin@campusnexus.edu")

    cities = ["Pune, Maharashtra", "Bengaluru, Karnataka", "Mumbai, Maharashtra", "Hyderabad, Telangana", "New Delhi, Delhi", "Chennai, Tamil Nadu", "Ahmedabad, Gujarat"]
    program_distribution = (
        [("BTECH-CSE", "CSE", 3)] * 18
        + [("BTECH-AI", "AIDS", 3)] * 14
        + [("BTECH-ECE", "ECE", 3)] * 10
        + [("MBA-TECH", "MGMT", 2)] * 8
    )

    student_records = []
    for idx, ((fname, gender, email), (ccode, dcode, sem)) in enumerate(zip(indian_names, program_distribution), start=1):
        uname = email.split("@")[0].replace(".", "_")
        if idx == 1:
            uname = "aarav_sharma"
        stu_id = f"CN2026{dcode[:3]}{idx:03d}"
        if ccode == "BTECH-CSE":
            stu_id = f"CN2026CSE{idx:03d}"
        elif ccode == "BTECH-AI":
            stu_id = f"CN2026AI{idx:03d}"
        elif ccode == "BTECH-ECE":
            stu_id = f"CN2026ECE{idx:03d}"
        else:
            stu_id = f"CN2026MBA{idx:03d}"

        uid = db.users.insert_one(
            {
                "username": uname,
                "email": email,
                "full_name": fname,
                "role": "student",
                "password_hash": student_password_hash,
                "permissions": [],
                "is_active": True,
                "avatar_url": "",
                "created_at": now,
                "updated_at": now,
            }
        ).inserted_id
        dob_year = 2004 + (idx % 3)
        dob_month = 1 + (idx % 12)
        dob_day = 1 + (idx % 27)
        soid = db.students.insert_one(
            {
                "student_id": stu_id,
                "user_id": uid,
                "full_name": fname,
                "email": email,
                "phone": f"+91 98{10000000 + idx * 71357:08d}"[:14],
                "dob": f"{dob_year}-{dob_month:02d}-{dob_day:02d}",
                "gender": gender,
                "address": f"{10 + idx} MG Road, {cities[idx % len(cities)]}",
                "guardian_name": f"Mr./Mrs. {fname.split()[-1]}",
                "guardian_phone": f"+91 97{20000000 + idx * 54321:08d}"[:14],
                "department_id": dept_ids[dcode],
                "course_id": course_ids[ccode],
                "semester": sem,
                "batch_year": 2025,
                "enrollment_status": "active",
                "avatar_url": "",
                "created_at": now,
            }
        ).inserted_id
        student_records.append(
            {"_id": soid, "user_id": uid, "student_id": stu_id, "full_name": fname, "course_code": ccode, "semester": sem}
        )

    primary_student = student_records[0]

    # 7. Timetable
    timetable_rows = [
        ("BTECH-CSE", "CS301", "FAC2026001", 3, "Monday", "09:00", "10:00", "CS-101"),
        ("BTECH-CSE", "CS302", "FAC2026001", 3, "Tuesday", "10:15", "11:15", "CS-102"),
        ("BTECH-CSE", "CS303", "FAC2026001", 3, "Wednesday", "11:30", "12:30", "CS-201"),
        ("BTECH-CSE", "CS301", "FAC2026001", 3, "Thursday", "09:00", "10:00", "CS-101"),
        ("BTECH-CSE", "CS302", "FAC2026001", 3, "Friday", "14:00", "15:00", "Lab-3"),
        ("BTECH-AI", "AI301", "FAC2026002", 3, "Monday", "10:30", "11:30", "AI-Lab"),
        ("BTECH-AI", "AI302", "FAC2026002", 3, "Wednesday", "09:30", "10:30", "AI-202"),
        ("BTECH-ECE", "EC301", "FAC2026003", 3, "Tuesday", "09:00", "10:00", "EC-105"),
    ]
    for ccode, scode, emp, sem, day, st, et, room in timetable_rows:
        db.timetable.insert_one(
            {
                "course_id": course_ids[ccode],
                "subject_id": subject_ids[scode],
                "faculty_id": faculty_oids[emp],
                "semester": sem,
                "day_of_week": day,
                "start_time": st,
                "end_time": et,
                "room": room,
                "created_at": now,
            }
        )

    # 8. Attendance (past 8 days)
    cse_students = [s for s in student_records if s["course_code"] == "BTECH-CSE"]
    for day_offset in range(1, 9):
        dt = (date.today() - timedelta(days=day_offset)).isoformat()
        for idx, stu in enumerate(cse_students):
            for scode in ("CS301", "CS302", "CS303"):
                # Give primary student 62.5% in CS303 to demonstrate low-attendance alert, high in CS301/CS302
                if stu["_id"] == primary_student["_id"] and scode == "CS303" and day_offset in (1, 2, 3):
                    status = "absent"
                elif stu["_id"] == primary_student["_id"]:
                    status = "present"
                else:
                    status = "absent" if (idx + day_offset) % 7 == 0 else ("late" if (idx + day_offset) % 9 == 0 else "present")

                db.attendance.insert_one(
                    {
                        "student_id": stu["_id"],
                        "subject_id": subject_ids[scode],
                        "course_id": course_ids["BTECH-CSE"],
                        "semester": 3,
                        "date": dt,
                        "status": status,
                        "remarks": "",
                        "marked_by": faculty_user_oids["FAC2026001"],
                        "marked_by_name": "Dr. Elena Vance",
                        "created_at": now,
                        "updated_at": now,
                    }
                )

    # 9. Examinations & Results
    exam_mid = db.examinations.insert_one(
        {
            "title": "Mid-Semester Examination 2026",
            "exam_code": "EXM-2026-MID",
            "exam_type": "Midterm",
            "course_id": course_ids["BTECH-CSE"],
            "subject_id": subject_ids["CS301"],
            "semester": 3,
            "exam_date": (date.today() + timedelta(days=12)).isoformat(),
            "max_marks": 100,
            "created_at": now,
        }
    ).inserted_id

    exam_final = db.examinations.insert_one(
        {
            "title": "End-Semester Assessment 2026",
            "exam_code": "EXM-2026-END",
            "exam_type": "End-Semester",
            "course_id": course_ids["BTECH-CSE"],
            "subject_id": subject_ids["CS302"],
            "semester": 3,
            "exam_date": (date.today() + timedelta(days=38)).isoformat(),
            "max_marks": 100,
            "created_at": now,
        }
    ).inserted_id

    sample_scores = [91, 84, 76, 68, 34]
    for idx, stu in enumerate(cse_students):
        for ex_id, scode in ((exam_mid, "CS301"), (exam_final, "CS302")):
            marks = 88 if (stu["_id"] == primary_student["_id"] and scode == "CS301") else (
                93 if stu["_id"] == primary_student["_id"] else sample_scores[(idx + (1 if scode == "CS302" else 0)) % len(sample_scores)]
            )
            grade, points, status = compute_grade(float(marks))
            db.results.insert_one(
                {
                    "examination_id": ex_id,
                    "student_id": stu["_id"],
                    "subject_id": subject_ids[scode],
                    "course_id": course_ids["BTECH-CSE"],
                    "semester": 3,
                    "credits": 4,
                    "marks_obtained": marks,
                    "max_marks": 100,
                    "percentage": float(marks),
                    "grade": grade,
                    "grade_points": points,
                    "status": status,
                    "remarks": "Well done" if status == "Pass" else "Needs remedial review",
                    "graded_by": faculty_user_oids["FAC2026001"],
                    "created_at": now,
                    "updated_at": now,
                }
            )

    # 10. Admissions
    admission_rows = [
        ("ADM-2026-10421", "Lucas Fernandez", "lucas.f@example.com", "BTECH-CSE", "CSE", 91.5, "pending"),
        ("ADM-2026-10422", "Nadia Kowalski", "nadia.k@example.com", "BTECH-AI", "AIDS", 94.2, "pending"),
        ("ADM-2026-10423", "Rohan Kulkarni", "rohan.k@example.com", "BTECH-ECE", "ECE", 86.0, "approved"),
        ("ADM-2026-10424", "Hannah Abbott", "hannah.a@example.com", "MBA-TECH", "MGMT", 72.4, "rejected"),
    ]
    for app_no, name, email, ccode, dcode, pct, st in admission_rows:
        db.admissions.insert_one(
            {
                "application_number": app_no,
                "full_name": name,
                "email": email,
                "phone": "+1 555 889 2311",
                "dob": "2006-02-14",
                "gender": "Prefer not to say",
                "address": "742 Evergreen Terrace",
                "guardian_name": "Parent",
                "guardian_phone": "+1 555 889 0000",
                "course_id": course_ids[ccode],
                "department_id": dept_ids[dcode],
                "course_name": next(c["name"] for c in course_specs if c["code"] == ccode),
                "previous_school": "Westlake Academy",
                "previous_percentage": pct,
                "statement": "Passionate about engineering and research.",
                "status": st,
                "remarks": "Awaiting review" if st == "pending" else f"Application {st}",
                "created_at": now,
                "updated_at": now,
            }
        )

    # 11. Fees & Payments in Indian Rupees (spread across months for Monthly Fee Collection chart)
    months = ["2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    sem_fee_map = {
        "BTECH-CSE": 72500.0,
        "BTECH-AI": 80000.0,
        "BTECH-ECE": 67500.0,
        "MBA-TECH": 92500.0,
    }
    for idx, stu in enumerate(student_records):
        inv_no = f"INV-2026-{stu['student_id']}"
        total_amt = sem_fee_map.get(stu["course_code"], 72500.0)
        is_paid = idx % 3 != 0
        paid_amt = total_amt if is_paid else round(total_amt * 0.5, 2)
        fee_status = "paid" if is_paid else "partial"
        fid = db.fees.insert_one(
            {
                "invoice_number": inv_no,
                "student_id": stu["_id"],
                "student_code": stu["student_id"],
                "title": f"Semester {stu['semester']} Tuition Fee",
                "semester": stu["semester"],
                "amount": total_amt,
                "paid_amount": paid_amt,
                "due_date": "2026-12-31",
                "status": fee_status,
                "created_at": now,
            }
        ).inserted_id

        db.payments.insert_one(
            {
                "receipt_number": f"RCP-2026-{10000 + idx}",
                "fee_id": fid,
                "invoice_number": inv_no,
                "student_id": stu["_id"],
                "student_code": stu["student_id"],
                "amount": paid_amt,
                "payment_method": "UPI / NetBanking" if idx % 2 == 0 else "Bank Transfer",
                "reference_no": f"TXN-INR-{9000 + idx}",
                "recorded_by": "Sarang Maluskar",
                "paid_at": now,
                "paid_month": months[idx % len(months)],
            }
        )

    # 12. Assignments, Submissions, Study Materials
    assign1 = db.assignments.insert_one(
        {
            "title": "Lab 1: Balanced AVL Trees & Complexity",
            "description": "Implement AVL insertion/deletion in Python and submit benchmark plots.",
            "subject_id": subject_ids["CS301"],
            "course_id": course_ids["BTECH-CSE"],
            "semester": 3,
            "faculty_id": faculty_oids["FAC2026001"],
            "due_date": (date.today() + timedelta(days=7)).isoformat(),
            "max_marks": 25,
            "created_at": now,
        }
    ).inserted_id

    db.assignments.insert_one(
        {
            "title": "Project: Relational Schema & Indexing",
            "description": "Design normalized ER diagrams and compare B-Tree vs Hash indexing.",
            "subject_id": subject_ids["CS302"],
            "course_id": course_ids["BTECH-CSE"],
            "semester": 3,
            "faculty_id": faculty_oids["FAC2026001"],
            "due_date": (date.today() + timedelta(days=14)).isoformat(),
            "max_marks": 30,
            "created_at": now,
        }
    )

    db.submissions.insert_one(
        {
            "assignment_id": assign1,
            "student_id": primary_student["_id"],
            "student_code": primary_student["student_id"],
            "student_name": primary_student["full_name"],
            "notes": "Completed AVL rotation module with O(log n) benchmarks.",
            "file_path": "assignments/aarav_lab1_solution.txt",
            "original_filename": "aarav_lab1_solution.txt",
            "is_late": False,
            "status": "graded",
            "marks_awarded": 23.5,
            "feedback": "Clean rotation logic and thorough test cases.",
            "submitted_at": now,
        }
    )

    db.study_materials.insert_many(
        [
            {
                "title": "CS301 Complete Algorithms Lecture Notes",
                "description": "Comprehensive summary of asymptotic bounds, trees, and dynamic programming.",
                "subject_id": subject_ids["CS301"],
                "course_id": course_ids["BTECH-CSE"],
                "semester": 3,
                "faculty_id": faculty_oids["FAC2026001"],
                "uploaded_by_name": "Dr. Elena Vance",
                "file_path": "materials/ds_algorithms_lecture_notes.txt",
                "original_filename": "ds_algorithms_lecture_notes.txt",
                "created_at": now,
            },
            {
                "title": "AI301 Machine Learning Handbook",
                "description": "Core equations, optimization intuition, and model validation guide.",
                "subject_id": subject_ids["AI301"],
                "course_id": course_ids["BTECH-AI"],
                "semester": 3,
                "faculty_id": faculty_oids["FAC2026002"],
                "uploaded_by_name": "Dr. Marcus Chen",
                "file_path": "materials/machine_learning_handbook.txt",
                "original_filename": "machine_learning_handbook.txt",
                "created_at": now,
            },
        ]
    )

    # 13. Library Books & Transactions
    books_data = [
        ("Introduction to Algorithms (CLRS)", "Thomas H. Cormen", "978-0262046305", "Computer Science", 8, 6, "CS-A1"),
        ("Designing Data-Intensive Applications", "Martin Kleppmann", "978-1449373320", "Databases", 6, 5, "CS-B2"),
        ("Pattern Recognition and Machine Learning", "Christopher Bishop", "978-0387310732", "AI & Data Science", 5, 5, "AI-C1"),
        ("Operating System Concepts", "Abraham Silberschatz", "978-1119800361", "Systems", 7, 6, "CS-A4"),
        ("Computer Networking: Top-Down Approach", "James Kurose", "978-0136681557", "Networking", 6, 6, "CS-D1"),
        ("Digital Design & Computer Architecture", "David Harris", "978-0128200643", "Electronics", 5, 5, "EC-A2"),
    ]
    book_ids = []
    for title, author, isbn, cat, tot, avail, shelf in books_data:
        bid = db.books.insert_one(
            {
                "title": title,
                "author": author,
                "isbn": isbn,
                "category": cat,
                "total_copies": tot,
                "available_copies": avail,
                "shelf_location": shelf,
                "created_at": now,
            }
        ).inserted_id
        book_ids.append((bid, title, isbn))

    # Overdue transaction for primary student (triggers overdue alert) + normal active + returned
    db.library_transactions.insert_many(
        [
            {
                "book_id": book_ids[0][0],
                "book_title": book_ids[0][1],
                "isbn": book_ids[0][2],
                "user_id": primary_student["user_id"],
                "borrower_name": primary_student["full_name"],
                "borrower_role": "student",
                "issue_date": (date.today() - timedelta(days=20)).isoformat(),
                "due_date": (date.today() - timedelta(days=3)).isoformat(),
                "return_date": "",
                "fine_amount": 0,
                "status": "issued",
                "created_at": now,
            },
            {
                "book_id": book_ids[1][0],
                "book_title": book_ids[1][1],
                "isbn": book_ids[1][2],
                "user_id": student_records[1]["user_id"],
                "borrower_name": student_records[1]["full_name"],
                "borrower_role": "student",
                "issue_date": (date.today() - timedelta(days=5)).isoformat(),
                "due_date": (date.today() + timedelta(days=9)).isoformat(),
                "return_date": "",
                "fine_amount": 0,
                "status": "issued",
                "created_at": now,
            },
            {
                "book_id": book_ids[3][0],
                "book_title": book_ids[3][1],
                "isbn": book_ids[3][2],
                "user_id": faculty_user_oids["FAC2026001"],
                "borrower_name": "Dr. Elena Vance",
                "borrower_role": "faculty",
                "issue_date": (date.today() - timedelta(days=15)).isoformat(),
                "due_date": (date.today() - timedelta(days=1)).isoformat(),
                "return_date": (date.today() - timedelta(days=2)).isoformat(),
                "fine_amount": 0,
                "status": "returned",
                "created_at": now,
            },
        ]
    )

    # 14. Leave Requests
    db.leave_requests.insert_many(
        [
            {
                "user_id": primary_student["user_id"],
                "applicant_name": primary_student["full_name"],
                "role": "student",
                "department_id": dept_ids["CSE"],
                "leave_type": "Academic Event",
                "start_date": (date.today() + timedelta(days=5)).isoformat(),
                "end_date": (date.today() + timedelta(days=6)).isoformat(),
                "reason": "Representing CampusNexus at the Regional Inter-College Hackathon.",
                "status": "pending",
                "reviewed_by": "",
                "remarks": "",
                "created_at": now,
            },
            {
                "user_id": student_records[1]["user_id"],
                "applicant_name": student_records[1]["full_name"],
                "role": "student",
                "department_id": dept_ids["CSE"],
                "leave_type": "Medical",
                "start_date": (date.today() - timedelta(days=4)).isoformat(),
                "end_date": (date.today() - timedelta(days=3)).isoformat(),
                "reason": "Routine medical checkup.",
                "status": "approved",
                "reviewed_by": "Dr. Elena Vance",
                "remarks": "Approved with medical note.",
                "created_at": now,
            },
        ]
    )

    # 15. Announcements, Notifications, Events, Contact Messages
    db.announcements.insert_many(
        [
            {
                "title": "Fall 2026 Admissions Open & Scholarship Deadlines",
                "content": "Applications for B.Tech and MBA programs are now open. Merit scholarships cover up to 50% tuition.",
                "target_role": "all",
                "priority": "important",
                "author_id": admin_uid,
                "author_name": "Dr. Evelyn Harper",
                "author_role": "admin",
                "is_public": True,
                "created_at": now,
            },
            {
                "title": "Mid-Semester Examination Schedule Published",
                "content": "Students are requested to verify their subject codes and seating arrangements on the Academic Calendar.",
                "target_role": "student",
                "priority": "urgent",
                "author_id": admin_uid,
                "author_name": "Dr. Evelyn Harper",
                "author_role": "admin",
                "is_public": False,
                "created_at": now,
            },
            {
                "title": "Faculty Research Grant Proposals Due Next Month",
                "content": "Department heads and faculty members can submit interdisciplinary AI & Systems grant proposals.",
                "target_role": "faculty",
                "priority": "normal",
                "author_id": admin_uid,
                "author_name": "Dr. Evelyn Harper",
                "author_role": "admin",
                "is_public": False,
                "created_at": now,
            },
        ]
    )

    db.notifications.insert_many(
        [
            {
                "user_id": primary_student["user_id"],
                "title": "Low Attendance Alert: CS303",
                "message": "Your attendance in Operating Systems (CS303) is 62.5%, below the 75% threshold.",
                "category": "warning",
                "link": "/attendance/my/",
                "is_read": False,
                "created_at": now,
            },
            {
                "user_id": primary_student["user_id"],
                "title": "Assignment Graded: Lab 1",
                "message": "You scored 23.5/25 in Lab 1: Balanced AVL Trees & Complexity.",
                "category": "assignment",
                "link": "/student/assignments/",
                "is_read": False,
                "created_at": now,
            },
            {
                "user_id": faculty_user_oids["FAC2026001"],
                "title": "Student Leave Request Pending",
                "message": "Aarav Sharma submitted a leave request for review.",
                "category": "leave",
                "link": "/academics/leave/",
                "is_read": False,
                "created_at": now,
            },
        ]
    )

    db.events.insert_many(
        [
            {
                "title": "CampusNexus AI & Cloud Innovation Hackathon",
                "category": "Technical",
                "event_date": (date.today() + timedelta(days=10)).isoformat(),
                "venue": "Grand Innovation Auditorium",
                "description": "36-hour collegiate hackathon featuring mentors from leading cloud and AI teams.",
                "created_at": now,
            },
            {
                "title": "Annual Industry-Academia Tech Summit 2026",
                "category": "Conference",
                "event_date": (date.today() + timedelta(days=22)).isoformat(),
                "venue": "Main Auditorium",
                "description": "Keynote talks on distributed systems, cybersecurity, and semiconductor design.",
                "created_at": now,
            },
            {
                "title": "Campus Cultural & Robotics Expo",
                "category": "Cultural",
                "event_date": (date.today() + timedelta(days=34)).isoformat(),
                "venue": "Central Quadrangle",
                "description": "Student robotics showcases, design exhibits, and evening cultural performances.",
                "created_at": now,
            },
        ]
    )

    db.contact_messages.insert_many(
        [
            {
                "name": "Priya Verma",
                "email": "priya.verma@example.com",
                "subject": "Campus Visit & AI Lab Tour Request",
                "message": "Hello, I am an incoming applicant interested in visiting the AI & Robotics research labs next Friday.",
                "status": "unread",
                "created_at": now,
            },
            {
                "name": "Samuel Vance",
                "email": "samuel.v@example.com",
                "subject": "Scholarship Eligibility Inquiry",
                "message": "Could you share the merit scholarship cutoff details for the B.Tech CSE program?",
                "status": "read",
                "created_at": now,
            },
        ]
    )

    print("CampusNexus MongoDB seeded successfully!")
    for col_name in COLLECTIONS:
        print(f"  - {col_name}: {db[col_name].count_documents({})} docs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed CampusNexus MongoDB database.")
    parser.add_argument("--no-reset", action="store_true", help="Do not drop existing collections before seeding.")
    args = parser.parse_args()
    seed_database(reset=not args.no_reset)
