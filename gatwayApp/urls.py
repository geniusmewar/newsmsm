from django.urls import path
from . import views

app_name = 'gatwayApp'

urlpatterns = [
    path("", views.getway_checkout, name="getway_checkout"),
    path("create-order/", views.create_razorpay_order, name="create_order"),
    path("verify-payment/", views.verify_razorpay_payment, name="verify_payment"),  
    path("login/", views.school_login, name="school-login"),  
    path("getway-dashboard/", views.getway_dashboard, name="getway_dashboard"),
  
    
]