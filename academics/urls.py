"""URL routes for academics module."""

from django.urls import path
from academics import views

urlpatterns = [
    path("departments/", views.manage_departments_view, name="manage_departments"),
    path("courses/", views.manage_courses_view, name="manage_courses"),
    path("subjects/", views.manage_subjects_view, name="manage_subjects"),
    path("timetable/", views.timetable_view, name="timetable"),
    path("materials/", views.study_materials_view, name="study_materials"),
    path("materials/<str:material_id>/download/", views.download_material_view, name="download_material"),
    path("announcements/", views.announcements_manage_view, name="announcements_hub"),
    path("events/", views.manage_events_view, name="manage_events"),
    path("calendar/", views.academic_calendar_view, name="academic_calendar"),
    path("leave/", views.leave_requests_view, name="leave_requests"),
]
