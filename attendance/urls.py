"""URL routes for attendance module."""

from django.urls import path
from attendance import views

urlpatterns = [
    path("mark/", views.mark_attendance_view, name="mark_attendance"),
    path("my/", views.student_attendance_view, name="student_attendance"),
]
