"""URL routing for admissions module."""

from django.urls import path
from admissions import views

urlpatterns = [
    path("apply/", views.apply_admission_view, name="admission_apply"),
    path("track/", views.track_admission_view, name="admission_track"),
    path("manage/", views.manage_admissions_view, name="manage_admissions"),
]
