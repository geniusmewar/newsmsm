from datetime import datetime

from django.apps import apps
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from organizationApp.models import Organization
from .school_views_login import org_login_required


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


def _parse_datetime(value: str):
    if not value:
        return None
    raw = value.strip()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            if timezone.is_naive(dt):
                return timezone.make_aware(dt, timezone.get_current_timezone())
            return dt
        except ValueError:
            continue
    return None


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


@never_cache
@org_login_required
def school_homework(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    HomeworkModel = _get_model("erpSchools", "Homework") or _get_model("erpSchools", "Assignment")
    ClassModel = _get_model("erpSchools", "SchoolClass") or _get_model("erpSchools", "ClassRoom")
    SectionModel = _get_model("erpSchools", "Section")
    SubjectModel = _get_model("erpSchools", "Subject")

    homeworks_qs = (
        HomeworkModel.objects.filter(**_org_filter_kwargs(HomeworkModel, school))
        if HomeworkModel
        else []
    )
    if HomeworkModel and _has_field(HomeworkModel, "due_date"):
        homeworks_qs = homeworks_qs.order_by("-due_date", "-id")
    elif HomeworkModel:
        homeworks_qs = homeworks_qs.order_by("-id")

    homeworks = list(homeworks_qs[:200])
    published_count = sum(1 for h in homeworks if getattr(h, "status", "") == "Published")
    draft_count = sum(1 for h in homeworks if getattr(h, "status", "") == "Draft")

    classes = (
        list(ClassModel.objects.filter(**_org_filter_kwargs(ClassModel, school)).order_by("name"))
        if ClassModel
        else []
    )
    sections = (
        list(SectionModel.objects.filter(**_org_filter_kwargs(SectionModel, school)).order_by("name"))
        if SectionModel
        else []
    )
    subjects = (
        list(SubjectModel.objects.filter(**_org_filter_kwargs(SubjectModel, school)).order_by("name"))
        if SubjectModel
        else []
    )

    context = {
        "school": school,
        "homeworks": homeworks,
        "published_count": published_count,
        "draft_count": draft_count,
        "classes": classes,
        "sections": sections,
        "subjects": subjects,
    }
    return render(request, "erpSchoolMobile/school_homework.html", context)


@never_cache
@org_login_required
@require_POST
def api_save_homework(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    HomeworkModel = _get_model("erpSchools", "Homework") or _get_model("erpSchools", "Assignment")
    if not HomeworkModel:
        return JsonResponse({"success": False, "message": "Homework model not found."}, status=400)

    title = (request.POST.get("title") or "").strip()
    if not title:
        return JsonResponse({"success": False, "message": "Homework title ज़रूरी है।"}, status=400)

    hw_id = (request.POST.get("homework_id") or "").strip()
    if hw_id:
        hw = HomeworkModel.objects.filter(
            pk=hw_id, **_org_filter_kwargs(HomeworkModel, school)
        ).first()
        if not hw:
            return JsonResponse({"success": False, "message": "Homework not found."}, status=404)
    else:
        hw = HomeworkModel(**_org_filter_kwargs(HomeworkModel, school))

    _set_if_field(hw, "title", title)
    _set_if_field(hw, "homework_type", (request.POST.get("homework_type") or "Regular").strip())
    _set_if_field(hw, "priority", (request.POST.get("priority") or "Normal").strip())
    _set_if_field(hw, "status", (request.POST.get("status") or "Published").strip())
    _set_if_field(hw, "description", (request.POST.get("description") or "").strip())

    due_dt = _parse_datetime(request.POST.get("due_date", ""))
    if due_dt:
        _set_if_field(hw, "due_date", due_dt)

    class_id = (request.POST.get("class_id") or "").strip()
    section_id = (request.POST.get("section_id") or "").strip()
    subject_id = (request.POST.get("subject_id") or "").strip()

    if class_id:
        _set_if_field(hw, "class_id_id", class_id)
        _set_if_field(hw, "academic_class_id", class_id)
        _set_if_field(hw, "class_id", class_id)
    if section_id:
        _set_if_field(hw, "section_id_id", section_id)
        _set_if_field(hw, "section_id", section_id)
    if subject_id:
        _set_if_field(hw, "subject_id", subject_id)

    if _has_field(HomeworkModel, "teacher") and getattr(hw, "teacher_id", None) is None:
        EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Teacher")
        if EmployeeModel and request.user.is_authenticated:
            emp = EmployeeModel.objects.filter(
                user=request.user, **_org_filter_kwargs(EmployeeModel, school)
            ).first()
            if emp:
                hw.teacher = emp

    hw.save()
    return JsonResponse({"success": True, "id": str(hw.pk), "message": "Homework saved successfully."})


@never_cache
@org_login_required
@require_POST
def api_delete_homework(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    HomeworkModel = _get_model("erpSchools", "Homework") or _get_model("erpSchools", "Assignment")
    hw_id = (request.POST.get("homework_id") or "").strip()
    hw = (
        HomeworkModel.objects.filter(pk=hw_id, **_org_filter_kwargs(HomeworkModel, school)).first()
        if HomeworkModel and hw_id
        else None
    )
    if not hw:
        return JsonResponse({"success": False, "message": "Homework not found."}, status=404)

    hw.delete()
    return JsonResponse({"success": True, "message": "Homework deleted successfully."})
