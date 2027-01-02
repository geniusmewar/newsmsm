from django.apps import apps
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from organizationApp.models import Organization
from .school_views_login import org_login_required


def _get_model(app_label: str, model_name: str):
    """Safely fetch a Django model if present in the project."""
    try:
        return apps.get_model(app_label, model_name)
    except LookupError:
        return None


def _scoped_queryset(model, school: Organization):
    """Return a queryset filtered by organization/school if supported, else empty."""
    if model is None:
        return []

    field_names = {f.name for f in model._meta.get_fields() if hasattr(f, "name")}
    qs = model.objects.all()

    if "is_active" in field_names:
        qs = qs.filter(is_active=True)

    if "organization" in field_names:
        return qs.filter(organization=school)
    if "school" in field_names:
        return qs.filter(school=school)
    return qs


@never_cache
@org_login_required
def academic_settings(request):
    """Render mobile Academic Settings hub with counts for the active organization."""
    org_id = request.session.get("active_org_id")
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
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    model_map = {
        "classes": _get_model("erpSchools", "SchoolClass") or _get_model("erpSchools", "ClassRoom"),
        "sections": _get_model("erpSchools", "Section"),
        "academic_years": _get_model("erpSchools", "AcademicYear") or _get_model("erpSchools", "Session"),
        "terms": _get_model("erpSchools", "Term"),
        "exams": _get_model("erpSchools", "ExamType") or _get_model("erpSchools", "Exam"),
        "shifts": _get_model("erpSchools", "Shift"),
        "mediums": _get_model("erpSchools", "Medium"),
        "categories": _get_model("erpSchools", "Category"),
        "subjects": _get_model("erpSchools", "Subject"),
        "religions": _get_model("erpSchools", "Religion"),
        "periods": _get_model("erpSchools", "Period"),
        "streams": _get_model("erpSchools", "Stream"),
        "grades": _get_model("erpSchools", "Grade"),
    }

    context = {
        "school": school,
        "active_org_id": str(school.id),
        "active_org_name": school.display_name or school.name,
        "active_org_role": request.session.get("active_org_role", ""),
    }
    for key, model in model_map.items():
        context[key] = _scoped_queryset(model, school)

    return render(request, "erpSchoolMobile/school_academic_settings.html", context)



def _render_setting_page(request, template_name: str, context_key: str, model_candidates: tuple[str, ...]):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    model = None
    for name in model_candidates:
        model = _get_model("erpSchools", name)
        if model is not None:
            break

    items = list(_scoped_queryset(model, school))
    return render(
        request,
        template_name,
        {
            "school": school,
            "active_org_id": str(school.id),
            "active_org_name": school.display_name or school.name,
            "active_org_role": request.session.get("active_org_role", ""),
            context_key: items,
        },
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
def school_classes_settings(request):
    return _render_setting_page(request, "erpSchoolMobile/school_classes_settings.html", "classes", ("SchoolClass", "ClassRoom"))


@never_cache
@org_login_required
def school_sections(request):
    return _render_setting_page(request, "erpSchoolMobile/school_sections.html", "sections", ("Section",))


@never_cache
@org_login_required
def school_sessions(request):
    return _render_setting_page(request, "erpSchoolMobile/school_sessions.html", "sessions", ("AcademicYear", "Session"))


@never_cache
@org_login_required
def school_terms(request):
    return _render_setting_page(request, "erpSchoolMobile/school_terms.html", "terms", ("Term",))


@never_cache
@org_login_required
def school_exams_settings(request):
    return _render_setting_page(request, "erpSchoolMobile/school_exams_settings.html", "exams", ("ExamType", "Exam"))


@never_cache
@org_login_required
def school_shifts(request):
    return _render_setting_page(request, "erpSchoolMobile/school_shifts.html", "shifts", ("Shift",))


@never_cache
@org_login_required
def school_mediums(request):
    return _render_setting_page(request, "erpSchoolMobile/school_mediums.html", "mediums", ("Medium",))


@never_cache
@org_login_required
def school_categories(request):
    return _render_setting_page(request, "erpSchoolMobile/school_categories.html", "categories", ("Category",))


@never_cache
@org_login_required
def school_subjects(request):
    return _render_setting_page(request, "erpSchoolMobile/school_subjects.html", "subjects", ("Subject",))


@never_cache
@org_login_required
def school_religions(request):
    return _render_setting_page(request, "erpSchoolMobile/school_religions.html", "religions", ("Religion",))


@never_cache
@org_login_required
def school_periods(request):
    return _render_setting_page(request, "erpSchoolMobile/school_periods.html", "periods", ("Period",))


@never_cache
@org_login_required
def school_periods_save(request):
    return _render_setting_page(request, "erpSchoolMobile/school_periods.html", "periods", ("Period",))


@never_cache
@org_login_required
def school_periods_load(request):
    return _render_setting_page(request, "erpSchoolMobile/school_periods.html", "periods", ("Period",))


@never_cache
@org_login_required
def school_streams(request):
    return _render_setting_page(request, "erpSchoolMobile/school_streams.html", "streams", ("Stream",))


@never_cache
@org_login_required
def school_grades(request):
    return _render_setting_page(request, "erpSchoolMobile/school_grades.html", "grades", ("Grade",))
