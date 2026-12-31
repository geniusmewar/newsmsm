from rest_framework.permissions import BasePermission

from organizationApp.models import Organization, OrganizationMembership


def get_request_organization(request):
    """Resolve active school/organization from header, query/body, or session."""
    org_id = (
        request.headers.get("X-Organization-Id")
        or request.headers.get("X-School-Id")
        or request.query_params.get("organization_id")
        or (request.data.get("organization_id") if hasattr(request, "data") else None)
        or request.session.get("active_org_id")
        or request.session.get("active_school_id")
        or request.session.get("organization_id")
    )
    if not org_id:
        return None
    return (
        Organization.objects.filter(
            pk=org_id,
            org_type=Organization.OrgType.SCHOOL_INSTITUTE,
            is_active=True,
            deleted_at__isnull=True,
        )
        .exclude(status=Organization.Status.SUSPENDED)
        .first()
    )


class IsOrgMember(BasePermission):
    """Allow authenticated users who own or belong to the resolved school."""

    message = "Active school/organization membership required."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False

        school = get_request_organization(request)
        if not school:
            return False

        request.organization = school
        if user.is_superuser or school.owner_id == user.id:
            return True

        return OrganizationMembership.objects.filter(
            organization=school,
            user=user,
            is_active=True,
        ).exists()


class IsOrgStaffOrAdmin(IsOrgMember):
    """Restrict write/management endpoints to owners, admins, managers, or staff."""

    message = "Staff or admin privileges are required for this action."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True

        user = request.user
        school = getattr(request, "organization", None)
        if user.is_superuser or (school and school.owner_id == user.id):
            return True

        session_role = (
            request.session.get("active_login_user_type")
            or request.session.get("active_login_role")
            or ""
        ).lower()
        if session_role in {"admin", "staff"}:
            return True

        membership = OrganizationMembership.objects.filter(
            organization=school,
            user=user,
            is_active=True,
        ).first()
        role = (getattr(membership, "role", "") or "").lower()
        return role in {"owner", "admin", "manager", "staff", "teacher"}
