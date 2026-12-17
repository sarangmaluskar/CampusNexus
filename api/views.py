"""REST-style JSON API endpoints with GET, POST, PUT, PATCH, DELETE, validation, and RBAC."""

from datetime import datetime, timezone
import json
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from pymongo.errors import DuplicateKeyError

from accounts.decorators import api_login_required
from dashboard.services import compute_admin_analytics
from database.mongo import COLLECTIONS, get_collection, ping_db, serialize_doc, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import safe_regex_query, sanitize_dict, sanitize_text, validate_email, validate_int


def _parse_json_body(request) -> dict | None:
    try:
        raw = request.body.decode("utf-8") if request.body else "{}"
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        return sanitize_dict(data)
    except Exception:
        return None


def _api_error(message: str, status: int = 400):
    return JsonResponse({"success": False, "error": message}, status=status)


@require_http_methods(["GET"])
def health_api(request):
    ok, msg = ping_db()
    status_code = 200 if ok else 503
    return JsonResponse(
        {
            "success": ok,
            "database": "campusnexus_db" if ok else "unavailable",
            "message": msg,
            "collections_expected": len(COLLECTIONS),
        },
        status=status_code,
    )


@api_login_required("admin", "faculty")
@require_http_methods(["GET"])
def analytics_api(request):
    return JsonResponse({"success": True, "data": compute_admin_analytics()})


@api_login_required("admin", "faculty", "student")
@require_http_methods(["GET"])
def global_search_api(request):
    q = sanitize_text(request.GET.get("q", ""), 80)
    if not q:
        return JsonResponse({"success": True, "results": {}})
    rx = safe_regex_query(q)
    data = {
        "courses": serialize_list(list(get_collection("courses").find({"$or": [{"name": rx}, {"code": rx}]}).limit(5))),
        "books": serialize_list(list(get_collection("books").find({"$or": [{"title": rx}, {"author": rx}]}).limit(5))),
        "announcements": serialize_list(list(get_collection("announcements").find({"title": rx}).limit(5))),
    }
    if request.mongo_user.role in ("admin", "faculty"):
        data["students"] = serialize_list(
            list(get_collection("students").find({"$or": [{"full_name": rx}, {"student_id": rx}]}).limit(5))
        )
    return JsonResponse({"success": True, "results": data})


@require_http_methods(["GET", "POST"])
def departments_api(request):
    col = get_collection("departments")
    if request.method == "GET":
        q = sanitize_text(request.GET.get("q", ""), 80)
        page = validate_int(request.GET.get("page", 1), 1, 1)
        query = {"$or": [{"name": safe_regex_query(q)}, {"code": safe_regex_query(q)}]} if q else {}
        return JsonResponse({"success": True, **paginate_collection(col, query, [("name", 1)], page, 20)})

    if not request.mongo_user.is_authenticated or request.mongo_user.role != "admin":
        return _api_error("Admin privileges required.", 403)
    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    name = sanitize_text(payload.get("name"), 120)
    code = sanitize_text(payload.get("code"), 20).upper()
    if not name or not code:
        return _api_error("Department name and code are required.")
    try:
        doc = {
            "name": name,
            "code": code,
            "hod_name": sanitize_text(payload.get("hod_name"), 100),
            "description": sanitize_text(payload.get("description"), 600),
            "established_year": validate_int(payload.get("established_year", 2015), 2015, 1950, 2030),
            "created_at": datetime.now(timezone.utc),
        }
        inserted = col.insert_one(doc)
        doc["_id"] = inserted.inserted_id
        return JsonResponse({"success": True, "data": serialize_doc(doc)}, status=201)
    except DuplicateKeyError:
        return _api_error("Department name or code already exists.", 409)


@api_login_required("admin")
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
def department_detail_api(request, dept_id):
    col = get_collection("departments")
    oid = to_object_id(dept_id)
    if not oid:
        return _api_error("Invalid department ID.", 400)
    existing = col.find_one({"_id": oid})
    if not existing:
        return _api_error("Department not found.", 404)

    if request.method == "GET":
        return JsonResponse({"success": True, "data": serialize_doc(existing)})
    if request.method == "DELETE":
        col.delete_one({"_id": oid})
        return JsonResponse({"success": True, "deleted": dept_id})

    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    updates = {}
    if "name" in payload:
        updates["name"] = sanitize_text(payload["name"], 120)
    if "code" in payload:
        updates["code"] = sanitize_text(payload["code"], 20).upper()
    if "hod_name" in payload:
        updates["hod_name"] = sanitize_text(payload["hod_name"], 100)
    if "description" in payload:
        updates["description"] = sanitize_text(payload["description"], 600)
    if not updates:
        return _api_error("No valid fields provided to update.")
    try:
        col.update_one({"_id": oid}, {"$set": updates})
        return JsonResponse({"success": True, "data": serialize_doc(col.find_one({"_id": oid}))})
    except DuplicateKeyError:
        return _api_error("Duplicate department name or code.", 409)


@require_http_methods(["GET", "POST"])
def courses_api(request):
    col = get_collection("courses")
    if request.method == "GET":
        page = validate_int(request.GET.get("page", 1), 1, 1)
        q = sanitize_text(request.GET.get("q", ""), 80)
        query = {"$or": [{"name": safe_regex_query(q)}, {"code": safe_regex_query(q)}]} if q else {}
        return JsonResponse({"success": True, **paginate_collection(col, query, [("name", 1)], page, 20)})

    if not request.mongo_user.is_authenticated or request.mongo_user.role != "admin":
        return _api_error("Admin privileges required.", 403)
    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    name = sanitize_text(payload.get("name"), 120)
    code = sanitize_text(payload.get("code"), 20).upper()
    dept_oid = to_object_id(payload.get("department_id"))
    if not name or not code or not dept_oid:
        return _api_error("Course name, code, and valid department_id are required.")
    try:
        doc = {
            "name": name,
            "code": code,
            "department_id": dept_oid,
            "duration_years": validate_int(payload.get("duration_years", 4), 4, 1, 6),
            "total_semesters": validate_int(payload.get("total_semesters", 8), 8, 1, 12),
            "tuition_fee": validate_int(payload.get("tuition_fee", 45000), 45000, 0, 5000000),
            "description": sanitize_text(payload.get("description", ""), 600),
            "created_at": datetime.now(timezone.utc),
        }
        res = col.insert_one(doc)
        doc["_id"] = res.inserted_id
        return JsonResponse({"success": True, "data": serialize_doc(doc)}, status=201)
    except DuplicateKeyError:
        return _api_error("Course code already exists.", 409)


@api_login_required("admin")
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
def course_detail_api(request, course_id):
    col = get_collection("courses")
    oid = to_object_id(course_id)
    if not oid:
        return _api_error("Invalid course ID.")
    doc = col.find_one({"_id": oid})
    if not doc:
        return _api_error("Course not found.", 404)
    if request.method == "GET":
        return JsonResponse({"success": True, "data": serialize_doc(doc)})
    if request.method == "DELETE":
        col.delete_one({"_id": oid})
        return JsonResponse({"success": True, "deleted": course_id})
    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    updates = {}
    for k in ("name", "description"):
        if k in payload:
            updates[k] = sanitize_text(payload[k], 600)
    if "tuition_fee" in payload:
        updates["tuition_fee"] = validate_int(payload["tuition_fee"], 45000, 0, 5000000)
    if not updates:
        return _api_error("No updatable fields provided.")
    col.update_one({"_id": oid}, {"$set": updates})
    return JsonResponse({"success": True, "data": serialize_doc(col.find_one({"_id": oid}))})


@api_login_required("admin", "faculty")
@require_http_methods(["GET"])
def students_api(request):
    col = get_collection("students")
    page = validate_int(request.GET.get("page", 1), 1, 1)
    q = sanitize_text(request.GET.get("q", ""), 80)
    query = {}
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"full_name": rx}, {"student_id": rx}, {"email": rx}]
    return JsonResponse({"success": True, **paginate_collection(col, query, [("student_id", 1)], page, 20)})


@api_login_required("admin", "faculty", "student")
@require_http_methods(["GET", "PATCH", "DELETE"])
def student_detail_api(request, student_id):
    col = get_collection("students")
    oid = to_object_id(student_id)
    if not oid:
        return _api_error("Invalid student ID.")
    doc = col.find_one({"_id": oid})
    if not doc:
        return _api_error("Student not found.", 404)

    user = request.mongo_user
    if user.role == "student" and doc.get("user_id") != user.object_id:
        return _api_error("Students can only access their own record.", 403)

    if request.method == "GET":
        return JsonResponse({"success": True, "data": serialize_doc(doc)})

    if user.role != "admin":
        return _api_error("Admin privileges required for modification.", 403)
    if request.method == "DELETE":
        col.delete_one({"_id": oid})
        return JsonResponse({"success": True, "deleted": student_id})

    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    updates = {}
    if "semester" in payload:
        updates["semester"] = validate_int(payload["semester"], 1, 1, 12)
    if "enrollment_status" in payload and payload["enrollment_status"] in ("active", "inactive", "graduated"):
        updates["enrollment_status"] = payload["enrollment_status"]
    if "phone" in payload:
        updates["phone"] = sanitize_text(payload["phone"], 24)
    if not updates:
        return _api_error("No valid fields provided.")
    col.update_one({"_id": oid}, {"$set": updates})
    return JsonResponse({"success": True, "data": serialize_doc(col.find_one({"_id": oid}))})


@api_login_required("admin", "faculty", "student")
@require_http_methods(["GET", "POST"])
def books_api(request):
    col = get_collection("books")
    if request.method == "GET":
        page = validate_int(request.GET.get("page", 1), 1, 1)
        q = sanitize_text(request.GET.get("q", ""), 80)
        query = {"$or": [{"title": safe_regex_query(q)}, {"author": safe_regex_query(q)}, {"isbn": safe_regex_query(q)}]} if q else {}
        return JsonResponse({"success": True, **paginate_collection(col, query, [("title", 1)], page, 20)})

    if request.mongo_user.role != "admin":
        return _api_error("Admin privileges required.", 403)
    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    title = sanitize_text(payload.get("title"), 160)
    author = sanitize_text(payload.get("author"), 120)
    isbn = sanitize_text(payload.get("isbn"), 40).upper()
    copies = validate_int(payload.get("total_copies", 5), 5, 1, 500)
    if not title or not author or not isbn:
        return _api_error("Title, author, and ISBN are required.")
    try:
        doc = {
            "title": title,
            "author": author,
            "isbn": isbn,
            "category": sanitize_text(payload.get("category", "General"), 60),
            "total_copies": copies,
            "available_copies": copies,
            "shelf_location": sanitize_text(payload.get("shelf_location", "A-101"), 30),
            "created_at": datetime.now(timezone.utc),
        }
        res = col.insert_one(doc)
        doc["_id"] = res.inserted_id
        return JsonResponse({"success": True, "data": serialize_doc(doc)}, status=201)
    except DuplicateKeyError:
        return _api_error("Book ISBN already exists.", 409)


@api_login_required("admin")
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
def book_detail_api(request, book_id):
    col = get_collection("books")
    oid = to_object_id(book_id)
    if not oid:
        return _api_error("Invalid book ID.")
    doc = col.find_one({"_id": oid})
    if not doc:
        return _api_error("Book not found.", 404)
    if request.method == "GET":
        return JsonResponse({"success": True, "data": serialize_doc(doc)})
    if request.method == "DELETE":
        col.delete_one({"_id": oid})
        return JsonResponse({"success": True, "deleted": book_id})
    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    updates = {}
    for k in ("title", "author", "category", "shelf_location"):
        if k in payload:
            updates[k] = sanitize_text(payload[k], 160)
    if not updates:
        return _api_error("No valid fields provided.")
    col.update_one({"_id": oid}, {"$set": updates})
    return JsonResponse({"success": True, "data": serialize_doc(col.find_one({"_id": oid}))})


@api_login_required("admin", "faculty", "student")
@require_http_methods(["GET", "POST"])
def announcements_api(request):
    col = get_collection("announcements")
    if request.method == "GET":
        page = validate_int(request.GET.get("page", 1), 1, 1)
        query = {}
        if request.mongo_user.role != "admin":
            query["$or"] = [{"target_role": "all"}, {"target_role": request.mongo_user.role}]
        return JsonResponse({"success": True, **paginate_collection(col, query, [("created_at", -1)], page, 20)})

    if request.mongo_user.role not in ("admin", "faculty"):
        return _api_error("Only Admin or Faculty can publish announcements.", 403)
    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    title = sanitize_text(payload.get("title"), 160)
    content = sanitize_text(payload.get("content"), 2000)
    target = sanitize_text(payload.get("target_role", "all"), 20)
    if target not in ("all", "student", "faculty", "admin"):
        target = "all"
    if not title or not content:
        return _api_error("Title and content are required.")
    doc = {
        "title": title,
        "content": content,
        "target_role": target,
        "priority": sanitize_text(payload.get("priority", "normal"), 20),
        "author_id": request.mongo_user.object_id,
        "author_name": request.mongo_user.full_name,
        "author_role": request.mongo_user.role,
        "is_public": target == "all",
        "created_at": datetime.now(timezone.utc),
    }
    res = col.insert_one(doc)
    doc["_id"] = res.inserted_id
    return JsonResponse({"success": True, "data": serialize_doc(doc)}, status=201)


@api_login_required("admin", "faculty", "student")
@require_http_methods(["GET"])
def notifications_api(request):
    col = get_collection("notifications")
    items = serialize_list(
        list(col.find({"user_id": request.mongo_user.object_id}).sort("created_at", -1).limit(20))
    )
    unread = col.count_documents({"user_id": request.mongo_user.object_id, "is_read": False})
    return JsonResponse({"success": True, "unread_count": unread, "items": items})


@require_http_methods(["POST"])
def contact_api(request):
    payload = _parse_json_body(request)
    if payload is None:
        return _api_error("Invalid JSON payload.")
    name = sanitize_text(payload.get("name"), 120)
    ok_email, email = validate_email(payload.get("email", ""))
    subject = sanitize_text(payload.get("subject"), 160)
    message = sanitize_text(payload.get("message"), 2000)
    if not name or not subject or not message:
        return _api_error("Name, subject, and message are required.")
    if not ok_email:
        return _api_error(email)
    doc = {
        "name": name,
        "email": email,
        "subject": subject,
        "message": message,
        "status": "unread",
        "created_at": datetime.now(timezone.utc),
    }
    res = get_collection("contact_messages").insert_one(doc)
    doc["_id"] = res.inserted_id
    return JsonResponse({"success": True, "data": serialize_doc(doc)}, status=201)
