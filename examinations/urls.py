"""URL routes for examinations module."""

from django.urls import path
from examinations import views

urlpatterns = [
    path("manage/", views.manage_exams_view, name="manage_exams"),
    path("marks/", views.upload_marks_view, name="upload_marks"),
    path("my-results/", views.student_results_view, name="student_results"),
    path("report-card/pdf/", views.download_report_card_pdf_view, name="my_report_card_pdf"),
    path("report-card/pdf/<str:student_id>/", views.download_report_card_pdf_view, name="student_report_card_pdf"),
]
