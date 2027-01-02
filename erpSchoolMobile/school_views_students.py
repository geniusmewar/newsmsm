import json
from datetime import datetime
from io import BytesIO

from django.apps import apps
from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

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


def _parse_date(value: str):
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _student_to_dict(student) -> dict:
    cls_obj = getattr(student, "current_class", None) or getattr(student, "academic_class", None)
    sec_obj = getattr(student, "current_section", None) or getattr(student, "section", None)
    dob = getattr(student, "date_of_birth", None)
    adm_date = getattr(student, "admission_date", None)
    return {
        "id": str(student.pk),
        "name": getattr(student, "full_name", "") or getattr(student, "name", ""),
        "full_name": getattr(student, "full_name", "") or getattr(student, "name", ""),
        "date_of_birth": dob.isoformat() if dob else "",
        "gender": getattr(student, "gender", "") or "",
        "father_name": getattr(student, "father_name", "") or "",
        "mother_name": getattr(student, "mother_name", "") or "",
        "roll_no": getattr(student, "roll_no", "") or getattr(student, "roll_number", "") or "",
        "roll_number": getattr(student, "roll_no", "") or getattr(student, "roll_number", "") or "",
        "admission_no": getattr(student, "admission_no", "") or "",
        "admission_date": adm_date.isoformat() if adm_date else "",
        "date_of_admission": adm_date.isoformat() if adm_date else "",
        "mobile_number": getattr(student, "mobile_number", "") or getattr(student, "phone", "") or "",
        "phone": getattr(student, "mobile_number", "") or getattr(student, "phone", "") or "",
        "email_address": getattr(student, "email_address", "") or getattr(student, "email", "") or "",
        "current_class_id": str(cls_obj.pk) if cls_obj else "",
        "current_section_id": str(sec_obj.pk) if sec_obj else "",
        "address_line_1": getattr(student, "address_line_1", "") or "",
        "is_verified": bool(getattr(student, "is_verified", False)),
    }


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


@never_cache
@org_login_required
def school_stuednts(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    StudentModel = _get_model("erpSchools", "Student")
    ClassModel = _get_model("erpSchools", "SchoolClass") or _get_model("erpSchools", "ClassRoom")
    SectionModel = _get_model("erpSchools", "Section")
    YearModel = _get_model("erpSchools", "AcademicYear") or _get_model("erpSchools", "Session")

    filter_class_id = (request.GET.get("class_id") or "").strip()
    filter_section_id = (request.GET.get("section_id") or "").strip()

    classes = list(ClassModel.objects.filter(**_org_filter_kwargs(ClassModel, school)).order_by("name")) if ClassModel else []
    sections = list(SectionModel.objects.filter(**_org_filter_kwargs(SectionModel, school)).order_by("name")) if SectionModel else []
    academic_years = list(YearModel.objects.filter(**_org_filter_kwargs(YearModel, school)).order_by("-id")) if YearModel else []

    students_qs = StudentModel.objects.none() if not StudentModel else StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
    if StudentModel and _has_field(StudentModel, "is_active"):
        students_qs = students_qs.filter(is_active=True)

    selected_class = None
    selected_section = None
    if filter_class_id and StudentModel:
        if _has_field(StudentModel, "current_class"):
            students_qs = students_qs.filter(current_class_id=filter_class_id)
        elif _has_field(StudentModel, "academic_class"):
            students_qs = students_qs.filter(academic_class_id=filter_class_id)
        selected_class = next((c for c in classes if str(c.pk) == filter_class_id), None)

    if filter_section_id and StudentModel:
        if _has_field(StudentModel, "current_section"):
            students_qs = students_qs.filter(current_section_id=filter_section_id)
        elif _has_field(StudentModel, "section"):
            students_qs = students_qs.filter(section_id=filter_section_id)
        selected_section = next((s for s in sections if str(s.pk) == filter_section_id), None)

    students = list(students_qs)
    male_count = sum(1 for s in students if (getattr(s, "gender", "") or "").lower() == "male")
    female_count = sum(1 for s in students if (getattr(s, "gender", "") or "").lower() == "female")

    student_limit = int(getattr(school, "student_limit", 0) or 500)
    remaining_slots = max(0, student_limit - len(students))

    context = {
        "school": school,
        "students": students,
        "classes": classes,
        "sections": sections,
        "academic_years": academic_years,
        "filter_class_id": filter_class_id,
        "filter_section_id": filter_section_id,
        "selected_class": selected_class,
        "selected_section": selected_section,
        "total_students": len(students),
        "male_count": male_count,
        "female_count": female_count,
        "student_limit": student_limit,
        "remaining_slots": remaining_slots,
        "is_free_plan": False,
    }
    return render(request, "erpSchoolMobile/school_students.html", context)


@never_cache
@org_login_required
@require_POST
def school_import_students_csv(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    StudentModel = _get_model("erpSchools", "Student")
    if not StudentModel:
        return JsonResponse({"success": False, "message": "Student model not found."}, status=400)

    upload = request.FILES.get("file")
    if not upload:
        return JsonResponse({"success": False, "message": "Excel (.xlsx) file is required."}, status=400)

    class_id = (request.POST.get("class_id") or "").strip()
    section_id = (request.POST.get("section_id") or "").strip()

    try:
        import openpyxl
    except ImportError:
        return JsonResponse({"success": False, "message": "openpyxl is not installed on the server."}, status=500)

    wb = openpyxl.load_workbook(BytesIO(upload.read()), data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return JsonResponse({"success": False, "created": 0, "updated": 0, "failed": 0, "errors": []})

    headers = [str(h or "").strip().lower() for h in rows[0]]
    created = updated = failed = 0
    errors = []

    for idx, row in enumerate(rows[1:], start=2):
        record = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
        name = str(record.get("full_name") or record.get("name") or "").strip()
        if not name:
            failed += 1
            errors.append({"row": idx, "error": "Missing student name"})
            continue

        adm_no = str(record.get("admission_no") or record.get("admission_number") or "").strip()
        lookup = {**_org_filter_kwargs(StudentModel, school)}
        student = None
        if adm_no and _has_field(StudentModel, "admission_no"):
            student = StudentModel.objects.filter(admission_no=adm_no, **lookup).first()

        is_new = student is None
        if is_new:
            student = StudentModel(**lookup)

        _set_if_field(student, "full_name", name)
        _set_if_field(student, "name", name)
        _set_if_field(student, "father_name", str(record.get("father_name") or "").strip())
        _set_if_field(student, "mother_name", str(record.get("mother_name") or "").strip())
        _set_if_field(student, "gender", str(record.get("gender") or "").strip().lower())
        if adm_no:
            _set_if_field(student, "admission_no", adm_no)
        if class_id:
            _set_if_field(student, "current_class_id", class_id)
            _set_if_field(student, "academic_class_id", class_id)
        if section_id:
            _set_if_field(student, "current_section_id", section_id)
            _set_if_field(student, "section_id", section_id)

        try:
            student.save()
            if is_new:
                created += 1
            else:
                updated += 1
        except Exception as exc:
            failed += 1
            errors.append({"row": idx, "error": str(exc)})

    return JsonResponse({
        "success": True,
        "created": created,
        "updated": updated,
        "failed": failed,
        "errors": errors,
    })


@never_cache
@org_login_required
@require_POST
def school_edit_student(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    StudentModel = _get_model("erpSchools", "Student")
    student_id = (request.POST.get("student_id") or "").strip()
    student = StudentModel.objects.filter(pk=student_id, **_org_filter_kwargs(StudentModel, school)).first() if StudentModel else None
    if not student:
        return JsonResponse({"success": False, "message": "Student not found."}, status=404)

    name = (request.POST.get("name") or "").strip()
    if name:
        _set_if_field(student, "full_name", name)
        _set_if_field(student, "name", name)

    dob = _parse_date(request.POST.get("date_of_birth", ""))
    if dob:
        _set_if_field(student, "date_of_birth", dob)

    _set_if_field(student, "gender", (request.POST.get("gender") or "").strip().lower())
    _set_if_field(student, "father_name", (request.POST.get("father_name") or "").strip())
    _set_if_field(student, "mother_name", (request.POST.get("mother_name") or "").strip())
    _set_if_field(student, "roll_no", (request.POST.get("roll_number") or "").strip())
    _set_if_field(student, "admission_no", (request.POST.get("admission_number") or "").strip())
    _set_if_field(student, "mobile_number", (request.POST.get("phone") or "").strip())
    _set_if_field(student, "email_address", (request.POST.get("email") or "").strip())
    _set_if_field(student, "address_line_1", (request.POST.get("address") or "").strip())

    class_id = (request.POST.get("class_name") or "").strip()
    section_id = (request.POST.get("section") or "").strip()
    if class_id:
        _set_if_field(student, "current_class_id", class_id)
        _set_if_field(student, "academic_class_id", class_id)
    if section_id:
        _set_if_field(student, "current_section_id", section_id)
        _set_if_field(student, "section_id", section_id)

    student.save()
    return JsonResponse({"success": True, "message": "Student updated successfully."})


@never_cache
@org_login_required
@require_POST
def school_delete_student(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    StudentModel = _get_model("erpSchools", "Student")
    student_id = (request.POST.get("student_id") or "").strip()
    student = StudentModel.objects.filter(pk=student_id, **_org_filter_kwargs(StudentModel, school)).first() if StudentModel else None
    if not student:
        return JsonResponse({"success": False, "message": "Student not found."}, status=404)

    if _has_field(StudentModel, "is_active"):
        student.is_active = False
        student.save(update_fields=["is_active"])
    else:
        student.delete()
    return JsonResponse({"success": True, "message": "Student deleted."})


@never_cache
@org_login_required
def school_verify_student(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    StudentModel = _get_model("erpSchools", "Student")
    if not StudentModel:
        return JsonResponse({"success": False, "message": "Student model not found."}, status=400)

    if request.method == "GET":
        action = (request.GET.get("action") or "").strip()
        student_id = (request.GET.get("student_id") or "").strip()

        if action == "detail" and student_id:
            student = StudentModel.objects.filter(pk=student_id, **_org_filter_kwargs(StudentModel, school)).first()
            if not student:
                return JsonResponse({"success": False, "message": "Student not found."}, status=404)
            return JsonResponse({"success": True, "student": _student_to_dict(student)})

        qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
        class_id = (request.GET.get("class_id") or "").strip()
        section_id = (request.GET.get("section_id") or "").strip()
        if class_id and _has_field(StudentModel, "current_class"):
            qs = qs.filter(current_class_id=class_id)
        if section_id and _has_field(StudentModel, "current_section"):
            qs = qs.filter(current_section_id=section_id)
        if _has_field(StudentModel, "is_verified"):
            qs = qs.filter(is_verified=(action == "list_verified"))

        payload = [_student_to_dict(s) for s in qs[:200]]
        return JsonResponse({"success": True, "erp_students": payload})

    student_id = (request.POST.get("student_id") or "").strip()
    student = StudentModel.objects.filter(pk=student_id, **_org_filter_kwargs(StudentModel, school)).first()
    if not student:
        return JsonResponse({"success": False, "message": "Student not found."}, status=404)

    adm_no = (request.POST.get("admission_no") or "").strip()
    adm_date = _parse_date(request.POST.get("date_of_admission", "")) or timezone.localdate()
    if adm_no:
        _set_if_field(student, "admission_no", adm_no)
    _set_if_field(student, "admission_date", adm_date)
    _set_if_field(student, "is_verified", True)
    student.save()
    return JsonResponse({"success": True, "message": "Student verified successfully."})


@never_cache
@org_login_required
@require_POST
def school_toggle_student_verify(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    StudentModel = _get_model("erpSchools", "Student")
    student_id = (request.POST.get("student_id") or "").strip()
    student = StudentModel.objects.filter(pk=student_id, **_org_filter_kwargs(StudentModel, school)).first() if StudentModel else None
    if not student:
        return JsonResponse({"success": False, "message": "Student not found."}, status=404)

    current = bool(getattr(student, "is_verified", False))
    _set_if_field(student, "is_verified", not current)
    student.save()
    return JsonResponse({"success": True, "is_verified": not current, "message": "Verification status updated."})


@never_cache
@org_login_required
@require_POST
def school_promote_students(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    StudentModel = _get_model("erpSchools", "Student")
    if not StudentModel:
        return JsonResponse({"success": False, "message": "Student model not found."}, status=400)

    raw_ids = request.POST.get("student_ids") or "[]"
    try:
        student_ids = json.loads(raw_ids)
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "message": "Invalid student_ids payload."}, status=400)

    to_class = (request.POST.get("to_class") or "").strip()
    to_section = (request.POST.get("to_section") or "").strip()
    to_year = (request.POST.get("to_academic_year") or "").strip()

    if not student_ids or not to_class:
        return JsonResponse({"success": False, "message": "Students and target class are required."}, status=400)

    promoted = 0
    with transaction.atomic():
        qs = StudentModel.objects.filter(pk__in=student_ids, **_org_filter_kwargs(StudentModel, school))
        for student in qs:
            _set_if_field(student, "current_class_id", to_class)
            _set_if_field(student, "academic_class_id", to_class)
            if to_section:
                _set_if_field(student, "current_section_id", to_section)
                _set_if_field(student, "section_id", to_section)
            if to_year:
                _set_if_field(student, "academic_year_id", to_year)
            student.save()
            promoted += 1

    return JsonResponse({"success": True, "promoted": promoted, "message": f"Promoted {promoted} student(s)."})
