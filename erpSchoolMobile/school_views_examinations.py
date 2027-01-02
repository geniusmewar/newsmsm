import json
from datetime import datetime
from decimal import Decimal, InvalidOperation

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


def _parse_time(value: str):
    if not value:
        return None
    raw = value.strip()
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p"):
        try:
            return datetime.strptime(raw, fmt).time()
        except ValueError:
            continue
    return None


def _parse_decimal(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return None


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


def _student_name(student) -> str:
    if not student:
        return "—"
    for attr in ("full_name", "name"):
        val = getattr(student, attr, None)
        if val:
            return str(val)
    parts = [getattr(student, "first_name", "") or "", getattr(student, "last_name", "") or ""]
    return " ".join(p.strip() for p in parts if p).strip() or f"Student #{student.pk}"


@never_cache
@org_login_required
def school_examinations(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    YearModel = _get_model("erpSchools", "AcademicYear") or _get_model("erpSchools", "Session")
    TermModel = _get_model("erpSchools", "AcademicTerm") or _get_model("erpSchools", "Term")
    ExamModel = _get_model("erpSchools", "Examination") or _get_model("erpSchools", "Exam")
    ScheduleModel = _get_model("erpSchools", "ExamSchedule") or _get_model("erpSchools", "ExamSubjectConfig")
    ClassModel = _get_model("erpSchools", "SchoolClass") or _get_model("erpSchools", "ClassRoom")
    SectionModel = _get_model("erpSchools", "Section")
    SubjectModel = _get_model("erpSchools", "Subject")
    EnrollmentModel = (
        _get_model("erpSchools", "ExamEnrollment")
        or _get_model("erpSchools", "StudentEnrollment")
        or _get_model("erpSchools", "Enrollment")
    )

    academic_years = list(YearModel.objects.filter(**_org_filter_kwargs(YearModel, school)).order_by("-id")) if YearModel else []
    terms = list(TermModel.objects.filter(**_org_filter_kwargs(TermModel, school)).order_by("id")) if TermModel else []
    exam_options = list(ExamModel.objects.filter(**_org_filter_kwargs(ExamModel, school)).order_by("-id")) if ExamModel else []
    classes = list(ClassModel.objects.filter(**_org_filter_kwargs(ClassModel, school)).order_by("name")) if ClassModel else []
    sections = list(SectionModel.objects.filter(**_org_filter_kwargs(SectionModel, school)).order_by("name")) if SectionModel else []
    subject_catalog = list(SubjectModel.objects.filter(**_org_filter_kwargs(SubjectModel, school)).order_by("name")) if SubjectModel else []
    if not subject_catalog and SubjectModel:
        subject_catalog = list(SubjectModel.objects.all().order_by("name"))

    schedules_qs = (
        ScheduleModel.objects.filter(**_org_filter_kwargs(ScheduleModel, school))
        if ScheduleModel
        else []
    )
    if ScheduleModel and _has_field(ScheduleModel, "exam_date"):
        schedules_qs = schedules_qs.order_by("-exam_date", "-id")
    elif ScheduleModel:
        schedules_qs = schedules_qs.order_by("-id")
    exam_schedules = list(schedules_qs)

    today = timezone.localdate()
    completed_exams = sum(
        1 for s in exam_schedules
        if getattr(s, "exam_date", None) and getattr(s, "exam_date") < today
    )
    upcoming_exams = sum(
        1 for s in exam_schedules
        if getattr(s, "exam_date", None) and getattr(s, "exam_date") >= today
    )
    current_exam = next(
        (s for s in exam_schedules if getattr(s, "exam_date", None) == today),
        None,
    )

    rollno_enrollments = []
    if EnrollmentModel:
        enr_qs = EnrollmentModel.objects.filter(**_org_filter_kwargs(EnrollmentModel, school))
        rollno_enrollments = list(enr_qs[:200])

    context = {
        "school": school,
        "total_academic_years": len(academic_years),
        "completed_exams": completed_exams,
        "upcoming_exams": upcoming_exams,
        "current_exam": current_exam,
        "exam_schedules": exam_schedules,
        "rollno_enrollments": rollno_enrollments,
        "classes": classes,
        "sections": sections,
        "terms": terms,
        "exam_options": exam_options,
        "subject_catalog": subject_catalog,
    }
    return render(request, "erpSchoolMobile/school_exams.html", context)


def _upsert_exam_schedule(request, schedule_id=None):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    ScheduleModel = _get_model("erpSchools", "ExamSchedule") or _get_model("erpSchools", "ExamSubjectConfig")
    if not ScheduleModel:
        return JsonResponse({"success": False, "message": "ExamSchedule model not found."}, status=400)

    target_id = schedule_id or (request.POST.get("schedule_id") or "").strip()
    if target_id:
        sched = ScheduleModel.objects.filter(pk=target_id, **_org_filter_kwargs(ScheduleModel, school)).first()
        if not sched:
            return JsonResponse({"success": False, "message": "Exam schedule not found."}, status=404)
    else:
        sched = ScheduleModel(**_org_filter_kwargs(ScheduleModel, school))

    term_id = (request.POST.get("term_id") or "").strip()
    exam_id = (request.POST.get("examination_id") or "").strip()
    class_id = (request.POST.get("class_id") or "").strip()
    section_id = (request.POST.get("section_id") or "").strip()
    subject_id = (request.POST.get("subject_id") or "").strip()

    if term_id:
        _set_if_field(sched, "academic_term_id", term_id)
        _set_if_field(sched, "term_id", term_id)
    if exam_id:
        _set_if_field(sched, "examination_id", exam_id)
        _set_if_field(sched, "exam_id", exam_id)
    if class_id:
        _set_if_field(sched, "academic_class_id", class_id)
        _set_if_field(sched, "class_id", class_id)
    _set_if_field(sched, "section_id", section_id or None)
    if subject_id:
        _set_if_field(sched, "subject_id", subject_id)

    opt_raw = (request.POST.get("optional_subject") or "false").strip().lower()
    _set_if_field(sched, "optional_subject", opt_raw in {"true", "1", "yes", "on"})

    exam_date = _parse_date(request.POST.get("exam_date", ""))
    if exam_date:
        _set_if_field(sched, "exam_date", exam_date)

    start_time = _parse_time(request.POST.get("start_time", ""))
    end_time = _parse_time(request.POST.get("end_time", ""))
    if start_time:
        _set_if_field(sched, "exam_time", start_time)
        _set_if_field(sched, "start_time", start_time)
    if end_time:
        _set_if_field(sched, "end_time", end_time)

    max_marks = _parse_decimal(request.POST.get("max_marks"))
    min_marks = _parse_decimal(request.POST.get("pass_marks"))
    if max_marks is not None:
        _set_if_field(sched, "max_marks", max_marks)
    if min_marks is not None:
        _set_if_field(sched, "min_marks", min_marks)
        _set_if_field(sched, "pass_marks", min_marks)

    sched.save()
    return JsonResponse({"success": True, "id": str(sched.pk), "message": "Exam schedule saved successfully."})


@never_cache
@org_login_required
@require_POST
def school_add_subject_config(request):
    return _upsert_exam_schedule(request)


@never_cache
@org_login_required
@require_POST
def school_edit_exam_schedule(request):
    return _upsert_exam_schedule(request)


@never_cache
@org_login_required
@require_POST
def school_delete_exam_schedule(request, schedule_id=None):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    ScheduleModel = _get_model("erpSchools", "ExamSchedule") or _get_model("erpSchools", "ExamSubjectConfig")
    target_id = schedule_id or (request.POST.get("schedule_id") or "").strip()
    sched = (
        ScheduleModel.objects.filter(pk=target_id, **_org_filter_kwargs(ScheduleModel, school)).first()
        if ScheduleModel and target_id
        else None
    )
    if not sched:
        return JsonResponse({"success": False, "message": "Exam schedule not found."}, status=404)

    sched.delete()
    return JsonResponse({"success": True, "message": "Exam schedule deleted."})


@never_cache
@org_login_required
@require_POST
def school_save_student_roll_numbers(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    raw_data = request.POST.get("students_data") or "[]"
    try:
        rows = json.loads(raw_data)
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "message": "Invalid students_data payload."}, status=400)

    if not isinstance(rows, list) or not rows:
        return JsonResponse({"success": False, "message": "No roll numbers provided."}, status=400)

    StudentModel = _get_model("erpSchools", "Student")
    EnrollmentModel = (
        _get_model("erpSchools", "ExamEnrollment")
        or _get_model("erpSchools", "StudentEnrollment")
        or _get_model("erpSchools", "Enrollment")
    )

    updated = 0
    with transaction.atomic():
        for row in rows:
            sid = str(row.get("student_id") or "").strip()
            roll_no = str(row.get("roll_no") or "").strip()
            if not sid or not roll_no:
                continue

            if EnrollmentModel and _has_field(EnrollmentModel, "exam_roll_no"):
                enr = EnrollmentModel.objects.filter(
                    student_id=sid,
                    **_org_filter_kwargs(EnrollmentModel, school),
                ).first()
                if enr:
                    enr.exam_roll_no = roll_no
                    enr.save(update_fields=["exam_roll_no"])
                    updated += 1
                    continue

            if StudentModel:
                student = StudentModel.objects.filter(
                    pk=sid,
                    **_org_filter_kwargs(StudentModel, school),
                ).first()
                if student:
                    if _has_field(StudentModel, "roll_no"):
                        student.roll_no = roll_no
                        student.save(update_fields=["roll_no"])
                        updated += 1
                    elif _has_field(StudentModel, "roll_number"):
                        student.roll_number = roll_no
                        student.save(update_fields=["roll_number"])
                        updated += 1

    return JsonResponse({"success": True, "updated": updated, "message": f"{updated} student roll number(s) saved."})


@never_cache
@org_login_required
@require_POST
def school_save_exam_result(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    ResultModel = _get_model("erpSchools", "ExamResult") or _get_model("erpSchools", "StudentExamResult")
    if not ResultModel:
        return JsonResponse({"success": False, "message": "ExamResult model not found."}, status=400)

    result_id = (request.POST.get("result_id") or "").strip()
    if result_id:
        res = ResultModel.objects.filter(pk=result_id, **_org_filter_kwargs(ResultModel, school)).first()
        if not res:
            return JsonResponse({"success": False, "message": "Result record not found."}, status=404)
    else:
        res = ResultModel(**_org_filter_kwargs(ResultModel, school))

    student_id = (request.POST.get("student_id") or "").strip()
    schedule_id = (request.POST.get("schedule_id") or "").strip()
    marks = _parse_decimal(request.POST.get("marks"))
    grade = (request.POST.get("grade") or "").strip()
    status = (request.POST.get("status") or "pass").strip().lower()
    remarks = (request.POST.get("remarks") or "").strip()

    if student_id:
        _set_if_field(res, "student_id", student_id)
    if schedule_id:
        _set_if_field(res, "schedule_id", schedule_id)
        _set_if_field(res, "exam_schedule_id", schedule_id)
    if marks is not None:
        _set_if_field(res, "marks_obtained", marks)
        _set_if_field(res, "marks", marks)
    _set_if_field(res, "grade", grade)
    _set_if_field(res, "status", status)
    _set_if_field(res, "result_status", status)
    _set_if_field(res, "remarks", remarks)

    res.save()
    return JsonResponse({"success": True, "id": str(res.pk), "message": "Exam result saved."})


@never_cache
@org_login_required
@require_GET
def school_get_exam_results(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    ResultModel = _get_model("erpSchools", "ExamResult") or _get_model("erpSchools", "StudentExamResult")
    if not ResultModel:
        return JsonResponse({"success": True, "results": []})

    exam_id = (request.GET.get("exam_id") or "").strip()
    class_id = (request.GET.get("class_id") or "").strip()

    qs = ResultModel.objects.filter(**_org_filter_kwargs(ResultModel, school))
    if exam_id:
        if _has_field(ResultModel, "examination"):
            qs = qs.filter(examination_id=exam_id)
        elif _has_field(ResultModel, "exam"):
            qs = qs.filter(exam_id=exam_id)
    if class_id:
        if _has_field(ResultModel, "academic_class"):
            qs = qs.filter(academic_class_id=class_id)
        elif _has_field(ResultModel, "student"):
            qs = qs.filter(student__current_class_id=class_id)

    payload = []
    for r in qs[:200]:
        student = getattr(r, "student", None)
        marks_val = getattr(r, "marks_obtained", None)
        if marks_val is None:
            marks_val = getattr(r, "marks", 0)
        status_val = getattr(r, "status", None) or getattr(r, "result_status", "pass")
        payload.append({
            "id": str(r.pk),
            "student_id": str(student.pk) if student else "",
            "student_name": _student_name(student),
            "marks": str(marks_val if marks_val is not None else 0),
            "grade": getattr(r, "grade", "") or "—",
            "status": str(status_val).lower(),
            "result_status": str(status_val).upper(),
            "remarks": getattr(r, "remarks", "") or "",
        })

    return JsonResponse({"success": True, "results": payload})
