from django.apps import apps
from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from organizationApp.models import Organization
from .school_views_authentication import org_login_required


def _get_model(app_label: str, model_name: str):
    try:
        return apps.get_model(app_label, model_name)
    except LookupError:
        return None


def _has_field(model, field_name: str) -> bool:
    if model is None:
        return False
    return any(getattr(f, "name", None) == field_name for f in model._meta.get_fields())


def _org_filter_kwargs(model, school: Organization) -> dict:
    if model is None:
        return {}
    if _has_field(model, "organization"):
        return {"organization": school}
    if _has_field(model, "school"):
        return {"school": school}
    return {}


def _get_active_school(request):
    org_id = request.session.get("active_org_id") or request.session.get("active_school_id")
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


def _base_context(request, school: Organization, role_label: str) -> dict:
    return {
        "school": school,
        "role_label": role_label,
        "active_org_id": str(school.id),
        "active_org_name": getattr(school, "display_name", None) or school.name,
        "active_org_role": request.session.get("active_org_role", ""),
        "active_login_user_type": request.session.get("active_login_user_type", ""),
    }


@never_cache
@org_login_required
def staff_dashboard(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    StudentModel = _get_model("erpSchools", "Student")
    HomeworkModel = _get_model("erpSchools", "Homework") or _get_model("erpSchools", "Assignment")
    AttendanceModel = _get_model("erpSchools", "StudentAttendance") or _get_model("erpSchools", "Attendance")

    total_students = (
        StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school)).count()
        if StudentModel
        else 0
    )
    homework_count = (
        HomeworkModel.objects.filter(**_org_filter_kwargs(HomeworkModel, school)).count()
        if HomeworkModel
        else 0
    )

    attendance_pct = "0%"
    if AttendanceModel:
        qs = AttendanceModel.objects.filter(**_org_filter_kwargs(AttendanceModel, school))
        today = timezone.localdate()
        if _has_field(AttendanceModel, "date"):
            qs = qs.filter(date=today)
        total = qs.count()
        if total:
            present = qs.filter(status__iexact="present").count() if _has_field(AttendanceModel, "status") else 0
            attendance_pct = f"{round((present / total) * 100)}%"

    context = _base_context(request, school, "Staff")
    context.update(
        {
            "total_students": total_students,
            "homework_count": homework_count,
            "attendance_pct": attendance_pct,
        }
    )
    return render(request, "erpSchoolMobile/school-dashboard.html", context)


@never_cache
@org_login_required
def student_dashboard(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    StudentModel = _get_model("erpSchools", "Student")
    student_profile = None
    if StudentModel and _has_field(StudentModel, "user"):
        student_profile = (
            StudentModel.objects.filter(
                user=request.user,
                **_org_filter_kwargs(StudentModel, school),
            )
            .first()
        )

    HomeworkModel = _get_model("erpSchools", "Homework") or _get_model("erpSchools", "Assignment")
    homeworks = (
        list(HomeworkModel.objects.filter(**_org_filter_kwargs(HomeworkModel, school)).order_by("-id")[:10])
        if HomeworkModel
        else []
    )

    context = _base_context(request, school, "Student")
    context.update(
        {
            "student_profile": student_profile,
            "homeworks": homeworks,
        }
    )
    return render(request, "erpSchoolMobile/school-dashboard.html", context)


@never_cache
@org_login_required
def parent_dashboard(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    StudentModel = _get_model("erpSchools", "Student")
    children = []
    if StudentModel:
        qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
        if _has_field(StudentModel, "parent"):
            children = list(qs.filter(parent=request.user)[:10])
        elif _has_field(StudentModel, "guardian_user"):
            children = list(qs.filter(guardian_user=request.user)[:10])

    context = _base_context(request, school, "Parent")
    context.update({"children": children})
    return render(request, "erpSchoolMobile/school-dashboard.html", context)
