from django.db import models

# Create your models here.
from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from organizationApp.models import Organization, OrganizationMembership

# Organization & OrganizationMembership को अपने app के सही import path से import करें:
# from organizations.models import Organization, OrganizationMembership


ROLE_TO_MEMBERSHIP_ROLES = {
    "admin": {"owner", "admin"},
    "staff": {"owner", "admin", "manager", "member", "viewer"},
    "parent": {"member", "viewer"},
    "student": {"member", "viewer"},
}


def _get_safe_redirect_url(request, next_url):
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return None


def school_login(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""

    schools = (
        Organization.objects.filter(
            org_type=Organization.OrgType.SCHOOL_INSTITUTE,
            is_active=True,
            deleted_at__isnull=True,
        )
        .exclude(status=Organization.Status.SUSPENDED)
        .order_by("name")
    )

    if request.method == "POST":
        school_id = (request.POST.get("school_id") or "").strip()
        user_type = (request.POST.get("user_type") or "staff").strip().lower()
        identifier = (request.POST.get("email") or "").strip()
        password = request.POST.get("password") or ""
        student_dob = (request.POST.get("student_dob") or "").strip()

        if not school_id:
            messages.error(request, "कृपया पहले अपना School चुनें।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        if user_type not in ROLE_TO_MEMBERSHIP_ROLES:
            messages.error(request, "अमान्य login role चुना गया है।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        if not identifier or not password:
            messages.error(request, "Email/Username और Password दोनों भरें।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        if user_type == "student" and not student_dob:
            messages.error(request, "Student login के लिए Date of Birth ज़रूरी है।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        school = schools.filter(pk=school_id).first()
        if not school:
            messages.error(request, "चयनित School active नहीं है या मौजूद नहीं है।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        user = authenticate(request, username=identifier, password=password)
        if user is None:
            messages.error(request, "Invalid login credentials। कृपया दोबारा जांचें।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        if not user.is_active:
            messages.error(request, "यह account inactive है।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        allowed_roles = ROLE_TO_MEMBERSHIP_ROLES[user_type]
        membership = OrganizationMembership.objects.filter(
            organization=school,
            user=user,
            is_active=True,
            role__in=allowed_roles,
        ).first()

        # यदि superuser/owner है और membership row नहीं है तो handle करें (ज़रूरत अनुसार)
        if not membership and not (user_type == "admin" and school.owner_id == user.id):
            messages.error(
                request,
                f"आपका account इस school में '{user_type}' role के लिए mapped नहीं है।",
            )
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        # Student DOB verification (यदि आपके Student profile model में dob field जुड़ा हो):
        # if user_type == "student":
        #     if not verify_student_dob(user=user, school=school, dob=student_dob):
        #         messages.error(request, "Student Date of Birth मेल नहीं खाती।")
        #         return render(...)

        login(request, user)
        request.session["active_school_id"] = str(school.id)
        request.session["active_school_name"] = school.display_name or school.name
        request.session["active_login_role"] = user_type

        safe_next = _get_safe_redirect_url(request, next_url)
        if safe_next:
            return redirect(safe_next)

        role_redirects = {
            "admin": "erpSchoolMobile:admin_dashboard",
            "staff": "erpSchoolMobile:staff_dashboard",
            "parent": "erpSchoolMobile:parent_dashboard",
            "student": "erpSchoolMobile:student_dashboard",
        }
        return redirect(role_redirects.get(user_type, "erpSchoolMobile:login"))

    return render(
        request,
        "erpSchoolMobile/school_login.html",
        {"schools": schools, "next": next_url},
    )
