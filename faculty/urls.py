"""URL routes for faculty module."""

from django.urls import path
from faculty import views

urlpatterns = [
    path("", views.faculty_dashboard_view, name="faculty_dashboard"),
    path("classes/", views.faculty_classes_view, name="faculty_classes"),
    path("assignments/", views.faculty_assignments_view, name="faculty_assignments"),
    path("assignments/<str:assignment_id>/submissions/", views.review_submissions_view, name="review_submissions"),
    path("submissions/<str:submission_id>/download/", views.download_submission_view, name="download_submission"),
    path("analytics/", views.faculty_analytics_view, name="faculty_analytics"),
    path("manage/", views.manage_faculty_view, name="manage_faculty"),
]
