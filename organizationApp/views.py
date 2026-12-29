# organizationApp/views.py
from django.http import HttpResponse
from django.shortcuts import render


def index(request):
    return HttpResponse("Organization App Index")


def organization_login(request):
    # यदि आपके पास लॉगिन टेम्प्लेट है तो render() इस्तेमाल करें:
    # return render(request, "organizationApp/login.html")
    return HttpResponse("Organization Login")