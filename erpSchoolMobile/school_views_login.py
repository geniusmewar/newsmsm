from functools import wraps
from urllib.parse import quote
import uuid

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache

from organizationApp.models import Organization, OrganizationMembership

User = get_user_model()

ROLE_ALLOWED_MEMBERSHIP_ROLES = {
    "admin": {
        OrganizationMembership.Role.OWNER,
        OrganizationMembership.Role.ADMIN,
    },
    "staff": {
        OrganizationMembership.Role.OWNER,
        OrganizationMembership.Role.ADMIN,
        OrganizationMembership.Role.MANAGER,
        OrganizationMembership.Role.MEMBER,
    },
    "parent": {
        OrganizationMembership.Role.VIEWER,
        OrganizationMembership.Role.MEMBER,
    },
    "student": {
        OrganizationMembership.Role.VIEWER,
        OrganizationMembership.Role.MEMBER,
    },
}


def _resolve_user_by_identifier(identifier: str):
    """Find a user by email or username (case-insensitive)."""
    identifier = (identifier or "").strip()
    if not identifier:
        return None

    username_field = getattr(User, "USERNAME_FIELD", "username")
    query = Q(**{f"{username_field}__iexact": identifier})

    if hasattr(User, "email"):
        query |= Q(email__iexact=identifier)

    return User.objects.filter(query, is_active=True).first()


def _get_safe_redirect_url(request, next_url: str, fallback_name: str = "erpSchoolMobile:school-dashboard"):
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return fallback_name


@never_cache
def school_login(request):
    """Organization-scoped login view for erpSchoolMobile."""
    schools_qs = (
        Organization.objects.filter(
            is_active=True,
            deleted_at__isnull=True,
        )
        .exclude(status=Organization.Status.SUSPENDED)
        .order_by("display_name", "name")
    )

    next_url = (request.POST.get("next") or request.GET.get("next") or "").strip()
    selected_school_id = (request.POST.get("school_id") or "").strip()
    selected_user_type = (request.POST.get("user_type") or "staff").strip().lower()

    if request.method == "POST":
        identifier = (request.POST.get("email") or "").strip()
        password = request.POST.get("password") or ""
        student_dob = (request.POST.get("student_dob") or "").strip()

        if selected_user_type not in ROLE_ALLOWED_MEMBERSHIP_ROLES:
            selected_user_type = "staff"

        try:
            org_uuid = uuid.UUID(selected_school_id)
        except (ValueError, TypeError):
            messages.error(request, "कृपया मान्य Organization / School चुनें।")
            return render(
                request,
                "erpSchoolMobile/school_login.html",
                {
                    "schools": schools_qs,
                    "next": next_url,
                    "selected_school_id": "",
                    "selected_user_type": selected_user_type,
                },
            )

        organization = Organization.objects.filter(
            id=org_uuid,
            is_active=True,
            deleted_at__isnull=True,
        ).first()

        if not organization:
            messages.error(request, "चयनित Organization उपलब्ध नहीं है।")
        elif organization.status == Organization.Status.SUSPENDED:
            messages.error(request, "यह Organization फ़िलहाल Suspended है।")
        elif organization.status == Organization.Status.INACTIVE:
            messages.error(request, "यह Organization Inactive है।")
        elif not identifier or not password:
            messages.error(request, "Email/Username और Password दोनों आवश्यक हैं।")
        elif selected_user_type == "student" and not student_dob:
            messages.error(request, "Student login के लिए Date of Birth आवश्यक है।")
        else:
            user_obj = _resolve_user_by_identifier(identifier)
            auth_username = getattr(user_obj, User.USERNAME_FIELD) if user_obj else identifier
            user = authenticate(request, username=auth_username, password=password)

            if user is None:
                messages.error(request, "गलत Login ID या Password।")
            elif not user.is_active:
                messages.error(request, "आपका Account inactive है।")
            else:
                membership = (
                    OrganizationMembership.objects.select_related("organization")
                    .filter(
                        organization=organization,
                        user=user,
                        is_active=True,
                    )
                    .first()
                )

                is_owner = organization.owner_id == user.id
                if not membership and not (is_owner and selected_user_type in {"admin", "staff"}):
                    messages.error(
                        request,
                        f"आपका account '{organization.display_name or organization.name}' से जुड़ा नहीं है।",
                    )
                else:
                    effective_role = (
                        membership.role
                        if membership
                        else OrganizationMembership.Role.OWNER
                    )
                    allowed_roles = ROLE_ALLOWED_MEMBERSHIP_ROLES[selected_user_type]

                    if not user.is_superuser and effective_role not in allowed_roles:
                        messages.error(
                            request,
                            f"इस Organization में '{selected_user_type}' role की अनुमति नहीं है।",
                        )
                    else:
                        login(request, user)

                        request.session["active_org_id"] = str(organization.id)
                        request.session["active_org_code"] = organization.code
                        request.session["active_org_name"] = (
                            organization.display_name or organization.name
                        )
                        request.session["active_org_role"] = effective_role
                        request.session["active_login_user_type"] = selected_user_type

                        if membership and not membership.is_default:
                            has_other_default = (
                                OrganizationMembership.objects.filter(
                                    user=user,
                                    is_default=True,
                                    is_active=True,
                                )
                                .exclude(id=membership.id)
                                .exists()
                            )
                            if not has_other_default:
                                membership.is_default = True
                                membership.save(update_fields=["is_default", "updated_at"])

                        return redirect(_get_safe_redirect_url(request, next_url))

    return render(
        request,
        "erpSchoolMobile/school_login.html",
        {
            "schools": schools_qs,
            "next": next_url,
            "selected_school_id": selected_school_id,
            "selected_user_type": selected_user_type,
        },
    )


def org_login_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        org_id = request.session.get("active_org_id")
        if not request.user.is_authenticated or not org_id:
            for k in (
                "organization_id",
                "active_org_id",
                "active_org_code",
                "active_org_name",
                "active_org_role",
                "active_login_user_type",
            ):
                request.session.pop(k, None)
            messages.warning(request, "कृपया पहले Organization / School Login करें।")
            next_q = quote(request.get_full_path(), safe="/?=&")
            return redirect(f"/erpSchoolMobile/login/?next={next_q}")

        org_exists = (
            Organization.objects.filter(
                id=org_id,
                is_active=True,
                deleted_at__isnull=True,
            )
            .exclude(status=Organization.Status.SUSPENDED)
            .exists()
        )
        if not org_exists:
            request.session.pop("active_org_id", None)
            messages.error(request, "आपका चयनित Organization अब active नहीं है।")
            return redirect("erpSchoolMobile:login")

        return view_func(request, *args, **kwargs)

    return _wrapped
