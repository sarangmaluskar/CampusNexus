"""URL routes for students module."""

from django.urls import path
from students import views

urlpatterns = [
    path("", views.student_dashboard_view, name="student_dashboard"),
    path("profile/", views.student_profile_view, name="student_profile"),
    path("id-card/", views.student_id_card_view, name="student_id_card"),
    path("assignments/", views.student_assignments_view, name="student_assignments"),
    path("manage/", views.manage_students_view, name="manage_students"),
]
