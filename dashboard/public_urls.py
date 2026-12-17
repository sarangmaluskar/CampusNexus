"""Public website URL routing."""

from django.urls import path
from dashboard import views

urlpatterns = [
    path("", views.home_view, name="home"),
    path("about/", views.about_view, name="about"),
    path("departments/", views.public_departments_view, name="public_departments"),
    path("courses/", views.public_courses_view, name="public_courses"),
    path("faculty-directory/", views.public_faculty_view, name="public_faculty"),
    path("admissions/", views.admissions_info_view, name="admissions_info"),
    path("gallery/", views.gallery_view, name="gallery"),
    path("events/", views.public_events_view, name="public_events"),
    path("contact/", views.contact_view, name="contact"),
    path("search/", views.global_search_view, name="global_search"),
]
