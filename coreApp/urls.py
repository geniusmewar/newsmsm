from django.urls import path
from . import views

app_name = "coreApp"

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("products/", views.products, name="products"),
    path("team/", views.teams, name="teams"),
    path("contact/", views.contact, name="contact"),
    path("services/", views.services, name="services"),
    path("terms/", views.terms, name="terms"),
    path("privacy/", views.privacy, name="privacy"),
    path("refund-policy/", views.refund_policy_view, name="refund_policy"),
    path("shipping-delivery/", views.shipping_policy_view, name="shipping_delivery"),
    path("start/", views.start, name="start"),
    path("registration/", views.organization_registration, name="organization_registration"),
]
