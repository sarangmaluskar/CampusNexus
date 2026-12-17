"""Admin Portal URL routing."""

from django.urls import path
from dashboard import views

urlpatterns = [
    path("", views.admin_dashboard_view, name="admin_dashboard"),
    path("reports/", views.reports_center_view, name="reports_center"),
    path("reports/export/<str:report_type>/<str:fmt>/", views.export_report_view, name="export_report"),
    path("messages/", views.contact_messages_view, name="contact_messages"),
]
