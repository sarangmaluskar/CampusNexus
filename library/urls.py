"""URL routes for library module."""

from django.urls import path
from library import views

urlpatterns = [
    path("manage/", views.manage_library_view, name="manage_library"),
    path("my/", views.my_library_view, name="my_library"),
]
