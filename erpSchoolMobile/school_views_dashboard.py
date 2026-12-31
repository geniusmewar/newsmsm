from decimal import Decimal, InvalidOperation

from django.apps import apps
from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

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


def _parse_decimal(value, default=Decimal("0")) -> Decimal:
    if value is None or str(value).strip() == "":
        return default
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return default


def _compute_today_attendance_pct(school: Organization) -> str:
    AttendanceModel = (
        _get_model("erpSchools", "StudentAttendance")
        or _get_model("erpSchools", "Attendance")
    )
    if not AttendanceModel:
        return "0%"

    qs = AttendanceModel.objects.filter(**_org_filter_kwargs(AttendanceModel, school))
    today = timezone.localdate()

    for date_field in ("date", "attendance_date", "created_at"):
        if _has_field(AttendanceModel, date_field):
            if date_field == "created_at":
                qs = qs.filter(created_at__date=today)
            else:
                qs = qs.filter(**{date_field: today})
            break

    total = qs.count()
    if total == 0:
        return "0%"

    present = 0
    if _has_field(AttendanceModel, "status"):
        present = qs.filter(status__iexact="present").count()
    elif _has_field(AttendanceModel, "is_present"):
        present = qs.filter(is_present=True).count()

    pct = round((present / total) * 100)
    return f"{pct}%"


def _compute_fees_today(school: Organization) -> str:
    PaymentModel = (
        _get_model("erpSchools", "FeePayment")
        or _get_model("erpSchools", "StudentFeePayment")
    )
    if not PaymentModel:
        return "0"

    qs = PaymentModel.objects.filter(**_org_filter_kwargs(PaymentModel, school))
    today = timezone.localdate()

    for date_field in ("payment_date", "date", "created_at"):
        if _has_field(PaymentModel, date_field):
            if date_field == "created_at":
                qs = qs.filter(created_at__date=today)
            else:
                qs = qs.filter(**{date_field: today})
            break

    if _has_field(PaymentModel, "status"):
        qs = qs.filter(status__in=["paid", "completed", "success", "PAID", "COMPLETED"])

    total = Decimal("0")
    for row in qs:
        total += _parse_decimal(getattr(row, "amount", 0), Decimal("0"))

    if total == total.to_integral_value():
        return f"{int(total):,}"
    return f"{total:,.2f}"


@never_cache
@org_login_required
def school_dashboard(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    StudentModel = _get_model("erpSchools", "Student")
    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")

    total_students = 0
    if StudentModel:
        stu_qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
        if _has_field(StudentModel, "is_active"):
            stu_qs = stu_qs.filter(is_active=True)
        total_students = stu_qs.count()

    total_staff = 0
    if EmployeeModel:
        emp_qs = EmployeeModel.objects.filter(**_org_filter_kwargs(EmployeeModel, school))
        if _has_field(EmployeeModel, "is_active"):
            emp_qs = emp_qs.filter(is_active=True)
        total_staff = emp_qs.count()

    NoticeModel = _get_model("erpSchools", "Notice") or _get_model("erpSchools", "Announcement")
    notices = []
    if NoticeModel:
        n_qs = NoticeModel.objects.filter(**_org_filter_kwargs(NoticeModel, school))
        notices = list(n_qs.order_by("-id")[:5])

    ExamModel = _get_model("erpSchools", "ExamSchedule") or _get_model("erpSchools", "Exam")
    upcoming_exams = []
    if ExamModel:
        e_qs = ExamModel.objects.filter(**_org_filter_kwargs(ExamModel, school))
        upcoming_exams = list(e_qs.order_by("-id")[:5])

    context = {
        "school": school,
        "active_org_id": str(school.id),
        "active_org_name": school.display_name or school.name,
        "active_org_role": request.session.get("active_org_role", ""),
        "total_students": total_students,
        "total_staff": total_staff,
        "attendance_pct": _compute_today_attendance_pct(school),
        "fees_today": _compute_fees_today(school),
        "notices": notices,
        "upcoming_exams": upcoming_exams,
    }
    return render(request, "erpSchoolMobile/school-dashboard.html", context)
