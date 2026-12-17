"""REST API URL routing."""

from django.urls import path
from api import views

urlpatterns = [
    path("health/", views.health_api, name="api_health"),
    path("analytics/", views.analytics_api, name="api_analytics"),
    path("search/", views.global_search_api, name="api_search"),
    path("departments/", views.departments_api, name="api_departments"),
    path("departments/<str:dept_id>/", views.department_detail_api, name="api_department_detail"),
    path("courses/", views.courses_api, name="api_courses"),
    path("courses/<str:course_id>/", views.course_detail_api, name="api_course_detail"),
    path("students/", views.students_api, name="api_students"),
    path("students/<str:student_id>/", views.student_detail_api, name="api_student_detail"),
    path("books/", views.books_api, name="api_books"),
    path("books/<str:book_id>/", views.book_detail_api, name="api_book_detail"),
    path("announcements/", views.announcements_api, name="api_announcements"),
    path("notifications/", views.notifications_api, name="api_notifications"),
    path("contact/", views.contact_api, name="api_contact"),
]
