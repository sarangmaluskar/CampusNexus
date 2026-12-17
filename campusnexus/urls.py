"""Root URL configuration for CampusNexus."""

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from dashboard import views as dashboard_views

urlpatterns = [
    # Public website routes
    path("", include("dashboard.public_urls")),
    # Authentication & user account management
    path("accounts/", include("accounts.urls")),
    # Role portals
    path("admin-portal/", include("dashboard.admin_urls")),
    path("student/", include("students.urls")),
    path("faculty/", include("faculty.urls")),
    # Shared module routes
    path("academics/", include("academics.urls")),
    path("attendance/", include("attendance.urls")),
    path("examinations/", include("examinations.urls")),
    path("admissions/", include("admissions.urls")),
    path("fees/", include("fees.urls")),
    path("library/", include("library.urls")),
    # REST-style JSON API
    path("api/", include("api.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler400 = "dashboard.views.error_400"
handler403 = "dashboard.views.error_403"
handler404 = "dashboard.views.error_404"
handler500 = "dashboard.views.error_500"
