# organizationApp/urls.py
from django.urls import path
from . import views

app_name = "organizationApp"

urlpatterns = [
    path("", views.index, name="index"),
    path("login/", views.organization_login, name="organizationApp-login"),  # अपना असली view नाम लिखें
]