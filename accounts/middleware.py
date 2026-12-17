"""Middleware for loading MongoDB authenticated users and adding security headers."""

from accounts.auth import AnonymousMongoUser, MongoUser
from database.mongo import get_collection, to_object_id


class MongoAuthMiddleware:
    """Attach `request.mongo_user` and `request.user` from MongoDB session."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user_obj = AnonymousMongoUser()
        user_id = request.session.get("user_id") if hasattr(request, "session") else None
        if user_id:
            uid = to_object_id(user_id)
            if uid:
                try:
                    doc = get_collection("users").find_one({"_id": uid, "is_active": True})
                    if doc:
                        user_obj = MongoUser(doc)
                except Exception:
                    user_obj = AnonymousMongoUser()

        request.mongo_user = user_obj
        request.user = user_obj
        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Add baseline HTTP security headers to responses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "same-origin")
        response.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        return response
