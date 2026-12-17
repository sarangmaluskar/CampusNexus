"""Global template context processors for CampusNexus."""

from django.conf import settings


def site_context(request):
    """Inject branding, authenticated MongoDB user, and unread notification count."""
    user = getattr(request, "mongo_user", None)
    unread_count = 0
    recent_notifications = []

    if user and getattr(user, "is_authenticated", False):
        try:
            from database.mongo import get_collection, serialize_list, to_object_id

            uid = to_object_id(user.id)
            if uid:
                notif_col = get_collection("notifications")
                unread_count = notif_col.count_documents({"user_id": uid, "is_read": False})
                cursor = (
                    notif_col.find({"user_id": uid})
                    .sort("created_at", -1)
                    .limit(5)
                )
                recent_notifications = serialize_list(list(cursor))
        except Exception:
            unread_count = 0
            recent_notifications = []

    return {
        "site_name": getattr(settings, "SITE_NAME", "CampusNexus"),
        "college_name": getattr(settings, "COLLEGE_NAME", "CampusNexus Institute of Technology"),
        "college_short_name": getattr(settings, "COLLEGE_SHORT_NAME", "CNIT"),
        "college_email": getattr(settings, "COLLEGE_EMAIL", "info@campusnexus.edu"),
        "college_phone": getattr(settings, "COLLEGE_PHONE", "+1 (555) 234-5678"),
        "college_address": getattr(settings, "COLLEGE_ADDRESS", "100 Innovation Parkway, Tech Valley, CA 94025"),
        "current_user": user,
        "unread_notifications_count": unread_count,
        "recent_notifications": recent_notifications,
    }
