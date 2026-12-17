"""URL routing for accounts and user management."""

from django.urls import path
from accounts import views

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("login/student/", views.student_login_view, name="student_login"),
    path("login/faculty/", views.faculty_login_view, name="faculty_login"),
    path("login/admin/", views.admin_login_view, name="admin_login"),
    path("register/", views.register_view, name="register"),
    path("google/login/", views.google_login_view, name="google_login"),
    path("google/callback/", views.google_callback_view, name="google_callback"),
    path("logout/", views.logout_view, name="logout"),
    path("change-password/", views.change_password_view, name="change_password"),
    path("profile-avatar/", views.upload_avatar_view, name="upload_avatar"),
    path("notifications/", views.notifications_view, name="notifications"),
    path("notifications/<str:notif_id>/read/", views.mark_notification_read_view, name="mark_notification_read"),
    path("notifications/read-all/", views.mark_all_notifications_read_view, name="mark_all_notifications_read"),
    path("users/", views.manage_users_view, name="manage_users"),
]
