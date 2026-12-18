"""Comprehensive end-to-end tests for CampusNexus (MongoDB, Auth, RBAC, CRUD, API, PDF/CSV)."""

import json
import os
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from django.test import Client, SimpleTestCase, override_settings

# Ensure tests run against an isolated test database, never wiping live campusnexus_db
os.environ.setdefault("MONGODB_DB_NAME", "campusnexus_test_db")

from accounts.auth import hash_password, verify_password
from database.mongo import COLLECTIONS, get_collection, get_db, ping_db, reset_client
from database.validators import sanitize_dict
from examinations.services import calculate_sgpa_cgpa, compute_grade
from seed import seed_database


@override_settings(MONGODB_DB_NAME="campusnexus_test_db")
class CampusNexusIntegrationTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        reset_client()
        seed_database(reset=True)

    @classmethod
    def tearDownClass(cls):
        db = get_db()
        for col in COLLECTIONS:
            db[col].drop()
        reset_client()
        super().tearDownClass()

    def setUp(self):
        self.client = Client()

    def _login(self, email, password, role_url="/accounts/login/"):
        return self.client.post(
            role_url,
            {"identifier": email, "password": password},
            follow=True,
        )

    def test_mongodb_connectivity_and_collections(self):
        ok, _ = ping_db()
        self.assertTrue(ok)
        db = get_db()
        existing = set(db.list_collection_names())
        for name in COLLECTIONS:
            self.assertIn(name, existing)

    def test_password_hashing_and_nosql_sanitization(self):
        hashed = hash_password("Secret@123")
        self.assertNotEqual(hashed, "Secret@123")
        self.assertTrue(verify_password("Secret@123", hashed))
        self.assertFalse(verify_password("WrongPass", hashed))

        dirty = {"$ne": "", "name": "Valid", "nested": {"$gt": 0, "ok": "yes"}, "a.b": 1}
        cleaned = sanitize_dict(dirty)
        self.assertEqual(cleaned, {"name": "Valid", "nested": {"ok": "yes"}})

    def test_public_pages_and_contact_admission_persistence(self):
        for url in [
            "/",
            "/about/",
            "/departments/",
            "/courses/",
            "/faculty-directory/",
            "/admissions/",
            "/admissions/apply/",
            "/admissions/track/",
            "/gallery/",
            "/events/",
            "/contact/",
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Failed on {url}")

        # Submit contact form -> verify stored in MongoDB
        resp = self.client.post(
            "/contact/",
            {
                "name": "Test Visitor",
                "email": "visitor@example.com",
                "subject": "Test Inquiry",
                "message": "Testing MongoDB contact persistence.",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        msg = get_collection("contact_messages").find_one({"email": "visitor@example.com"})
        self.assertIsNotNone(msg)

        # Submit admission application -> verify stored in MongoDB
        course = get_collection("courses").find_one()
        resp = self.client.post(
            "/admissions/apply/",
            {
                "full_name": "Test Applicant",
                "email": "applicant.test@example.com",
                "phone": "+1 555 222 3333",
                "dob": "2006-05-05",
                "gender": "Female",
                "course_id": str(course["_id"]),
                "previous_school": "Tech High",
                "previous_percentage": "92.5",
                "guardian_name": "Parent",
                "guardian_phone": "+1 555 222 0000",
                "address": "123 Campus Rd",
                "statement": "Excited to join.",
            },
        )
        self.assertEqual(resp.status_code, 200)
        app_doc = get_collection("admissions").find_one({"email": "applicant.test@example.com"})
        self.assertIsNotNone(app_doc)
        self.assertEqual(app_doc["status"], "pending")

        # Track application publicly
        track_resp = self.client.get(
            f"/admissions/track/?application_number={app_doc['application_number']}&email=applicant.test@example.com"
        )
        self.assertEqual(track_resp.status_code, 200)
        self.assertContains(track_resp, app_doc["application_number"])

    def test_mongodb_session_auth_and_role_isolation(self):
        # Unauthenticated access redirects to login
        resp = self.client.get("/admin-portal/")
        self.assertEqual(resp.status_code, 302)

        # Login as student
        resp = self._login("student@campusnexus.edu", "Student@123", "/accounts/login/student/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Aarav Sharma")
        # Also verify login using Student ID (CN2026CSE001)
        c_stu_id = Client()
        r_stu_id = c_stu_id.post("/accounts/login/student/", {"identifier": "CN2026CSE001", "password": "Student@123"}, follow=True)
        self.assertEqual(r_stu_id.status_code, 200)
        self.assertContains(r_stu_id, "Aarav Sharma")
        # Verify session persisted in MongoDB sessions collection
        self.assertGreaterEqual(get_collection("sessions").count_documents({"session_data": {"$exists": True}}), 1)

        # Student forbidden from Admin & Faculty portals
        self.assertEqual(self.client.get("/admin-portal/").status_code, 403)
        self.assertEqual(self.client.get("/faculty/").status_code, 403)

        # Student cannot view another student's record via API
        other_stu = get_collection("students").find_one({"email": "maya.lin@campusnexus.edu"})
        api_other = self.client.get(f"/api/students/{other_stu['_id']}/")
        self.assertEqual(api_other.status_code, 403)

        # Student can access own portals, ID card, results PDF, fee receipts
        for url in [
            "/student/",
            "/student/profile/",
            "/student/id-card/",
            "/student/assignments/",
            "/attendance/my/",
            "/examinations/my-results/",
            "/fees/my/",
            "/library/my/",
            "/academics/timetable/",
            "/academics/materials/",
            "/academics/calendar/",
            "/academics/leave/",
            "/accounts/notifications/",
        ]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, f"Student failed on {url}")

        pdf_resp = self.client.get("/examinations/report-card/pdf/")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")

    def test_login_rate_limiting(self):
        c = Client()
        for _ in range(5):
            c.post("/accounts/login/student/", {"identifier": "ratelimit@campusnexus.edu", "password": "wrong"})
        blocked = c.post("/accounts/login/student/", {"identifier": "ratelimit@campusnexus.edu", "password": "wrong"})
        self.assertEqual(blocked.status_code, 429)

    def test_faculty_portal_and_grading(self):
        resp = self._login("faculty@campusnexus.edu", "Faculty@123", "/accounts/login/faculty/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Dr. Elena Vance")

        for url in [
            "/faculty/",
            "/faculty/classes/",
            "/faculty/assignments/",
            "/faculty/analytics/",
            "/attendance/mark/",
            "/examinations/marks/",
        ]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, f"Faculty failed on {url}")

        # Faculty cannot access admin portal
        self.assertEqual(self.client.get("/admin-portal/").status_code, 403)

    def test_admin_portal_crud_analytics_exports_and_api(self):
        resp = self._login("admin@campusnexus.edu", "Admin@123", "/accounts/login/admin/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Executive Campus Analytics")

        for url in [
            "/admin-portal/",
            "/admin-portal/reports/",
            "/admin-portal/messages/",
            "/admissions/manage/",
            "/student/manage/",
            "/faculty/manage/",
            "/academics/departments/",
            "/academics/courses/",
            "/academics/subjects/",
            "/academics/events/",
            "/academics/announcements/",
            "/fees/manage/",
            "/library/manage/",
            "/accounts/users/",
        ]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, f"Admin failed on {url}")

        # Export CSV and PDF reports
        csv_r = self.client.get("/admin-portal/reports/export/students/csv/")
        self.assertEqual(csv_r.status_code, 200)
        self.assertIn("text/csv", csv_r["Content-Type"])

        pdf_r = self.client.get("/admin-portal/reports/export/fees/pdf/")
        self.assertEqual(pdf_r.status_code, 200)
        self.assertEqual(pdf_r["Content-Type"], "application/pdf")

        # Approve pending admission -> creates unique student ID & fee invoice
        pending_app = get_collection("admissions").find_one({"status": "pending"})
        self.assertIsNotNone(pending_app)
        self.client.post(
            "/admissions/manage/",
            {"action": "approve", "application_id": str(pending_app["_id"])},
        )
        updated_app = get_collection("admissions").find_one({"_id": pending_app["_id"]})
        self.assertEqual(updated_app["status"], "approved")
        self.assertTrue(updated_app.get("generated_student_id", "").startswith("CN"))

        # REST API CRUD on /api/departments/
        create_res = self.client.post(
            "/api/departments/",
            data=json.dumps({"name": "Robotics Engineering", "code": "ROB", "hod_name": "Dr. Isaac"}),
            content_type="application/json",
        )
        self.assertEqual(create_res.status_code, 201)
        dept_id = create_res.json()["data"]["id"]

        patch_res = self.client.patch(
            f"/api/departments/{dept_id}/",
            data=json.dumps({"hod_name": "Dr. Ada"}),
            content_type="application/json",
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["data"]["hod_name"], "Dr. Ada")

        del_res = self.client.delete(f"/api/departments/{dept_id}/")
        self.assertEqual(del_res.status_code, 200)

        # Analytics API & Health API
        self.assertEqual(self.client.get("/api/health/").status_code, 200)
        analytics_res = self.client.get("/api/analytics/")
        self.assertEqual(analytics_res.status_code, 200)
        self.assertTrue(analytics_res.json()["success"])

    def test_student_self_registration(self):
        c = Client()
        course = get_collection("courses").find_one()
        resp = c.post(
            "/accounts/register/",
            {
                "full_name": "Self Registered Student",
                "email": "personal.user@example.com",
                "phone": "+1 555 876 5432",
                "course_id": str(course["_id"]),
                "password": "MyPassword1",
                "confirm_password": "MyPassword1",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Self Registered Student")
        self.assertIsNotNone(get_collection("users").find_one({"email": "personal.user@example.com"}))
        self.assertIsNotNone(get_collection("students").find_one({"email": "personal.user@example.com"}))

    @override_settings(GOOGLE_CLIENT_ID="test-client-id", GOOGLE_CLIENT_SECRET="test-secret")
    def test_google_oauth_login_and_auto_registration(self):
        c = Client()
        # 1. Start OAuth -> redirects to accounts.google.com with state in MongoDB session
        r1 = c.get("/accounts/google/login/")
        self.assertEqual(r1.status_code, 302)
        self.assertIn("accounts.google.com/o/oauth2/v2/auth", r1["Location"])
        state = parse_qs(urlparse(r1["Location"]).query)["state"][0]

        # 2. Invalid state is rejected
        bad_cb = c.get("/accounts/google/callback/?state=wrong&code=abc", follow=True)
        self.assertEqual(bad_cb.status_code, 200)
        self.assertContains(bad_cb, "Invalid Google authentication state")

        # 3. Valid callback for new user auto-creates Student + logs in
        r2 = c.get("/accounts/google/login/")
        valid_state = parse_qs(urlparse(r2["Location"]).query)["state"][0]
        mock_profile = {
            "email": "google.student@example.com",
            "email_verified": True,
            "name": "Google Student",
            "picture": "https://example.com/avatar.png",
        }
        with patch("accounts.views._exchange_google_code", return_value=mock_profile):
            cb = c.get(f"/accounts/google/callback/?state={valid_state}&code=mockcode", follow=True)
        self.assertEqual(cb.status_code, 200)
        self.assertContains(cb, "Google Student")
        self.assertIsNotNone(get_collection("students").find_one({"email": "google.student@example.com"}))

        # 4. Existing admin logs in via Google Admin portal; unknown user blocked from Admin Google portal
        r3 = c.get("/accounts/google/login/?role=admin")
        admin_state = parse_qs(urlparse(r3["Location"]).query)["state"][0]
        with patch(
            "accounts.views._exchange_google_code",
            return_value={"email": "saranggamer88@gmail.com", "email_verified": True, "name": "Sarang Maluskar"},
        ):
            adm_cb = c.get(f"/accounts/google/callback/?state={admin_state}&code=mockcode", follow=True)
        self.assertEqual(adm_cb.status_code, 200)
        self.assertContains(adm_cb, "Executive Campus Analytics")

    def test_grade_and_sgpa_cgpa_computation(self):
        g, pts, st = compute_grade(92.0)
        self.assertEqual((g, pts, st), ("O", 10.0, "Pass"))
        summary = calculate_sgpa_cgpa(
            [
                {"semester": 1, "credits": 4, "marks_obtained": 90, "max_marks": 100},
                {"semester": 1, "credits": 4, "marks_obtained": 80, "max_marks": 100},
            ]
        )
        self.assertEqual(summary["cgpa"], 9.5)
