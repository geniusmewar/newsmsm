import calendar
import json
from datetime import date, datetime
from io import BytesIO

from django.apps import apps
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from organizationApp.models import Organization
from .school_views_login import org_login_required

MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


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


def _parse_date(value: str, fallback: date) -> date:
    if not value:
        return fallback
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return fallback


def _parse_int(value, fallback: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def _resolve_student_name(student) -> str:
    for attr in ("full_name", "name"):
        val = getattr(student, attr, None)
        if val:
            return str(val)
    parts = [
        getattr(student, "first_name", "") or "",
        getattr(student, "middle_name", "") or "",
        getattr(student, "last_name", "") or "",
    ]
    joined = " ".join(p.strip() for p in parts if p and p.strip())
    return joined or f"Student #{student.pk}"


def _resolve_employee_name(employee) -> str:
    for attr in ("full_name", "name"):
        val = getattr(employee, attr, None)
        if val:
            return str(val)
    user = getattr(employee, "user", None)
    if user:
        full = user.get_full_name() if hasattr(user, "get_full_name") else ""
        return full or getattr(user, "username", "") or f"Staff #{employee.pk}"
    return f"Employee #{employee.pk}"


def _build_pdf_response(title: str, lines: list[str], filename: str) -> HttpResponse:
    """Return a valid PDF using reportlab if installed, else a clean downloadable fallback."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas

        buf = BytesIO()
        pdf = canvas.Canvas(buf, pagesize=A4)
        width, height = A4
        y = height - 48
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(40, y, title[:95])
        y -= 26
        pdf.setFont("Helvetica", 9.5)
        for line in lines:
            if y < 48:
                pdf.showPage()
                pdf.setFont("Helvetica", 9.5)
                y = height - 48
            pdf.drawString(40, y, line[:115])
            y -= 15
        pdf.save()
        resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp
    except ImportError:
        body = (title + "\n" + "=" * len(title) + "\n" + "\n".join(lines)).encode("utf-8")
        resp = HttpResponse(body, content_type="text/plain; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{filename}.txt"'
        return resp


@never_cache
@org_login_required
def school_attendance(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    today = timezone.localdate()
    ClassModel = _get_model("erpSchools", "SchoolClass") or _get_model("erpSchools", "ClassRoom")
    SectionModel = _get_model("erpSchools", "Section")
    StuAttModel = _get_model("erpSchools", "StudentAttendance") or _get_model("erpSchools", "Attendance")

    org_kw = _org_filter_kwargs(ClassModel, school) if ClassModel else {}
    classes = ClassModel.objects.filter(**org_kw).order_by("name") if ClassModel else []

    sec_kw = _org_filter_kwargs(SectionModel, school) if SectionModel else {}
    sections = SectionModel.objects.filter(**sec_kw).order_by("name") if SectionModel else []

    present_today = absent_today = leave_today = 0
    working_dates = set()

    if StuAttModel and _has_field(StuAttModel, "date"):
        att_kw = _org_filter_kwargs(StuAttModel, school)
        qs = StuAttModel.objects.filter(**att_kw)
        today_qs = qs.filter(date=today)
        if _has_field(StuAttModel, "status"):
            present_today = today_qs.filter(status="present").count()
            absent_today = today_qs.filter(status="absent").count()
            leave_today = today_qs.filter(status__in=["leave", "on_leave"]).count()
        month_dates = qs.filter(date__year=today.year, date__month=today.month).values_list("date", flat=True)
        working_dates = set(month_dates)

    context = {
        "school": school,
        "today": today,
        "classes": classes,
        "sections": sections,
        "present_today": present_today,
        "absent_today": absent_today,
        "leave_today": leave_today,
        "total_working_days": len(working_dates),
    }
    return render(request, "erpSchoolMobile/school_attendance.html", context)


@never_cache
@org_login_required
@require_GET
def school_get_students(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    StudentModel = _get_model("erpSchools", "Student")
    if not StudentModel:
        return JsonResponse({"success": False, "message": "Student model not found."})

    class_id = (request.GET.get("class_id") or "").strip()
    section_id = (request.GET.get("section_id") or "").strip()
    att_date = _parse_date(request.GET.get("date", ""), timezone.localdate())

    qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
    if _has_field(StudentModel, "is_active"):
        qs = qs.filter(is_active=True)

    if class_id:
        if _has_field(StudentModel, "academic_class"):
            qs = qs.filter(academic_class_id=class_id)
        elif _has_field(StudentModel, "class_room"):
            qs = qs.filter(class_room_id=class_id)

    if section_id and _has_field(StudentModel, "section"):
        qs = qs.filter(section_id=section_id)

    StuAttModel = _get_model("erpSchools", "StudentAttendance") or _get_model("erpSchools", "Attendance")
    att_map = {}
    if StuAttModel and _has_field(StuAttModel, "student") and _has_field(StuAttModel, "date"):
        att_qs = StuAttModel.objects.filter(date=att_date, **_org_filter_kwargs(StuAttModel, school))
        for rec in att_qs:
            att_map[str(rec.student_id)] = {
                "status": getattr(rec, "status", "") or "",
                "remarks": getattr(rec, "remarks", "") or "",
            }

    students_payload = []
    for s in qs.order_by("roll_number", "id") if _has_field(StudentModel, "roll_number") else qs:
        sid = str(s.pk)
        rec = att_map.get(sid, {})
        cls_obj = getattr(s, "academic_class", None) or getattr(s, "class_room", None)
        sec_obj = getattr(s, "section", None)
        students_payload.append({
            "id": sid,
            "name": _resolve_student_name(s),
            "roll_number": getattr(s, "roll_number", "") or "",
            "class_name": getattr(cls_obj, "name", "") if cls_obj else "",
            "section": getattr(sec_obj, "name", "") if sec_obj else "",
            "status": rec.get("status", ""),
            "remarks": rec.get("remarks", ""),
        })

    return JsonResponse({"success": True, "students": students_payload})


@never_cache
@org_login_required
@require_POST
def school_save_bulk_attendance(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    StuAttModel = _get_model("erpSchools", "StudentAttendance") or _get_model("erpSchools", "Attendance")
    StudentModel = _get_model("erpSchools", "Student")
    if not StuAttModel or not StudentModel:
        return JsonResponse({"success": False, "message": "Attendance/Student model not found."})

    att_date = _parse_date(request.POST.get("date", ""), timezone.localdate())
    raw_map = request.POST.get("attendance_data") or "{}"
    try:
        data_map = json.loads(raw_map)
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "message": "Invalid attendance_data JSON."}, status=400)

    if not isinstance(data_map, dict) or not data_map:
        return JsonResponse({"success": False, "message": "No attendance records provided."}, status=400)

    valid_statuses = {"present", "absent", "leave", "half_day"}
    saved_count = 0

    for stu_id, status_val in data_map.items():
        status_norm = str(status_val or "").strip().lower()
        if status_norm not in valid_statuses:
            continue
        student = StudentModel.objects.filter(pk=stu_id, **_org_filter_kwargs(StudentModel, school)).first()
        if not student:
            continue

        lookup = {"student": student, "date": att_date}
        defaults = {"status": status_norm}
        if _has_field(StuAttModel, "organization"):
            defaults["organization"] = school
        elif _has_field(StuAttModel, "school"):
            defaults["school"] = school
        if _has_field(StuAttModel, "marked_by"):
            defaults["marked_by"] = request.user

        StuAttModel.objects.update_or_create(defaults=defaults, **lookup)
        saved_count += 1

    return JsonResponse({"success": True, "saved": saved_count, "message": f"Saved {saved_count} records."})


@never_cache
@org_login_required
@require_GET
def school_monthly_attendanc(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    today = timezone.localdate()
    month = max(1, min(12, _parse_int(request.GET.get("month"), today.month)))
    year = _parse_int(request.GET.get("year"), today.year)
    class_id = (request.GET.get("class_id") or "").strip()
    section_id = (request.GET.get("section_id") or "").strip()

    StudentModel = _get_model("erpSchools", "Student")
    StuAttModel = _get_model("erpSchools", "StudentAttendance") or _get_model("erpSchools", "Attendance")
    if not StudentModel or not StuAttModel:
        return JsonResponse({"success": True, "data": [], "total_days": calendar.monthrange(year, month)[1]})

    stu_qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
    if class_id:
        if _has_field(StudentModel, "academic_class"):
            stu_qs = stu_qs.filter(academic_class_id=class_id)
        elif _has_field(StudentModel, "class_room"):
            stu_qs = stu_qs.filter(class_room_id=class_id)
    if section_id and _has_field(StudentModel, "section"):
        stu_qs = stu_qs.filter(section_id=section_id)

    students = list(stu_qs)
    stu_ids = [s.pk for s in students]

    att_qs = StuAttModel.objects.filter(
        student_id__in=stu_ids,
        date__year=year,
        date__month=month,
    )
    total_days = len(set(att_qs.values_list("date", flat=True))) or calendar.monthrange(year, month)[1]

    counts = {sid: {"present": 0, "absent": 0, "leave": 0} for sid in stu_ids}
    for rec in att_qs:
        bucket = counts.get(rec.student_id)
        if not bucket:
            continue
        st = (getattr(rec, "status", "") or "").lower()
        if st in bucket:
            bucket[st] += 1

    rows = []
    for s in students:
        b = counts[s.pk]
        denom = (b["present"] + b["absent"] + b["leave"]) or total_days
        pct = round((b["present"] / denom) * 100, 1) if denom else 0.0
        cls_obj = getattr(s, "academic_class", None) or getattr(s, "class_room", None)
        sec_obj = getattr(s, "section", None)
        rows.append({
            "id": str(s.pk),
            "name": _resolve_student_name(s),
            "class_name": getattr(cls_obj, "name", "") if cls_obj else "-",
            "section": getattr(sec_obj, "name", "") if sec_obj else "-",
            "present": b["present"],
            "absent": b["absent"],
            "leave": b["leave"],
            "percentage": pct,
        })

    return JsonResponse({"success": True, "data": rows, "total_days": total_days})


@never_cache
@org_login_required
@require_GET
def school_yearly_attendance(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    year = _parse_int(request.GET.get("year"), timezone.localdate().year)
    class_id = (request.GET.get("class_id") or "").strip()
    section_id = (request.GET.get("section_id") or "").strip()

    StudentModel = _get_model("erpSchools", "Student")
    StuAttModel = _get_model("erpSchools", "StudentAttendance") or _get_model("erpSchools", "Attendance")
    if not StudentModel or not StuAttModel:
        return JsonResponse({"success": True, "months": MONTH_NAMES, "data": []})

    stu_qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
    if class_id:
        if _has_field(StudentModel, "academic_class"):
            stu_qs = stu_qs.filter(academic_class_id=class_id)
        elif _has_field(StudentModel, "class_room"):
            stu_qs = stu_qs.filter(class_room_id=class_id)
    if section_id and _has_field(StudentModel, "section"):
        stu_qs = stu_qs.filter(section_id=section_id)

    students = list(stu_qs)
    stu_ids = [s.pk for s in students]

    att_qs = StuAttModel.objects.filter(student_id__in=stu_ids, date__year=year)
    grid = {
        sid: [{"present": 0, "absent": 0, "leave": 0} for _ in range(12)]
        for sid in stu_ids
    }
    for rec in att_qs:
        m_idx = rec.date.month - 1
        st = (getattr(rec, "status", "") or "").lower()
        if rec.student_id in grid and st in grid[rec.student_id][m_idx]:
            grid[rec.student_id][m_idx][st] += 1

    rows = []
    for s in students:
        monthly = grid[s.pk]
        tot_p = sum(x["present"] for x in monthly)
        tot_a = sum(x["absent"] for x in monthly)
        tot_l = sum(x["leave"] for x in monthly)
        denom = tot_p + tot_a + tot_l
        pct = round((tot_p / denom) * 100, 1) if denom else 0.0
        cls_obj = getattr(s, "academic_class", None) or getattr(s, "class_room", None)
        sec_obj = getattr(s, "section", None)
        rows.append({
            "id": str(s.pk),
            "name": _resolve_student_name(s),
            "class_name": getattr(cls_obj, "name", "") if cls_obj else "-",
            "section": getattr(sec_obj, "name", "") if sec_obj else "-",
            "monthly": monthly,
            "total_present": tot_p,
            "total_absent": tot_a,
            "total_leave": tot_l,
            "percentage": pct,
        })

    return JsonResponse({"success": True, "months": MONTH_NAMES, "data": rows})


@never_cache
@org_login_required
@require_GET
def school_get_employee_for_attendance(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    if not EmployeeModel:
        return JsonResponse({"success": True, "employee": []})

    att_date = _parse_date(request.GET.get("date", ""), timezone.localdate())
    qs = EmployeeModel.objects.filter(**_org_filter_kwargs(EmployeeModel, school))
    if _has_field(EmployeeModel, "is_active"):
        qs = qs.filter(is_active=True)

    EmpAttModel = _get_model("erpSchools", "EmployeeAttendance")
    att_map = {}
    if EmpAttModel and _has_field(EmpAttModel, "employee") and _has_field(EmpAttModel, "date"):
        for rec in EmpAttModel.objects.filter(date=att_date, **_org_filter_kwargs(EmpAttModel, school)):
            att_map[str(rec.employee_id)] = {
                "status": getattr(rec, "status", "") or "",
                "remarks": getattr(rec, "remarks", "") or "",
            }

    payload = []
    for emp in qs:
        eid = str(emp.pk)
        rec = att_map.get(eid, {})
        payload.append({
            "id": eid,
            "name": _resolve_employee_name(emp),
            "employee_id": getattr(emp, "employee_code", "") or getattr(emp, "employee_id", "") or eid[:8],
            "employee_type": getattr(emp, "employee_type", "") or "employee",
            "designation": getattr(emp, "designation", "") or "",
            "status": rec.get("status", ""),
            "remarks": rec.get("remarks", ""),
        })

    return JsonResponse({"success": True, "employee": payload})


@never_cache
@org_login_required
@require_POST
def school_add_employee_attendance(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    EmpAttModel = _get_model("erpSchools", "EmployeeAttendance")
    if not EmployeeModel or not EmpAttModel:
        return JsonResponse({"success": False, "message": "Employee attendance model not found."})

    emp_id = (request.POST.get("employee_id") or "").strip()
    status_val = (request.POST.get("status") or "").strip().lower()
    remarks = (request.POST.get("remarks") or "").strip()
    att_date = _parse_date(request.POST.get("date", ""), timezone.localdate())

    if status_val not in {"present", "absent", "leave", "half_day"}:
        return JsonResponse({"success": False, "message": "Invalid status."}, status=400)

    employee = EmployeeModel.objects.filter(pk=emp_id, **_org_filter_kwargs(EmployeeModel, school)).first()
    if not employee:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    defaults = {"status": status_val}
    if _has_field(EmpAttModel, "remarks"):
        defaults["remarks"] = remarks
    if _has_field(EmpAttModel, "organization"):
        defaults["organization"] = school
    elif _has_field(EmpAttModel, "school"):
        defaults["school"] = school

    EmpAttModel.objects.update_or_create(employee=employee, date=att_date, defaults=defaults)
    return JsonResponse({"success": True, "message": "Employee attendance saved."})


@never_cache
@org_login_required
@require_GET
def school_employee_monthly_attendance(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    today = timezone.localdate()
    month = max(1, min(12, _parse_int(request.GET.get("month"), today.month)))
    year = _parse_int(request.GET.get("year"), today.year)

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    EmpAttModel = _get_model("erpSchools", "EmployeeAttendance")
    if not EmployeeModel or not EmpAttModel:
        return JsonResponse({"success": True, "data": [], "total_days": calendar.monthrange(year, month)[1]})

    employees = list(EmployeeModel.objects.filter(**_org_filter_kwargs(EmployeeModel, school)))
    emp_ids = [e.pk for e in employees]
    att_qs = EmpAttModel.objects.filter(employee_id__in=emp_ids, date__year=year, date__month=month)
    total_days = len(set(att_qs.values_list("date", flat=True))) or calendar.monthrange(year, month)[1]

    counts = {eid: {"present": 0, "absent": 0, "leave": 0, "half_day": 0} for eid in emp_ids}
    for rec in att_qs:
        bucket = counts.get(rec.employee_id)
        if not bucket:
            continue
        st = (getattr(rec, "status", "") or "").lower()
        if st in bucket:
            bucket[st] += 1

    rows = []
    for emp in employees:
        b = counts[emp.pk]
        effective_p = b["present"] + (0.5 * b["half_day"])
        denom = (b["present"] + b["absent"] + b["leave"] + b["half_day"]) or total_days
        pct = round((effective_p / denom) * 100, 1) if denom else 0.0
        rows.append({
            "id": str(emp.pk),
            "name": _resolve_employee_name(emp),
            "employee_id": getattr(emp, "employee_code", "") or str(emp.pk)[:8],
            "employee_type": getattr(emp, "employee_type", "") or "employee",
            "present": b["present"],
            "absent": b["absent"],
            "leave": b["leave"],
            "half_day": b["half_day"],
            "percentage": pct,
        })

    return JsonResponse({"success": True, "data": rows, "total_days": total_days})


@never_cache
@org_login_required
@require_GET
def school_employee_yearly_attendance(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    year = _parse_int(request.GET.get("year"), timezone.localdate().year)
    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    EmpAttModel = _get_model("erpSchools", "EmployeeAttendance")
    if not EmployeeModel or not EmpAttModel:
        return JsonResponse({"success": True, "months": MONTH_NAMES, "data": []})

    employees = list(EmployeeModel.objects.filter(**_org_filter_kwargs(EmployeeModel, school)))
    emp_ids = [e.pk for e in employees]
    att_qs = EmpAttModel.objects.filter(employee_id__in=emp_ids, date__year=year)

    grid = {
        eid: [{"present": 0, "absent": 0, "leave": 0, "half_day": 0} for _ in range(12)]
        for eid in emp_ids
    }
    for rec in att_qs:
        m_idx = rec.date.month - 1
        st = (getattr(rec, "status", "") or "").lower()
        if rec.employee_id in grid and st in grid[rec.employee_id][m_idx]:
            grid[rec.employee_id][m_idx][st] += 1

    rows = []
    for emp in employees:
        monthly = grid[emp.pk]
        tot_p = sum(x["present"] for x in monthly)
        tot_a = sum(x["absent"] for x in monthly)
        tot_l = sum(x["leave"] for x in monthly)
        tot_h = sum(x["half_day"] for x in monthly)
        denom = tot_p + tot_a + tot_l + tot_h
        pct = round(((tot_p + 0.5 * tot_h) / denom) * 100, 1) if denom else 0.0
        rows.append({
            "id": str(emp.pk),
            "name": _resolve_employee_name(emp),
            "employee_id": getattr(emp, "employee_code", "") or str(emp.pk)[:8],
            "employee_type": getattr(emp, "employee_type", "") or "employee",
            "monthly": monthly,
            "total_present": tot_p,
            "total_absent": tot_a,
            "total_leave": tot_l,
            "total_half_day": tot_h,
            "percentage": pct,
        })

    return JsonResponse({"success": True, "months": MONTH_NAMES, "data": rows})


@never_cache
@org_login_required
@require_GET
def school_attendance_pdf_daily(request):
    school = _get_active_school(request)
    att_date = _parse_date(request.GET.get("date", ""), timezone.localdate())
    lines = [f"Organization: {school.display_name or school.name}", f"Date: {att_date.isoformat()}"]
    return _build_pdf_response("Daily Student Attendance", lines, f"student_attendance_{att_date}.pdf")


@never_cache
@org_login_required
@require_GET
def school_attendance_pdf_monthly(request):
    school = _get_active_school(request)
    month = _parse_int(request.GET.get("month"), timezone.localdate().month)
    year = _parse_int(request.GET.get("year"), timezone.localdate().year)
    lines = [f"Organization: {school.display_name or school.name}", f"Period: {month:02d}/{year}"]
    return _build_pdf_response("Monthly Student Attendance", lines, f"student_monthly_{year}_{month:02d}.pdf")


@never_cache
@org_login_required
@require_GET
def school_attendance_pdf_yearly(request):
    school = _get_active_school(request)
    year = _parse_int(request.GET.get("year"), timezone.localdate().year)
    lines = [f"Organization: {school.display_name or school.name}", f"Year: {year}"]
    return _build_pdf_response("Yearly Student Attendance", lines, f"student_yearly_{year}.pdf")


@never_cache
@org_login_required
@require_GET
def school_employee_attendance_pdf_daily(request):
    school = _get_active_school(request)
    att_date = _parse_date(request.GET.get("date", ""), timezone.localdate())
    lines = [f"Organization: {school.display_name or school.name}", f"Date: {att_date.isoformat()}"]
    return _build_pdf_response("Daily Employee Attendance", lines, f"employee_attendance_{att_date}.pdf")


@never_cache
@org_login_required
@require_GET
def school_employee_attendance_pdf_monthly(request):
    school = _get_active_school(request)
    month = _parse_int(request.GET.get("month"), timezone.localdate().month)
    year = _parse_int(request.GET.get("year"), timezone.localdate().year)
    lines = [f"Organization: {school.display_name or school.name}", f"Period: {month:02d}/{year}"]
    return _build_pdf_response("Monthly Employee Attendance", lines, f"employee_monthly_{year}_{month:02d}.pdf")


@never_cache
@org_login_required
@require_GET
def school_employee_attendance_pdf_yearly(request):
    school = _get_active_school(request)
    year = _parse_int(request.GET.get("year"), timezone.localdate().year)
    lines = [f"Organization: {school.display_name or school.name}", f"Year: {year}"]
    return _build_pdf_response("Yearly Employee Attendance", lines, f"employee_yearly_{year}.pdf")
