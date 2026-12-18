"""Authentication, user profile, notifications, and admin user management views."""

from datetime import datetime, timezone
import json
import secrets
import urllib.parse
import urllib.request
from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from pymongo.errors import PyMongoError

from accounts.auth import (
    authenticate_user,
    clear_failed_logins,
    get_client_ip,
    hash_password,
    is_login_rate_limited,
    login_user,
    logout_user,
    record_failed_login,
    role_dashboard_url,
    verify_password,
)
from accounts.decorators import login_required_role
from database.mongo import get_collection, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import (
    safe_regex_query,
    sanitize_text,
    save_uploaded_file,
    validate_email,
    validate_int,
    validate_password_strength,
    validate_phone,
)


def _handle_login(request, portal_role: str | None = None):
    user = getattr(request, "mongo_user", None)
    if user and user.is_authenticated and (portal_role is None or user.role == portal_role):
        return redirect(role_dashboard_url(user.role))

    active_tab = portal_role or sanitize_text(request.GET.get("role", "student"), 20) or "student"
    if active_tab not in ("student", "faculty", "admin"):
        active_tab = "student"

    next_url = sanitize_text(request.GET.get("next") or request.POST.get("next", ""), 200)
    if next_url and not next_url.startswith("/"):
        next_url = ""

    error_msg = ""
    if request.method == "POST":
        identifier = sanitize_text(request.POST.get("identifier", ""), 120)
        password = request.POST.get("password", "")
        selected_role = portal_role or sanitize_text(request.POST.get("role", ""), 20) or None
        if selected_role not in ("student", "faculty", "admin", None):
            selected_role = None

        ip = get_client_ip(request)
        try:
            limited, retry_secs = is_login_rate_limited(ip, identifier)
            if limited:
                error_msg = (
                    f"Too many failed login attempts. Please wait {retry_secs} seconds before trying again."
                )
                return render(
                    request,
                    "accounts/login.html",
                    {
                        "portal_role": portal_role,
                        "active_tab": selected_role or active_tab,
                        "error_msg": error_msg,
                        "identifier": identifier,
                        "next_url": next_url,
                    },
                    status=429,
                )

            user_doc, err = authenticate_user(identifier, password, expected_role=portal_role)
            if user_doc:
                clear_failed_logins(ip, identifier)
                login_user(request, user_doc)
                messages.success(request, f"Welcome back, {user_doc.get('full_name', user_doc['username'])}!")
                return redirect(next_url or role_dashboard_url(user_doc["role"]))
            else:
                record_failed_login(ip, identifier)
                error_msg = err
                if selected_role:
                    active_tab = selected_role
        except PyMongoError:
            error_msg = "Database connection unavailable. Please configure MONGODB_URI for this environment."

    return render(
        request,
        "accounts/login.html",
        {
            "portal_role": portal_role,
            "active_tab": active_tab,
            "error_msg": error_msg,
            "next_url": next_url,
        },
    )


def login_view(request):
    return _handle_login(request, portal_role=None)


def student_login_view(request):
    return _handle_login(request, portal_role="student")


def faculty_login_view(request):
    return _handle_login(request, portal_role="faculty")


def admin_login_view(request):
    return _handle_login(request, portal_role="admin")


def register_view(request):
    """Public self-registration for new students using their personal email and password."""
    user = getattr(request, "mongo_user", None)
    if user and user.is_authenticated:
        return redirect(role_dashboard_url(user.role))

    from academics.services import get_courses_map
    from admissions.views import generate_unique_student_id

    try:
        courses = list(get_courses_map().values())
    except PyMongoError:
        courses = []

    error_msg = ""
    form_data = {}

    if request.method == "POST":
        full_name = sanitize_text(request.POST.get("full_name", ""), 120)
        ok_email, email = validate_email(request.POST.get("email", ""))
        ok_phone, phone = validate_phone(request.POST.get("phone", ""))
        course_oid = to_object_id(request.POST.get("course_id"))
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")
        form_data = {
            "full_name": full_name,
            "email": request.POST.get("email", ""),
            "phone": request.POST.get("phone", ""),
            "course_id": request.POST.get("course_id", ""),
        }

        if not full_name:
            error_msg = "Full name is required."
        elif not ok_email:
            error_msg = email
        elif not ok_phone:
            error_msg = phone
        elif password != confirm_password:
            error_msg = "Passwords do not match."
        else:
            ok_pw, pw_msg = validate_password_strength(password)
            if not ok_pw:
                error_msg = pw_msg
            else:
                try:
                    users_col = get_collection("users")
                    if users_col.find_one({"email": email}):
                        error_msg = "An account with this email already exists. Please sign in."
                    else:
                        course_doc = (
                            get_collection("courses").find_one({"_id": course_oid})
                            if course_oid
                            else get_collection("courses").find_one()
                        )
                        base_username = email.split("@")[0][:24] or "student"
                        username = base_username
                        n = 1
                        while users_col.find_one({"username": username}):
                            username = f"{base_username}{n}"
                            n += 1

                        now = datetime.now(timezone.utc)
                        user_doc = {
                            "username": username,
                            "email": email,
                            "full_name": full_name,
                            "role": "student",
                            "password_hash": hash_password(password),
                            "permissions": [],
                            "is_active": True,
                            "avatar_url": "",
                            "created_at": now,
                            "updated_at": now,
                        }
                        uid = users_col.insert_one(user_doc).inserted_id
                        user_doc["_id"] = uid

                        course_code = course_doc["code"] if course_doc else "GEN"
                        student_code = generate_unique_student_id(course_code)
                        get_collection("students").insert_one(
                            {
                                "student_id": student_code,
                                "user_id": uid,
                                "full_name": full_name,
                                "email": email,
                                "phone": phone,
                                "dob": "",
                                "gender": "Prefer not to say",
                                "address": "",
                                "guardian_name": "",
                                "guardian_phone": "",
                                "department_id": course_doc["department_id"] if course_doc else None,
                                "course_id": course_doc["_id"] if course_doc else None,
                                "semester": 1,
                                "batch_year": datetime.now().year,
                                "enrollment_status": "active",
                                "avatar_url": "",
                                "created_at": now,
                            }
                        )
                        login_user(request, user_doc)
                        messages.success(
                            request,
                            f"Account created! Welcome to CampusNexus, {full_name} (ID: {student_code}).",
                        )
                        return redirect("student_dashboard")
                except PyMongoError:
                    error_msg = "Database unavailable. Please try again shortly."

    return render(
        request,
        "accounts/register.html",
        {"courses": courses, "error_msg": error_msg, "form_data": form_data},
    )


def _google_redirect_uri(request) -> str:
    return request.build_absolute_uri("/accounts/google/callback/")


def google_login_view(request):
    """Redirect user to Google OAuth 2.0 consent screen."""
    client_id = getattr(settings, "GOOGLE_CLIENT_ID", "").strip()
    client_secret = getattr(settings, "GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        messages.warning(
            request,
            "Google Sign-In is not configured yet. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in environment variables.",
        )
        return redirect("login")

    state = secrets.token_urlsafe(32)
    requested_role = sanitize_text(request.GET.get("role", ""), 20)
    if requested_role not in ("student", "faculty", "admin"):
        requested_role = ""
    request.session["google_oauth_state"] = state
    request.session["google_oauth_role"] = requested_role
    params = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": _google_redirect_uri(request),
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    return redirect(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


def _exchange_google_code(code: str, redirect_uri: str, client_id: str, client_secret: str) -> dict:
    """Exchange Google authorization code for access token and fetch userinfo."""
    token_data = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
    ).encode("utf-8")
    token_req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=token_data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(token_req, timeout=10) as resp:
        token_json = json.loads(resp.read().decode("utf-8"))

    access_token = token_json.get("access_token")
    if not access_token:
        raise ValueError("Missing access_token from Google")

    userinfo_req = urllib.request.Request(
        "https://openidconnect.googleapis.com/v1/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    with urllib.request.urlopen(userinfo_req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def google_callback_view(request):
    """Handle Google OAuth 2.0 callback, verify state, and log in or register student."""
    if request.GET.get("error"):
        messages.error(request, "Google sign-in was cancelled or denied.")
        return redirect("login")

    expected_state = request.session.pop("google_oauth_state", None)
    expected_role = request.session.pop("google_oauth_role", "") or None
    received_state = request.GET.get("state", "")
    code = request.GET.get("code", "")

    if not expected_state or not secrets.compare_digest(expected_state, received_state) or not code:
        messages.error(request, "Invalid Google authentication state. Please try again.")
        return redirect("login")

    client_id = getattr(settings, "GOOGLE_CLIENT_ID", "").strip()
    client_secret = getattr(settings, "GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        messages.error(request, "Google Sign-In credentials are not configured.")
        return redirect("login")

    try:
        profile = _exchange_google_code(
            code, _google_redirect_uri(request), client_id, client_secret
        )
    except Exception:
        messages.error(request, "Could not verify your Google account. Please try again.")
        return redirect("login")

    email = sanitize_text(profile.get("email", ""), 254).lower()
    if not email or not profile.get("email_verified", False):
        messages.error(request, "Your Google account email is not verified.")
        return redirect("login")

    full_name = sanitize_text(profile.get("name", ""), 120) or email.split("@")[0]
    picture = sanitize_text(profile.get("picture", ""), 400)

    try:
        users_col = get_collection("users")
        user_doc = users_col.find_one({"email": email})
        if user_doc:
            if not user_doc.get("is_active", True):
                messages.error(request, "Your account is currently deactivated. Contact the administrator.")
                return redirect("login")
            if expected_role and user_doc.get("role") != expected_role:
                messages.error(request, f"This portal is restricted to {expected_role.title()} accounts.")
                return redirect(f"/accounts/login/{expected_role}/")
            if picture and not user_doc.get("avatar_url"):
                users_col.update_one({"_id": user_doc["_id"]}, {"$set": {"avatar_url": picture}})
                user_doc["avatar_url"] = picture
            login_user(request, user_doc)
            messages.success(request, f"Signed in with Google as {user_doc.get('full_name', email)}!")
            return redirect(role_dashboard_url(user_doc.get("role", "student")))

        if expected_role in ("admin", "faculty"):
            messages.error(
                request,
                f"No {expected_role.title()} account is registered for {email}. Please contact the administrator.",
            )
            return redirect(f"/accounts/login/{expected_role}/")

        # Auto-provision a new Student account for first-time Google visitors
        from admissions.views import generate_unique_student_id

        base_username = email.split("@")[0][:24] or "student"
        username = base_username
        n = 1
        while users_col.find_one({"username": username}):
            username = f"{base_username}{n}"
            n += 1

        now = datetime.now(timezone.utc)
        user_doc = {
            "username": username,
            "email": email,
            "full_name": full_name,
            "role": "student",
            "password_hash": hash_password(secrets.token_urlsafe(24)),
            "auth_provider": "google",
            "permissions": [],
            "is_active": True,
            "avatar_url": picture,
            "created_at": now,
            "updated_at": now,
        }
        uid = users_col.insert_one(user_doc).inserted_id
        user_doc["_id"] = uid

        course_doc = get_collection("courses").find_one()
        course_code = course_doc["code"] if course_doc else "GEN"
        student_code = generate_unique_student_id(course_code)
        get_collection("students").insert_one(
            {
                "student_id": student_code,
                "user_id": uid,
                "full_name": full_name,
                "email": email,
                "phone": "",
                "dob": "",
                "gender": "Prefer not to say",
                "address": "",
                "guardian_name": "",
                "guardian_phone": "",
                "department_id": course_doc["department_id"] if course_doc else None,
                "course_id": course_doc["_id"] if course_doc else None,
                "semester": 1,
                "batch_year": datetime.now().year,
                "enrollment_status": "active",
                "avatar_url": picture,
                "created_at": now,
            }
        )
        login_user(request, user_doc)
        messages.success(request, f"Welcome to CampusNexus, {full_name}! Student ID: {student_code}")
        return redirect("student_dashboard")
    except PyMongoError:
        messages.error(request, "Database unavailable. Please try again shortly.")
        return redirect("login")


def logout_view(request):
    logout_user(request)
    messages.info(request, "You have been signed out securely.")
    return redirect("home")


@login_required_role("admin", "faculty", "student")
def change_password_view(request):
    if request.method == "POST":
        current_pw = request.POST.get("current_password", "")
        new_pw = request.POST.get("new_password", "")
        confirm_pw = request.POST.get("confirm_password", "")

        users = get_collection("users")
        user_doc = users.find_one({"_id": request.mongo_user.object_id})
        if not user_doc or not verify_password(current_pw, user_doc.get("password_hash", "")):
            messages.error(request, "Current password is incorrect.")
        elif new_pw != confirm_pw:
            messages.error(request, "New password and confirmation do not match.")
        else:
            ok, msg = validate_password_strength(new_pw)
            if not ok:
                messages.error(request, msg)
            else:
                users.update_one(
                    {"_id": user_doc["_id"]},
                    {
                        "$set": {
                            "password_hash": hash_password(new_pw),
                            "updated_at": datetime.now(timezone.utc),
                        }
                    },
                )
                messages.success(request, "Your password has been updated successfully.")
                return redirect(role_dashboard_url(request.mongo_user.role))

    return render(request, "accounts/change_password.html")


@login_required_role("admin", "faculty", "student")
@require_POST
def upload_avatar_view(request):
    file_obj = request.FILES.get("avatar")
    ok, result = save_uploaded_file(file_obj, "profiles", image_only=True)
    if not ok:
        messages.error(request, result)
        return redirect(request.META.get("HTTP_REFERER", role_dashboard_url(request.mongo_user.role)))

    avatar_url = f"/media/{result}"
    uid = request.mongo_user.object_id
    get_collection("users").update_one(
        {"_id": uid},
        {"$set": {"avatar_url": avatar_url, "updated_at": datetime.now(timezone.utc)}},
    )
    if request.mongo_user.role == "student":
        get_collection("students").update_one({"user_id": uid}, {"$set": {"avatar_url": avatar_url}})
    elif request.mongo_user.role == "faculty":
        get_collection("faculty").update_one({"user_id": uid}, {"$set": {"avatar_url": avatar_url}})

    messages.success(request, "Profile picture updated successfully.")
    return redirect(request.META.get("HTTP_REFERER", role_dashboard_url(request.mongo_user.role)))


@login_required_role("admin", "faculty", "student")
def notifications_view(request):
    page = validate_int(request.GET.get("page", 1), 1, 1)
    notif_col = get_collection("notifications")
    data = paginate_collection(
        notif_col,
        {"user_id": request.mongo_user.object_id},
        sort=[("created_at", -1)],
        page=page,
        per_page=15,
    )
    return render(request, "accounts/notifications.html", {"pagination": data})


@login_required_role("admin", "faculty", "student")
@require_POST
def mark_notification_read_view(request, notif_id):
    oid = to_object_id(notif_id)
    if oid:
        get_collection("notifications").update_one(
            {"_id": oid, "user_id": request.mongo_user.object_id},
            {"$set": {"is_read": True}},
        )
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"success": True})
    return redirect("notifications")


@login_required_role("admin", "faculty", "student")
@require_POST
def mark_all_notifications_read_view(request):
    get_collection("notifications").update_many(
        {"user_id": request.mongo_user.object_id, "is_read": False},
        {"$set": {"is_read": True}},
    )
    messages.success(request, "All notifications marked as read.")
    return redirect("notifications")


@login_required_role("admin")
def manage_users_view(request):
    """Admin user account and permission management."""
    users_col = get_collection("users")

    if request.method == "POST":
        action = sanitize_text(request.POST.get("action", ""), 30)
        if action == "toggle_active":
            uid = to_object_id(request.POST.get("user_id"))
            if uid:
                if uid == request.mongo_user.object_id:
                    messages.error(request, "You cannot deactivate your own active admin account.")
                else:
                    target = users_col.find_one({"_id": uid})
                    if target:
                        new_state = not target.get("is_active", True)
                        users_col.update_one(
                            {"_id": uid},
                            {"$set": {"is_active": new_state, "updated_at": datetime.now(timezone.utc)}},
                        )
                        messages.success(
                            request,
                            f"User {target.get('username')} {'activated' if new_state else 'deactivated'}.",
                        )
        elif action == "update_permissions":
            uid = to_object_id(request.POST.get("user_id"))
            perms = request.POST.getlist("permissions")
            allowed_perms = {
                "export_reports",
                "manage_admissions",
                "manage_fees",
                "manage_library",
                "publish_announcements",
                "manage_exams",
            }
            clean_perms = [p for p in perms if p in allowed_perms]
            if uid:
                users_col.update_one(
                    {"_id": uid},
                    {"$set": {"permissions": clean_perms, "updated_at": datetime.now(timezone.utc)}},
                )
                messages.success(request, "User permissions updated.")
        elif action == "reset_password":
            uid = to_object_id(request.POST.get("user_id"))
            new_pw = request.POST.get("new_password", "")
            ok, msg = validate_password_strength(new_pw)
            if not ok:
                messages.error(request, msg)
            elif uid:
                users_col.update_one(
                    {"_id": uid},
                    {"$set": {"password_hash": hash_password(new_pw), "updated_at": datetime.now(timezone.utc)}},
                )
                messages.success(request, "User password reset successfully.")
        elif action == "create_admin":
            full_name = sanitize_text(request.POST.get("full_name"), 100)
            username = sanitize_text(request.POST.get("username"), 50).lower()
            ok_email, email = validate_email(request.POST.get("email", ""))
            password = request.POST.get("password", "")
            ok_pw, pw_msg = validate_password_strength(password)
            if not full_name or not username:
                messages.error(request, "Full name and username are required.")
            elif not ok_email:
                messages.error(request, email)
            elif not ok_pw:
                messages.error(request, pw_msg)
            elif users_col.find_one({"$or": [{"email": email}, {"username": username}]}):
                messages.error(request, "A user with this email or username already exists.")
            else:
                users_col.insert_one(
                    {
                        "username": username,
                        "email": email,
                        "full_name": full_name,
                        "role": "admin",
                        "password_hash": hash_password(password),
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
                        "created_at": datetime.now(timezone.utc),
                        "updated_at": datetime.now(timezone.utc),
                    }
                )
                messages.success(request, f"Admin account '{username}' created.")
        return redirect("manage_users")

    q = sanitize_text(request.GET.get("q", ""), 100)
    role_filter = sanitize_text(request.GET.get("role", ""), 20)
    page = validate_int(request.GET.get("page", 1), 1, 1)

    query = {}
    if role_filter in ("admin", "faculty", "student"):
        query["role"] = role_filter
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"full_name": rx}, {"email": rx}, {"username": rx}]

    pagination = paginate_collection(users_col, query, sort=[("created_at", -1)], page=page, per_page=15)
    return render(
        request,
        "accounts/manage_users.html",
        {
            "pagination": pagination,
            "q": q,
            "role_filter": role_filter,
            "available_permissions": [
                ("export_reports", "Export PDF/CSV Reports"),
                ("manage_admissions", "Manage Admissions"),
                ("manage_fees", "Manage Fees & Payments"),
                ("manage_library", "Manage Library"),
                ("publish_announcements", "Publish Announcements"),
                ("manage_exams", "Manage Exams & Results"),
            ],
        },
    )
