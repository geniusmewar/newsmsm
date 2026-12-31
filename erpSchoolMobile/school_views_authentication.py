from datetime import datetime
from functools import wraps
from urllib.parse import quote

from django.apps import apps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout as auth_logout
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache

from organizationApp.models import Organization, OrganizationMembership

ROLE_TO_MEMBERSHIP_ROLES = {
    "admin": {"owner", "admin"},
    "staff": {"owner", "admin", "manager", "member", "viewer"},
    "parent": {"member", "viewer"},
    "student": {"member", "viewer"},
}

ROLE_DASHBOARD_ROUTES = {
    "admin": (
        "erpSchoolMobile:school-dashboard",
        "erpSchoolMobile:admin_dashboard",
    ),
    "staff": (
        "erpSchoolMobile:staff_dashboard",
        "erpSchoolMobile:school-dashboard",
    ),
    "parent": (
        "erpSchoolMobile:parent_dashboard",
        "erpSchoolMobile:school-dashboard",
    ),
    "student": (
        "erpSchoolMobile:student_dashboard",
        "erpSchoolMobile:school-dashboard",
    ),
}

SESSION_KEYS_TO_CLEAR = (
    "organization_id",
    "active_org_id",
    "active_org_code",
    "active_org_name",
    "active_org_role",
    "active_login_user_type",
    "active_school_id",
    "active_school_name",
    "active_login_role",
)


def _get_safe_redirect_url(request, next_url: str):
    if not next_url:
        return None
    clean_next = next_url.strip()
    if clean_next.startswith("/erpSchoolMobile/login"):
        return None
    if url_has_allowed_host_and_scheme(
        url=clean_next,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return clean_next
    return None


def _get_active_schools():
    return (
        Organization.objects.filter(
            org_type=Organization.OrgType.SCHOOL_INSTITUTE,
            is_active=True,
            deleted_at__isnull=True,
        )
        .exclude(status=Organization.Status.SUSPENDED)
        .order_by("name")
    )


def _resolve_dashboard_url(user_type: str) -> str:
    candidates = ROLE_DASHBOARD_ROUTES.get(
        user_type, ("erpSchoolMobile:school-dashboard",)
    )
    for route_name in candidates:
        try:
            return reverse(route_name)
        except NoReverseMatch:
            continue
    return reverse("erpSchoolMobile:school-dashboard")


def _sync_school_session(request, school: Organization, user_type: str, role: str = ""):
    school_label = getattr(school, "display_name", None) or school.name
    resolved_role = role or request.session.get("active_org_role") or user_type
    request.session["organization_id"] = str(school.id)
    request.session["active_org_id"] = str(school.id)
    request.session["active_org_code"] = getattr(school, "code", "") or ""
    request.session["active_org_name"] = school_label
    request.session["active_org_role"] = resolved_role
    request.session["active_login_user_type"] = user_type
    request.session["active_school_id"] = str(school.id)
    request.session["active_school_name"] = school_label
    request.session["active_login_role"] = user_type


def _infer_user_type_from_membership(membership: OrganizationMembership, user) -> str:
    role = (getattr(membership, "role", "") or "").lower()
    if role in {"owner", "admin"} or user.is_superuser:
        return "admin"
    if role in {"manager", "staff", "teacher"}:
        return "staff"
    if role in {"parent", "guardian"}:
        return "parent"
    if role in {"student", "learner"}:
        return "student"
    return "staff"


def _resolve_logged_in_user_school_and_type(request, schools):
    session_org_id = (
        request.session.get("active_org_id")
        or request.session.get("active_school_id")
        or request.session.get("organization_id")
        or ""
    )
    session_user_type = (
        request.session.get("active_login_user_type")
        or request.session.get("active_login_role")
        or ""
    ).strip().lower()

    school = None
    if session_org_id:
        school = schools.filter(pk=session_org_id).first()

    user = request.user
    membership = None
    if school:
        membership = OrganizationMembership.objects.filter(
            organization=school,
            user=user,
            is_active=True,
        ).first()
    else:
        membership = (
            OrganizationMembership.objects.filter(
                user=user,
                is_active=True,
                organization__in=schools,
            )
            .select_related("organization")
            .first()
        )
        if membership:
            school = membership.organization

    if not school:
        school = schools.filter(owner=user).first()

    if not school:
        return None, "", ""

    if session_user_type in ROLE_TO_MEMBERSHIP_ROLES:
        user_type = session_user_type
    elif school.owner_id == user.id or user.is_superuser:
        user_type = "admin"
    elif membership:
        user_type = _infer_user_type_from_membership(membership, user)
    elif user.is_staff:
        user_type = "staff"
    else:
        user_type = "staff"

    membership_role = membership.role if membership else ("owner" if school.owner_id == user.id else user_type)
    return school, user_type, membership_role


def _parse_dob(value: str):
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _verify_student_dob(user, school, dob_str: str) -> bool:
    dob = _parse_dob(dob_str)
    if not dob:
        return False
    try:
        StudentModel = apps.get_model("erpSchools", "Student")
    except LookupError:
        return True
    if StudentModel is None:
        return True

    field_names = {f.name for f in StudentModel._meta.get_fields() if hasattr(f, "name")}
    if "dob" not in field_names and "date_of_birth" not in field_names:
        return True

    qs = StudentModel.objects.filter(user=user)
    if "organization" in field_names:
        qs = qs.filter(organization=school)
    elif "school" in field_names:
        qs = qs.filter(school=school)

    student = qs.first()
    if not student:
        return False

    actual_dob = getattr(student, "dob", None) or getattr(student, "date_of_birth", None)
    return actual_dob == dob


def org_login_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            login_url = reverse("erpSchoolMobile:login")
            next_param = quote(request.get_full_path(), safe="/?=&")
            return redirect(f"{login_url}?next={next_param}")

        org_id = request.session.get("active_org_id") or request.session.get("active_school_id")
        if not org_id:
            messages.warning(request, "कृपया पहले Organization / School Login करें।")
            return redirect("erpSchoolMobile:login")

        school = (
            Organization.objects.filter(
                id=org_id,
                is_active=True,
                deleted_at__isnull=True,
            )
            .exclude(status=Organization.Status.SUSPENDED)
            .first()
        )
        if not school:
            messages.warning(request, "आपका School session समाप्त हो गया है।")
            return redirect("erpSchoolMobile:login")

        if not request.session.get("active_org_id"):
            request.session["active_org_id"] = str(school.id)
        if not request.session.get("active_school_id"):
            request.session["active_school_id"] = str(school.id)

        return view_func(request, *args, **kwargs)

    return _wrapped


@never_cache
def school_login(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    schools = _get_active_schools()

    if request.user.is_authenticated and request.user.is_active:
        school, user_type, membership_role = _resolve_logged_in_user_school_and_type(request, schools)
        if school and user_type:
            _sync_school_session(request, school, user_type=user_type, role=membership_role)
            safe_next = _get_safe_redirect_url(request, next_url)
            return redirect(safe_next or _resolve_dashboard_url(user_type))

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

        if user_type == "student" and not _verify_student_dob(user, school, student_dob):
            messages.error(request, "Student Date of Birth मेल नहीं खाती।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {"schools": schools, "next": next_url},
            )

        login(request, user)
        membership_role = membership.role if membership else "owner"
        _sync_school_session(request, school, user_type=user_type, role=membership_role)

        safe_next = _get_safe_redirect_url(request, next_url)
        if safe_next:
            return redirect(safe_next)

        return redirect(_resolve_dashboard_url(user_type))

    return render(
        request,
        "erpSchoolMobile/school_login.html",
        {"schools": schools, "next": next_url},
    )


@never_cache
def school_logout(request):
    for key in SESSION_KEYS_TO_CLEAR:
        request.session.pop(key, None)
    auth_logout(request)
    return redirect("erpSchoolMobile:login")
