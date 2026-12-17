"""Role-based access control decorators for HTML views and JSON API endpoints."""

from functools import wraps
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render


def login_required_role(*roles, login_url="/accounts/login/"):
    """Restrict an HTML view to authenticated users with one of the allowed roles."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            user = getattr(request, "mongo_user", None)
            if not user or not user.is_authenticated:
                messages.warning(request, "Please sign in to access this portal.")
                return redirect(f"{login_url}?next={request.path}")
            if roles and user.role not in roles:
                return render(
                    request,
                    "errors/403.html",
                    {"required_roles": ", ".join(roles)},
                    status=403,
                )
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator


def api_login_required(*roles):
    """Restrict a JSON API endpoint to authenticated users with allowed roles."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            user = getattr(request, "mongo_user", None)
            if not user or not user.is_authenticated:
                return JsonResponse(
                    {"success": False, "error": "Authentication required."},
                    status=401,
                )
            if roles and user.role not in roles:
                return JsonResponse(
                    {"success": False, "error": "Permission denied for your role."},
                    status=403,
                )
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
