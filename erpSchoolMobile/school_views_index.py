from django.contrib.auth import logout as auth_logout
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from organizationApp.models import Organization
from .school_views_login import org_login_required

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


def _get_active_school(request):
    org_id = request.session.get("active_org_id")
    if not org_id:
        return None
    return (
        Organization.objects.filter(
            id=org_id,
            is_active=True,
            deleted_at__isnull=True,
        )
        .exclude(status=Organization.Status.SUSPENDED)
        .first()
    )


@never_cache
@org_login_required
def index(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    context = {
        "school": school,
        "active_org_id": str(school.id),
        "active_org_name": school.display_name or school.name,
        "active_org_role": request.session.get("active_org_role", ""),
    }
    return render(request, "erpSchoolMobile/school-dashboard.html", context)


@never_cache
def school_logout(request):
    for key in SESSION_KEYS_TO_CLEAR:
        request.session.pop(key, None)
    auth_logout(request)
    return redirect("erpSchoolMobile:login")
