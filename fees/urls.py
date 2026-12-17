"""URL routes for fees module."""

from django.urls import path
from fees import views

urlpatterns = [
    path("manage/", views.manage_fees_view, name="manage_fees"),
    path("my/", views.student_fees_view, name="student_fees"),
    path("receipt/<str:payment_id>/pdf/", views.download_receipt_pdf_view, name="fee_receipt_pdf"),
]
