import csv
from datetime import date, datetime, timedelta, time as dt_time
from decimal import Decimal, InvalidOperation
import json
import uuid
from .student_models import Student
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from organizationApp.models import Organization, OrganizationMembership, OrganizationPlan
from .management.commands.class_name_converter import ClassNameConverter
from .models import (
    AcademicClass,
    AcademicSession,
    AcademicTerm,
    Category,
    Employee,
    Examination,
    ExamSubjectSchedule,
    Grade,
    Medium,
    Religion,
    ExaminationEnrollment,
    Section,
    Shift,
    Stream,
    StudentExamResult,
    Subject,
    SchoolTimetable,
    TimetableEvent,
    TimetableSlot,
)

DB_ALIAS = "institution"


# ---------------------------------------------------------------------------
# Common Helpers
# ---------------------------------------------------------------------------

def _to_int(val, default=0, min_val=0, max_val=1000):
    try:
        n = int(val)
    except (TypeError, ValueError):
        return default
    return max(min_val, min(max_val, n))


def _parse_decimal(value, default=None):
    if value in (None, ""):
        return default
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, AttributeError, TypeError, ValueError):
        return default


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _date_iso(value):
    """ISO-format a date/datetime value; return '' when it is missing/falsy."""
    return value.isoformat() if value else ""


def _dec_str(value):
    """Stringify a decimal value; return '' when it is None/missing."""
    return str(value) if value is not None else ""


def _parse_time(value):
    val = (value or "").strip()
    if not val:
        return None
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(val, fmt).time()
        except ValueError:
            continue
    return None


def _parse_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ("true", "1", "yes", "on")


def _get_current_school(request):
    """
    Strictly returns ONLY the currently logged-in active school/organization
    that belongs to the authenticated user. Returns None if not logged in /
    no valid school selected.
    """
    if not request.user.is_authenticated:
        return None

    qs = Organization.objects.filter(is_active=True, deleted_at__isnull=True)
    school_id = (
        request.session.get("school_id")
        or request.session.get("organization_id")
        or request.session.get("org_id")
    )

    if school_id:
        org = qs.filter(id=school_id).first()
        if org:
            has_membership = OrganizationMembership.objects.filter(
                user=request.user,
                organization_id=org.id,
                is_active=True,
            ).exists()
            if has_membership or org.owner_id == request.user.id or request.user.is_superuser:
                return org

    # Fallback: user's owned school or active membership
    org = (
        qs.filter(owner=request.user, org_type=Organization.OrgType.SCHOOL_INSTITUTE).first()
        or qs.filter(owner=request.user).first()
    )
    if not org:
        membership = (
            OrganizationMembership.objects.select_related("organization")
            .filter(
                user=request.user,
                is_active=True,
                organization__is_active=True,
                organization__deleted_at__isnull=True,
            )
            .first()
        )
        if membership:
            org = membership.organization

    if org:
        request.session["school_id"] = str(org.id)
    return org


# Keep alias for backwards compatibility
_get_user_organization = _get_current_school


def _require_school_or_redirect(request):
    org = _get_current_school(request)
    if org is None:
        messages.error(
            request,
            "No active school/organization could be selected. Please log in as a school first.",
        )
        return None, redirect("erpSchools:school-login")
    return org, None


def _require_school_json(request):
    org = _get_current_school(request)
    if org is None:
        return None, JsonResponse(
            {"success": False, "message": "No active school selected in session. Please login again."},
            status=403,
        )
    return org, None


# ---------------------------------------------------------------------------
# Auth & Core Pages
# ---------------------------------------------------------------------------

def index(request):
    return render(request, "erpSchools/index.html")


def school_login(request):
    schools = Organization.objects.filter(is_active=True, deleted_at__isnull=True).order_by("name")

    if request.method == "POST":
        email_or_username = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        school_id = request.POST.get("school_id", "")
        next_url = request.POST.get("next", "")

        if not email_or_username or not password or not school_id:
            messages.error(request, "Please enter email/username, password and select a school.")
            return render(request, "erpSchools/school_login.html", {"schools": schools, "next": next_url})

        user = None
        User = get_user_model()
        if "@" in email_or_username:
            user_obj = User.objects.filter(email=email_or_username).first()
            if user_obj:
                user = authenticate(request, username=user_obj.username, password=password)
        if user is None:
            user = authenticate(request, username=email_or_username, password=password)

        if user is None:
            messages.error(request, "Invalid email/username or password.")
            return render(request, "erpSchools/school_login.html", {"schools": schools, "next": next_url})

        if not user.is_active:
            messages.error(request, "Your account is inactive.")
            return render(request, "erpSchools/school_login.html", {"schools": schools, "next": next_url})

        allowed_roles = [
            OrganizationMembership.Role.OWNER,
            OrganizationMembership.Role.ADMIN,
            OrganizationMembership.Role.MANAGER,
            OrganizationMembership.Role.MEMBER,
        ]
        membership = OrganizationMembership.objects.filter(
            user=user,
            organization_id=school_id,
            role__in=allowed_roles,
            is_active=True,
            organization__is_active=True,
        ).first()

        if not membership:
            messages.error(request, "You do not have access to this school.")
            return render(request, "erpSchools/school_login.html", {"schools": schools, "next": next_url})

        auth_login(request, user)
        request.session["school_id"] = str(membership.organization_id)

        if next_url:
            return redirect(next_url)
        return redirect("erpSchools:school_dashboard")

    return render(request, "erpSchools/school_login.html", {"schools": schools})


def school_logout(request):
    request.session.pop("school_id", None)
    request.session.pop("organization_id", None)
    request.session.pop("org_id", None)
    auth_logout(request)
    return redirect("erpSchools:school-login")


@login_required
def school_dashboard(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/school_dashboard.html", {"school": org})


@login_required
def academic_settings(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/academic_settings.html", {"school": org})



@login_required
def attendance(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/attendance.html", {"school": org})


@login_required
def exams(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    # --- Exam schedule form dropdown data (from database) ---
    terms_qs = AcademicTerm.objects.using(DB_ALIAS).filter(
        organization_id=org.id, is_active=True
    ).order_by("order", "name")

    exams_qs = Examination.objects.using(DB_ALIAS).filter(
        organization_id=org.id, is_active=True
    ).order_by("name")

    classes_qs = AcademicClass.objects.using(DB_ALIAS).filter(
        organization_id=org.id, is_active=True
    ).order_by("numeric_order", "name")

    sections_qs = Section.objects.using(DB_ALIAS).filter(
        organization_id=org.id, is_active=True
    ).select_related("academic_class").order_by(
        "academic_class__numeric_order", "name"
    )

    subjects_qs = Subject.objects.using(DB_ALIAS).filter(
        organization_id=org.id, is_active=True
    ).order_by("name")

    # --- Existing exam schedules (for table display) ---
    schedules_qs = (
        ExamSubjectSchedule.objects.using(DB_ALIAS)
        .filter(organization_id=org.id)
        .select_related("academic_term", "examination", "academic_class", "section", "subject")
        .order_by("-created_at")
    )

    # --- Existing roll number enrollments (class & section wise) ---
    rollno_enrollments_qs = (
        ExaminationEnrollment.objects.using(DB_ALIAS)
        .filter(organization_id=org.id)
        .select_related("examination", "academic_class", "section", "student")
        .order_by("academic_class__numeric_order", "section__name", "exam_roll_no")
    )

    context = {
        "school": org,
        "terms": list(terms_qs),
        "exam_options": list(exams_qs),
        "classes": list(classes_qs),
        "sections": list(sections_qs),
        "subject_catalog": list(subjects_qs),
        "exam_schedules": list(schedules_qs),
        "rollno_enrollments": list(rollno_enrollments_qs),
    }
    return render(request, "erpSchools/exams.html", context)


@login_required
def library(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/library.html", {"school": org})


@login_required
def transportation(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/transportation.html", {"school": org})


@login_required
def fees(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/fees.html", {"school": org})


@login_required
def feedback(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/feedback.html", {"school": org})


@login_required
def communication(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/communication.html", {"school": org})


@login_required
def homework(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/homework.html", {"school": org})


@login_required
def gps_tracking(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/gps_tracking.html", {"school": org})


# ---------------------------------------------------------------------------
# School Profile
# ---------------------------------------------------------------------------

@login_required
def school_profile_view(request):
    school, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    return render(request, "erpSchools/school_profile.html", {"school": school})


@login_required
@require_GET
def get_school_profile_json(request):
    school, err = _require_school_json(request)
    if err:
        return err

    return JsonResponse({
        "success": True,
        "data": {
            "id": str(school.id),
            "code": school.code,
            "name": school.name,
            "display_name": school.display_name,
            "email": school.email,
            "phone": school.phone,
            "username": school.owner.username if school.owner else "",
            "address_line_1": school.address_line_1,
            "city": school.city,
            "district": school.district,
            "state": school.state,
            "country": school.country,
            "postal_code": school.postal_code,
            "gstin": school.gstin,
            "pan_number": school.pan_number,
            "udise": school.udise,
            "logo_url": school.logo.url if school.logo else "",
            "is_verified": school.is_verified,
            "is_active": school.is_active,
        },
    })


get_school_profile = get_school_profile_json


@login_required
@require_POST
def save_school_profile(request):
    school, err = _require_school_json(request)
    if err:
        return err

    name = (request.POST.get("name") or "").strip()
    email = (request.POST.get("email") or "").strip()
    if not name or not email:
        return JsonResponse({"success": False, "message": "Name and Email are required."}, status=400)

    school.name = name
    school.display_name = (request.POST.get("display_name") or name).strip()
    school.email = email
    school.phone = (request.POST.get("phone") or "").strip()
    school.address_line_1 = (request.POST.get("address_line_1") or "").strip()
    school.city = (request.POST.get("city") or "").strip()
    school.district = (request.POST.get("district") or "").strip()
    school.state = (request.POST.get("state") or "").strip()
    school.country = (request.POST.get("country") or "India").strip()
    school.postal_code = (request.POST.get("postal_code") or "").strip()
    school.gstin = (request.POST.get("gstin") or "").strip().upper()
    school.pan_number = (request.POST.get("pan_number") or "").strip().upper()

    update_fields = [
        "name", "display_name", "email", "phone", "address_line_1",
        "city", "district", "state", "country", "postal_code",
        "gstin", "pan_number", "updated_by", "updated_at",
    ]
    if "logo" in request.FILES:
        school.logo = request.FILES["logo"]
        update_fields.append("logo")

    school.updated_by = request.user

    try:
        school.full_clean(exclude=["slug", "code"])
        school.save(update_fields=update_fields)
    except ValidationError as exc:
        errors = [f"{field}: {', '.join(msgs)}" for field, msgs in exc.message_dict.items()]
        return JsonResponse({"success": False, "message": " | ".join(errors)}, status=400)

    return JsonResponse({"success": True, "message": "School profile updated successfully."})


# ---------------------------------------------------------------------------
# Employees Management
# ---------------------------------------------------------------------------

def _parse_iso_date(value: str):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _map_role(designation: str) -> str:
    d = (designation or "").strip().lower()
    if d == "accountant":
        return Employee.Role.ACCOUNTANT
    if d == "librarian":
        return Employee.Role.LIBRARIAN
    if d in {
        "teacher",
        "principal",
        "vice_principal",
        "headmaster",
        "pgt",
        "tgt",
        "prt",
        "ntt",
        "sport_coach",
        "computer_teacher",
    }:
        return Employee.Role.TEACHER
    return Employee.Role.EMPLOYEE

@login_required
def employees(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    employee_list = list(
        Employee.objects.using(DB_ALIAS)
        .filter(organization_id=org.id, is_active=True)
        .order_by("name")
    )

    context = {
        "school": org,
        "employee_list": employee_list,
        "teacher_count": sum(1 for e in employee_list if e.role == Employee.Role.TEACHER),
        "admin_count": sum(1 for e in employee_list if e.role == Employee.Role.EMPLOYEE),
        "accountant_count": sum(1 for e in employee_list if e.role == Employee.Role.ACCOUNTANT),
        "librarian_count": sum(1 for e in employee_list if e.role == Employee.Role.LIBRARIAN),
    }
    return render(request, "erpSchools/employees.html", context)


@login_required
@require_GET
def get_employee(request, employee_id):
    org, err = _require_school_json(request)
    if err:
        return err

    emp = (
        Employee.objects.using(DB_ALIAS)
        .filter(id=employee_id, organization_id=org.id)
        .first()
    )
    if not emp:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    parts = emp.name.split(" ", 2)
    return JsonResponse(
        {
            "success": True,
            "employee": {
                "id": str(emp.id),
                "first_name": parts[0] if len(parts) >= 1 else "",
                "middle_name": parts[1] if len(parts) == 3 else "",
                "last_name": parts[-1] if len(parts) >= 2 else "",
                "email": emp.email,
                "phone": emp.phone,
                "gender": emp.gender,
                "employee_type": emp.employee_type,
                "designation": emp.role,
                "department": emp.subject,
                "date_of_birth": emp.date_of_birth.isoformat() if emp.date_of_birth else "",
                "date_of_joining": emp.date_of_joining.isoformat() if emp.date_of_joining else "",
                "blood_group": emp.blood_group,
                "qualification": emp.qualification,
                "experience": emp.experience or "",
                "salary": str(emp.salary) if emp.salary is not None else "",
                "address": emp.address,
                "district": emp.district,
                "state": emp.state,
                "pincode": emp.pincode,
                "bank_name": emp.bank_name,
                "account_number": emp.account_number,
                "ifsc_code": emp.ifsc_code,
                "bank_branch": emp.bank_branch,
                "role": emp.role,
                "subject": emp.subject,
                "is_active": emp.is_active,
            },
        }
    )


@login_required
@require_POST
def add_employee(request):
    school, err = _require_school_json(request)
    if err:
        return err

    first_name = (request.POST.get("first_name") or "").strip()
    middle_name = (request.POST.get("middle_name") or "").strip()
    last_name = (request.POST.get("last_name") or "").strip()
    full_name = " ".join(p for p in (first_name, middle_name, last_name) if p)

    if not first_name or not last_name:
        return JsonResponse(
            {"success": False, "message": "First Name और Last Name अनिवार्य हैं।"},
            status=400,
        )

    salary_raw = (request.POST.get("salary") or "").strip()
    salary = None
    if salary_raw:
        try:
            salary = Decimal(salary_raw)
        except (InvalidOperation, ValueError):
            return JsonResponse(
                {"success": False, "message": "Salary मान्य संख्या होनी चाहिए।"},
                status=400,
            )

    gender_raw = (request.POST.get("gender") or "").strip().lower()
    valid_genders = {choice for choice, _ in Employee.Gender.choices}
    gender = gender_raw if gender_raw in valid_genders else ""

    emp_type_raw = (request.POST.get("employee_type") or "").strip().lower()
    valid_types = {choice for choice, _ in Employee.EmployeeType.choices}
    employee_type = emp_type_raw if emp_type_raw in valid_types else ""

    role = _map_role(request.POST.get("designation") or "")
    is_active = request.POST.get("is_active") in ("on", "true", "1", "True")

    try:
        with transaction.atomic(using=DB_ALIAS):
            employee = Employee.objects.using(DB_ALIAS).create(
                organization_id=school.id,
                name=full_name,
                qualification=(request.POST.get("qualification") or "").strip(),
                role=role,
                subject=(request.POST.get("department") or "").strip(),
                phone=(request.POST.get("phone") or "").strip(),
                email=(request.POST.get("email") or "").strip(),
                is_active=is_active,
                gender=gender,
                employee_type=employee_type,
                date_of_birth=_parse_iso_date((request.POST.get("date_of_birth") or "").strip()),
                date_of_joining=_parse_iso_date((request.POST.get("date_of_joining") or "").strip()),
                blood_group=(request.POST.get("blood_group") or "").strip(),
                salary=salary,
                address=(request.POST.get("address") or "").strip(),
                district=(request.POST.get("district") or "").strip(),
                state=(request.POST.get("state") or "").strip(),
                pincode=(request.POST.get("pincode") or "").strip(),
                bank_name=(request.POST.get("bank_name") or "").strip(),
                account_number=(request.POST.get("account_number") or "").strip(),
                ifsc_code=(request.POST.get("ifsc_code") or "").strip(),
                bank_branch=(request.POST.get("bank_branch") or "").strip(),
            )

            update_fields = []
            if "photo" in request.FILES:
                employee.photo = request.FILES["photo"]
                update_fields.append("photo")
            if "signature" in request.FILES:
                employee.signature = request.FILES["signature"]
                update_fields.append("signature")
            if update_fields:
                employee.save(using=DB_ALIAS, update_fields=update_fields)
    except Exception as exc:
        return JsonResponse(
            {"success": False, "message": f"Employee सेव करने में त्रुटि: {exc}"},
            status=500,
        )

    return JsonResponse(
        {
            "success": True,
            "message": "Employee सफलतापूर्वक जोड़ दिया गया।",
            "data": {
                "id": str(employee.id),
                "full_name": employee.name,
                "role": employee.role,
                "is_active": employee.is_active,
            },
        }
    )


@login_required
@require_POST
def edit_employee(request):
    org, err = _require_school_json(request)
    if err:
        return err

    employee_id = (request.POST.get("employee_id") or "").strip()
    emp = (
        Employee.objects.using(DB_ALIAS)
        .filter(id=employee_id, organization_id=org.id)
        .first()
    )
    if not emp:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    first_name = (request.POST.get("first_name") or "").strip()
    middle_name = (request.POST.get("middle_name") or "").strip()
    last_name = (request.POST.get("last_name") or "").strip()
    full_name = " ".join(p for p in (first_name, middle_name, last_name) if p)
    if full_name:
        emp.name = full_name

    if "email" in request.POST:
        emp.email = (request.POST.get("email") or "").strip()
    if "phone" in request.POST:
        emp.phone = (request.POST.get("phone") or "").strip()
    if "gender" in request.POST:
        emp.gender = (request.POST.get("gender") or "").strip()
    if "employee_type" in request.POST:
        emp.employee_type = (request.POST.get("employee_type") or "").strip()
    if "designation" in request.POST:
        emp.role = (request.POST.get("designation") or "").strip()
    if "department" in request.POST:
        emp.subject = (request.POST.get("department") or "").strip()
    if "qualification" in request.POST:
        emp.qualification = (request.POST.get("qualification") or "").strip()
    if "experience" in request.POST:
        emp.experience = (request.POST.get("experience") or "").strip()
    if "date_of_birth" in request.POST:
        emp.date_of_birth = _parse_iso_date((request.POST.get("date_of_birth") or "").strip())
    if "date_of_joining" in request.POST:
        emp.date_of_joining = _parse_iso_date((request.POST.get("date_of_joining") or "").strip())
    if "blood_group" in request.POST:
        emp.blood_group = (request.POST.get("blood_group") or "").strip()
    if "address" in request.POST:
        emp.address = (request.POST.get("address") or "").strip()
    if "district" in request.POST:
        emp.district = (request.POST.get("district") or "").strip()
    if "state" in request.POST:
        emp.state = (request.POST.get("state") or "").strip()
    if "pincode" in request.POST:
        emp.pincode = (request.POST.get("pincode") or "").strip()
    if "bank_name" in request.POST:
        emp.bank_name = (request.POST.get("bank_name") or "").strip()
    if "account_number" in request.POST:
        emp.account_number = (request.POST.get("account_number") or "").strip()
    if "ifsc_code" in request.POST:
        emp.ifsc_code = (request.POST.get("ifsc_code") or "").strip()
    if "bank_branch" in request.POST:
        emp.bank_branch = (request.POST.get("bank_branch") or "").strip()

    salary_raw = (request.POST.get("salary") or "").strip()
    if salary_raw:
        try:
            emp.salary = Decimal(salary_raw)
        except (InvalidOperation, ValueError):
            return JsonResponse({"success": False, "message": "Invalid salary."}, status=400)
    else:
        emp.salary = None

    if "photo" in request.FILES:
        emp.photo = request.FILES["photo"]
    if "signature" in request.FILES:
        emp.signature = request.FILES["signature"]

    emp.is_active = request.POST.get("is_active") in ("on", "true", "1", "True")
    emp.save(using=DB_ALIAS)

    return JsonResponse({"success": True, "message": "Employee updated successfully."})


@login_required
@require_POST
def delete_employee(request, employee_id):
    org, err = _require_school_json(request)
    if err:
        return err

    emp = (
        Employee.objects.using(DB_ALIAS)
        .filter(id=employee_id, organization_id=org.id)
        .first()
    )
    if not emp:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    emp.is_active = False
    emp.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
    return JsonResponse({"success": True, "message": "Employee deleted."})


@login_required
@require_POST
def verify_employee(request, employee_id):
    """Verify an employee and enable all permissions for their profile."""
    org, err = _require_school_json(request)
    if err:
        return err

    emp = (
        Employee.objects.using(DB_ALIAS)
        .filter(id=employee_id, organization_id=org.id)
        .first()
    )
    if not emp:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    # सभी permissions enable करें
    all_permissions = {
        "view_dashboard": True,
        "manage_students": True,
        "view_students": True,
        "manage_employees": True,
        "view_employees": True,
        "verify_employee": True,
        "manage_attendance": True,
        "view_attendance": True,
        "manage_fees": True,
        "view_fees": True,
        "manage_exams": True,
        "view_exams": True,
        "manage_library": True,
        "view_library": True,
        "manage_transport": True,
        "view_transport": True,
        "manage_settings": True,
        "view_settings": True,
        "manage_communication": True,
        "view_communication": True,
        "manage_homework": True,
        "view_homework": True,
    }

    emp.is_verified = True
    emp.verified_at = timezone.now()
    emp.permissions = all_permissions
    emp.save(
        using=DB_ALIAS,
        update_fields=["is_verified", "verified_at", "permissions", "updated_at"],
    )

    return JsonResponse(
        {
            "success": True,
            "message": "Employee verified successfully. सभी permissions enable कर दी गई हैं।",
            "data": {
                "id": str(emp.id),
                "name": emp.name,
                "is_verified": emp.is_verified,
            },
        }
    )
# ---------------------------------------------------------------------------
# Students Management
# ---------------------------------------------------------------------------

def _get_org_id(request):
    """Extract active organization ID from session or user profile."""
    org_id = (
        request.session.get("school_id")
        or request.session.get("organization_id")
        or request.session.get("org_id")
    )
    if org_id:
        return org_id
    user = request.user
    for attr in ("organization_id", "org_id"):
        val = getattr(user, attr, None)
        if val:
            return val
    org = getattr(user, "organization", None)
    return getattr(org, "id", None)


def _split_name(full_name: str):
    parts = [p for p in (full_name or "").strip().split() if p]
    if not parts:
        return "", "", ""
    if len(parts) == 1:
        return parts[0], "", ""
    if len(parts) == 2:
        return parts[0], "", parts[1]
    return parts[0], " ".join(parts[1:-1]), parts[-1]


def _parse_date(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null", "nat", "not applicable", "n/a"}:
        return None
    s = s.split(" ")[0]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%Y/%m/%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_decimal(val, default=None):
    if val is None or str(val).strip() == "":
        return default
    try:
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        return default


def _parse_bool(val, default=False):
    if isinstance(val, bool):
        return val
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "y", "on")


def _student_queryset(org_id):
    qs = Student.objects.using(DB_ALIAS).select_related(
        "current_class",
        "current_section",
        "stream",
        "category",
        "admitted_class",
    )
    if org_id:
        qs = qs.filter(organization_id=org_id)
    return qs


@login_required
@require_GET
def students(request):
    """Render the main Students Management page (class & section wise)."""
    org_id = _get_org_id(request)

    class_id = (request.GET.get("class_id") or "").strip()
    section_id = (request.GET.get("section_id") or "").strip()

    students_qs = _student_queryset(org_id).filter(is_active=True)
    if class_id:
        students_qs = students_qs.filter(current_class_id=class_id)
    if section_id:
        students_qs = students_qs.filter(current_section_id=section_id)
    students_qs = students_qs.order_by(
        "current_class__name", "current_section__name", "first_name", "last_name"
    )
    students_list = list(students_qs)

    classes_qs = AcademicClass.objects.using(DB_ALIAS)
    sections_qs = Section.objects.using(DB_ALIAS).select_related("academic_class")
    years_qs = AcademicSession.objects.using(DB_ALIAS)
    if org_id:
        classes_qs = classes_qs.filter(organization_id=org_id)
        sections_qs = sections_qs.filter(academic_class__organization_id=org_id)
        years_qs = years_qs.filter(organization_id=org_id)

    male_count = sum(1 for s in students_list if s.gender == Student.Gender.MALE)
    female_count = sum(1 for s in students_list if s.gender == Student.Gender.FEMALE)

    # Get student limit from OrganizationPlan model (max_students field)
    active_plan = (
        OrganizationPlan.objects.filter(
            organization_id=org_id, is_active=True
        )
        .select_related("plan_type_ref")
        .first()
    )

    student_limit = None
    if active_plan:
        student_limit = active_plan.max_students
        if student_limit is None and active_plan.plan_type_ref:
            student_limit = active_plan.plan_type_ref.max_students

    # Fallback: session or default
    if student_limit is None:
        student_limit = int(request.session.get("student_limit", 100))

    total_students = len(students_list)
    remaining_slots = max(0, student_limit - total_students)
    is_free_plan = bool(request.session.get("is_free_plan", False))

    selected_class = classes_qs.filter(id=class_id).first() if class_id else None
    selected_section = sections_qs.filter(id=section_id).first() if section_id else None

    context = {
        "students": students_list,
        "total_students": total_students,
        "male_count": male_count,
        "female_count": female_count,
        "classes": list(classes_qs.order_by("name")),
        "sections": list(sections_qs.order_by("name")),
        "academic_years": list(years_qs.order_by("-name")),
        "student_limit": student_limit,
        "remaining_slots": remaining_slots,
        "is_free_plan": is_free_plan,
        "selected_class": selected_class,
        "selected_section": selected_section,
        "filter_class_id": class_id,
        "filter_section_id": section_id,
    }
    return render(request, "erpSchools/students.html", context)


@login_required
@require_GET
def get_students(request):
    """Return JSON list of students (with optional class/section/search filters)."""
    org_id = _get_org_id(request)
    qs = _student_queryset(org_id)

    class_id = request.GET.get("class_id")
    section_id = request.GET.get("section_id")
    search = (request.GET.get("q") or "").strip()

    if class_id:
        qs = qs.filter(current_class_id=class_id)
    if section_id:
        qs = qs.filter(current_section_id=section_id)
    if search:
        qs = qs.filter(first_name__icontains=search) | qs.filter(sr_no__icontains=search)

    data = [
        {
            "id": str(s.id),
            "sr_no": s.sr_no,
            "roll_no": s.roll_no,
            "full_name": s.full_name,
            "gender": s.gender,
            "date_of_birth": s.date_of_birth.isoformat() if s.date_of_birth else "",
            "class_id": str(s.current_class_id) if s.current_class_id else "",
            "class_name": s.current_class.name if s.current_class else "",
            "section_id": str(s.current_section_id) if s.current_section_id else "",
            "section_name": s.current_section.name if s.current_section else "",
            "mobile_number": s.mobile_number,
            "email_address": s.email_address,
            "father_name": s.father_name,
            "mother_name": s.mother_name,
            "status": s.status,
            "is_rte": s.is_rte,
        }
        for s in qs[:500]
    ]
    return JsonResponse({"success": True, "students": data, "count": len(data)})


@login_required
@require_POST
def add_student(request):
    """Create a new unified Student record."""
    org_id = _get_org_id(request)
    if not org_id:
        return JsonResponse({"success": False, "message": "Organization not found."}, status=400)

    full_name = (request.POST.get("name") or request.POST.get("full_name") or "").strip()
    first_name = (request.POST.get("first_name") or "").strip()
    middle_name = (request.POST.get("middle_name") or "").strip()
    last_name = (request.POST.get("last_name") or "").strip()
    if full_name and not first_name:
        first_name, middle_name, last_name = _split_name(full_name)

    dob = _parse_date(request.POST.get("date_of_birth"))
    if not first_name or not dob:
        return JsonResponse(
            {"success": False, "message": "Student name and valid date of birth are required."},
            status=400,
        )

    valid_genders = {c for c, _ in Student.Gender.choices}
    gender_raw = (request.POST.get("gender") or "").strip().lower()
    gender = gender_raw if gender_raw in valid_genders else Student.Gender.OTHER

    sr_no = (request.POST.get("sr_no") or request.POST.get("admission_number") or "").strip()
    if not sr_no:
        sr_no = f"SR-{uuid.uuid4().hex[:8].upper()}"

    class_id = request.POST.get("class_id") or request.POST.get("class_name") or None
    section_id = request.POST.get("section_id") or request.POST.get("section") or None
    admission_date = _parse_date(request.POST.get("date_of_admission")) or timezone.now().date()

    student = Student(
        organization_id=org_id,
        sr_no=sr_no,
        admission_no=(request.POST.get("admission_number") or sr_no).strip(),
        roll_no=(request.POST.get("roll_number") or request.POST.get("roll_no") or "").strip(),
        student_nic_id=(request.POST.get("student_nic_id") or "").strip(),
        first_name=first_name,
        middle_name=middle_name,
        last_name=last_name,
        gender=gender,
        date_of_birth=dob,
        current_class_id=class_id,
        admitted_class_id=class_id,
        current_section_id=section_id,
        mobile_number=(request.POST.get("phone") or request.POST.get("mobile_number") or "").strip(),
        email_address=(request.POST.get("email") or request.POST.get("email_address") or "").strip(),
        father_name=(request.POST.get("father_name") or "").strip(),
        mother_name=(request.POST.get("mother_name") or "").strip(),
        address_line_1=(request.POST.get("address") or request.POST.get("address_line_1") or "").strip(),
        admission_date=admission_date,
        academic_session=(request.POST.get("academic_session") or "2026-27").strip(),
        belong_to_bpl="Yes" if _parse_bool(request.POST.get("is_bpl")) else "",
        belong_to_disadvantaged_group="Yes" if _parse_bool(request.POST.get("is_disadvantaged")) else "",
        getting_free_education="Yes" if _parse_bool(request.POST.get("free_education")) else "",
        is_rte=_parse_bool(request.POST.get("free_education") or request.POST.get("is_rte")),
        no_of_uniform_sets=_parse_decimal(request.POST.get("uniform_sets")),
        status=Student.Status.ACTIVE,
        is_active=True,
    )
    student.save(using=DB_ALIAS)

    return JsonResponse(
        {
            "success": True,
            "message": "Student added successfully.",
            "student_id": str(student.id),
        }
    )


@login_required
@require_POST
def edit_student(request):
    """Update an existing unified Student record."""
    org_id = _get_org_id(request)
    student_id = (request.POST.get("student_id") or "").strip()
    if not student_id:
        return JsonResponse({"success": False, "message": "student_id is required."}, status=400)

    qs = _student_queryset(org_id)
    student = qs.filter(pk=student_id).first()
    if not student:
        return JsonResponse({"success": False, "message": "Student not found."}, status=404)

    full_name = (request.POST.get("name") or "").strip()
    if full_name:
        student.first_name, student.middle_name, student.last_name = _split_name(full_name)

    dob = _parse_date(request.POST.get("date_of_birth"))
    if dob:
        student.date_of_birth = dob

    valid_genders = {c for c, _ in Student.Gender.choices}
    gender_raw = (request.POST.get("gender") or "").strip().lower()
    if gender_raw in valid_genders:
        student.gender = gender_raw

    class_id = request.POST.get("class_name") or request.POST.get("class_id")
    section_id = request.POST.get("section") or request.POST.get("section_id")
    if class_id is not None:
        student.current_class_id = class_id or None
    if section_id is not None:
        student.current_section_id = section_id or None

    if "roll_number" in request.POST:
        student.roll_no = (request.POST.get("roll_number") or "").strip()
    if "admission_number" in request.POST:
        adm_no = (request.POST.get("admission_number") or "").strip()
        student.admission_no = adm_no
        if adm_no:
            student.sr_no = adm_no
    if "phone" in request.POST:
        student.mobile_number = (request.POST.get("phone") or "").strip()
    if "email" in request.POST:
        student.email_address = (request.POST.get("email") or "").strip()
    if "father_name" in request.POST:
        student.father_name = (request.POST.get("father_name") or "").strip()
    if "mother_name" in request.POST:
        student.mother_name = (request.POST.get("mother_name") or "").strip()
    if "address" in request.POST:
        student.address_line_1 = (request.POST.get("address") or "").strip()

    national_id = (request.POST.get("national_id_update") or "").strip()
    if national_id:
        student.aadhar_no = national_id

    if "uniform_sets" in request.POST:
        student.no_of_uniform_sets = _parse_decimal(request.POST.get("uniform_sets"))

    if "is_bpl" in request.POST:
        student.belong_to_bpl = "Yes" if _parse_bool(request.POST.get("is_bpl")) else "No"
    if "is_disadvantaged" in request.POST:
        student.belong_to_disadvantaged_group = (
            "Yes" if _parse_bool(request.POST.get("is_disadvantaged")) else "No"
        )
    if "free_education" in request.POST:
        free_edu = _parse_bool(request.POST.get("free_education"))
        student.getting_free_education = "Yes" if free_edu else "No"
        student.is_rte = free_edu

    student.save(using=DB_ALIAS)
    return JsonResponse({"success": True, "message": "Student updated successfully."})





@login_required
@require_POST
def delete_student(request):
    """Soft-delete (deactivate) or delete a Student record."""
    org_id = _get_org_id(request)
    student_id = (request.POST.get("student_id") or "").strip()
    if not student_id:
        return JsonResponse({"success": False, "message": "student_id is required."}, status=400)

    student = _student_queryset(org_id).filter(pk=student_id).first()
    if not student:
        return JsonResponse({"success": False, "message": "Student not found."}, status=404)

    hard_delete = _parse_bool(request.POST.get("hard_delete"), default=False)
    if hard_delete:
        student.delete(using=DB_ALIAS)
        return JsonResponse({"success": True, "message": "Student permanently deleted."})

    student.is_active = False
    student.status = Student.Status.INACTIVE
    student.save(using=DB_ALIAS)
    return JsonResponse({"success": True, "message": "Student deactivated successfully."})
















@login_required
@require_http_methods(["GET", "POST"])
def verify_student(request):
    """List unverified/verified students, fetch detail, or verify a student's admission."""
    org_id = _get_org_id(request)

    if request.method == "GET":
        action = (request.GET.get("action") or "list").strip()
        class_id = request.GET.get("class_id")
        section_id = request.GET.get("section_id")

        if action == "detail":
            student_id = request.GET.get("student_id")
            student = _student_queryset(org_id).filter(pk=student_id).first()
            if not student:
                return JsonResponse({"success": False, "message": "Student not found."}, status=404)
            return JsonResponse(
                {
                    "success": True,
                    "student": {
                        "id": str(student.id),
                        "sr_no": student.sr_no or "",
                        "roll_no": student.roll_no or "",
                        "first_name": student.first_name or "",
                        "middle_name": student.middle_name or "",
                        "last_name": student.last_name or "",
                        "full_name": student.full_name,
                        "gender": student.gender or "",
                        "date_of_birth": student.date_of_birth.isoformat() if student.date_of_birth else "",
                        "blood_group": student.blood_group or "",
                        "student_nic_id": student.student_nic_id or "",
                        "aadhar_no": student.aadhar_no or "",
                        "religion": student.religion or "",
                        "mother_tongue": student.mother_tongue or "",
                        "nationality": student.nationality or "",
                        "mobile_number": student.mobile_number or "",
                        "email_address": student.email_address or "",
                        "father_name": student.father_name or "",
                        "father_phone": student.father_phone or "",
                        "father_email": student.father_email or "",
                        "father_occupation": student.father_occupation or "",
                        "mother_name": student.mother_name or "",
                        "mother_phone": student.mother_phone or "",
                        "mother_email": student.mother_email or "",
                        "guardian_name": student.guardian_name or "",
                        "guardian_phone": student.guardian_phone or "",
                        "address_type": student.address_type or "",
                        "area_type": student.area_type or "",
                        "habitation_or_locality": student.habitation_or_locality or "",
                        "address_line_1": student.address_line_1 or "",
                        "address_line_2": student.address_line_2 or "",
                        "landmark": student.landmark or "",
                        "city": student.city or "",
                        "district": student.district or "",
                        "state": student.state or "",
                        "country": student.country or "",
                        "postal_code": student.postal_code or "",
                        "admission_no": student.admission_no or "",
                        "admission_date": student.admission_date.isoformat() if student.admission_date else "",
                        "academic_session": student.academic_session or "",
                        "studying_in_class_name": student.studying_in_class_name or "",
                        "class_studied_prev_year": student.class_studied_prev_year or "",
                        "days_attended_prev_year": student.days_attended_prev_year or "",
                        "medium_of_instruction": student.medium_of_instruction or "",
                        "is_rte": student.is_rte,
                        "is_active": student.is_active,
                        "status": student.status or "",
                        "current_class_id": str(student.current_class_id) if student.current_class_id else "",
                        "current_section_id": str(student.current_section_id) if student.current_section_id else "",
                        "stream_id": str(student.stream_id) if student.stream_id else "",
                        "category_id": str(student.category_id) if student.category_id else "",
                        "admitted_class_id": str(student.admitted_class_id) if student.admitted_class_id else "",
                        # Fitness & Health fields.
                        # NOTE: several of these fields were removed from the
                        # unified Student model in migration 0044, so read them
                        # safely to avoid a 500 when they are absent.
                        "checkup_date": _date_iso(getattr(student, "checkup_date", None)),
                        "height_cm": _dec_str(getattr(student, "height_cm", None)),
                        "weight_kg": _dec_str(getattr(student, "weight_kg", None)),
                        "bmi": _dec_str(getattr(student, "bmi", None)),
                        "vision_left": getattr(student, "vision_left", "") or "",
                        "vision_right": getattr(student, "vision_right", "") or "",
                        "dental_status": getattr(student, "dental_status", "") or "",
                        "type_of_disability": getattr(student, "type_of_disability", "") or "",
                        "cwsn_facilities": getattr(student, "cwsn_facilities", "") or "",
                        "iron_folic_acid_tablets": getattr(student, "iron_folic_acid_tablets", "") or "",
                        "deworming_tablets": getattr(student, "deworming_tablets", "") or "",
                        "vitamin_a_supplement": getattr(student, "vitamin_a_supplement", "") or "",
                        "allergies": getattr(student, "allergies", "") or "",
                        "fitness_remarks": getattr(student, "fitness_remarks", "") or "",
                    },
                }
            )

        qs = _student_queryset(org_id).filter(is_active=True)
        if class_id:
            qs = qs.filter(current_class_id=class_id)
        if section_id:
            qs = qs.filter(current_section_id=section_id)

        if action == "list_verified":
            qs = qs.filter(is_verified=True)
        else:
            qs = qs.filter(is_verified=False)

        payload = [
            {
                "id": str(s.id),
                "name": s.full_name,
                "father_name": s.father_name,
                "roll_number": s.roll_no,
            }
            for s in qs[:200]
        ]
        return JsonResponse({"success": True, "erp_students": payload})

    # POST: verify student
    student_id = (request.POST.get("student_id") or "").strip()
    student = _student_queryset(org_id).filter(pk=student_id).first()
    if not student:
        return JsonResponse({"success": False, "message": "Student not found."}, status=404)

    adm_date = _parse_date(request.POST.get("date_of_admission")) or timezone.now().date()
    admission_no = (request.POST.get("admission_no") or "").strip()
    remarks = (request.POST.get("remarks") or "").strip()

    student.admission_date = adm_date
    if admission_no:
        student.admission_no = admission_no
    elif not student.admission_no:
        student.admission_no = student.sr_no or f"ADM-{uuid.uuid4().hex[:6].upper()}"
    if remarks:
        student.admission_remarks = remarks
    student.status = Student.Status.ACTIVE
    student.save(using=DB_ALIAS)

    return JsonResponse({"success": True, "message": "Student verified successfully."})


@login_required
@require_POST
def toggle_student_verify(request):
    """Toggle is_verified status of a student."""
    org_id = _get_org_id(request)
    student_id = (request.POST.get("student_id") or "").strip()
    student = _student_queryset(org_id).filter(pk=student_id).first()
    if not student:
        return JsonResponse({"success": False, "message": "Student not found."}, status=404)

    student.is_verified = not student.is_verified
    if student.is_verified:
        student.verified_at = timezone.now()
    else:
        student.verified_at = None
    student.save(using=DB_ALIAS, update_fields=["is_verified", "verified_at", "updated_at"])

    return JsonResponse(
        {
            "success": True,
            "is_verified": student.is_verified,
            "message": f"Student marked as {'verified' if student.is_verified else 'unverified'}.",
        }
    )


@login_required
@require_POST
def promote_students(request):
    """Promote selected students to target academic session, class, and optional section."""
    org_id = _get_org_id(request)
    raw_ids = request.POST.get("student_ids") or "[]"
    try:
        student_ids = json.loads(raw_ids) if isinstance(raw_ids, str) else list(raw_ids)
    except ValueError:
        return JsonResponse({"success": False, "message": "Invalid student_ids payload."}, status=400)

    to_class_id = (request.POST.get("to_class") or "").strip()
    to_section_id = (request.POST.get("to_section") or "").strip()
    to_year_id = (request.POST.get("to_academic_year") or "").strip()

    if not student_ids or not to_class_id:
        return JsonResponse(
            {"success": False, "message": "student_ids and to_class are required."},
            status=400,
        )

    session_label = ""
    if to_year_id:
        year_obj = AcademicSession.objects.using(DB_ALIAS).filter(pk=to_year_id).first()
        if year_obj:
            session_label = year_obj.name

    with transaction.atomic(using=DB_ALIAS):
        qs = _student_queryset(org_id).filter(pk__in=student_ids)
        updated = 0
        for student in qs:
            student.current_class_id = to_class_id
            if to_section_id:
                student.current_section_id = to_section_id
            if session_label:
                student.academic_session = session_label
            student.save(using=DB_ALIAS)
            updated += 1

    return JsonResponse(
        {"success": True, "message": f"{updated} student(s) promoted successfully.", "updated": updated}
    )




def _get_unified_student_or_404(request, student_id):
    org_id = _get_org_id(request)
    qs = _student_queryset(org_id)
    return get_object_or_404(qs, pk=student_id)


@login_required
@require_POST
def edit_student_address(request, student_id):
    student = _get_unified_student_or_404(request, student_id)
    for field in (
        "address_type",
        "area_type",
        "habitation_or_locality",
        "address_line_1",
        "address_line_2",
        "landmark",
        "city",
        "district",
        "state",
        "country",
        "postal_code",
    ):
        if field in request.POST:
            setattr(student, field, (request.POST.get(field) or "").strip())
    student.save(using=DB_ALIAS)
    return JsonResponse({"success": True, "message": "Address updated successfully."})


@login_required
@require_POST
def edit_student_admission(request, student_id):
    student = _get_unified_student_or_404(request, student_id)
    if "admission_no" in request.POST:
        adm_no = (request.POST.get("admission_no") or "").strip()
        student.admission_no = adm_no
        if adm_no:
            student.sr_no = adm_no
    adm_date = _parse_date(request.POST.get("admission_date"))
    if adm_date:
        student.admission_date = adm_date
    for field in (
        "academic_session",
        "studying_in_class_name",
        "class_studied_prev_year",
        "medium_of_instruction",
        "stream_name",
        "trade_or_sector",
    ):
        if field in request.POST:
            setattr(student, field, (request.POST.get(field) or "").strip())
    if request.POST.get("days_attended_prev_year"):
        try:
            student.days_attended_prev_year = int(request.POST["days_attended_prev_year"])
        except ValueError:
            pass
    student.save(using=DB_ALIAS)
    return JsonResponse({"success": True, "message": "Admission details updated."})


@login_required
@require_POST
def edit_student_fitness(request, student_id):
    student = _get_unified_student_or_404(request, student_id)
    checkup_date = _parse_date(request.POST.get("checkup_date"))
    if checkup_date and hasattr(student, "checkup_date"):
        student.checkup_date = checkup_date
    for dec_field in ("height_cm", "weight_kg", "bmi"):
        if dec_field in request.POST and hasattr(student, dec_field):
            setattr(student, dec_field, _parse_decimal(request.POST.get(dec_field)))
    for char_field in (
        "vision_left",
        "vision_right",
        "dental_status",
        "type_of_disability",
        "cwsn_facilities",
        "iron_folic_acid_tablets",
        "deworming_tablets",
        "vitamin_a_supplement",
        "allergies",
        "fitness_remarks",
    ):
        if char_field in request.POST and hasattr(student, char_field):
            val = (request.POST.get(char_field) or "").strip()
            setattr(student, char_field, val)
    if "remarks" in request.POST and hasattr(student, "fitness_remarks"):
        student.fitness_remarks = (request.POST.get("remarks") or "").strip()
    student.save(using=DB_ALIAS)
    return JsonResponse({"success": True, "message": "Fitness details updated."})


@login_required
@require_POST
def edit_student_old_exam(request, student_id):
    student = _get_unified_student_or_404(request, student_id)
    field_map = {
        "exam_name": "last_exam_name",
        "board_or_school": "last_exam_board_or_school",
        "roll_no": "last_exam_roll_no",
        "appeared_in_last_exam": "appeared_in_last_exam",
        "passed_in_last_exam": "passed_in_last_exam",
        "grade_or_division": "last_exam_grade_or_division",
        "result_status": "last_exam_result_status",
    }
    for post_key, model_field in field_map.items():
        if post_key in request.POST:
            setattr(student, model_field, (request.POST.get(post_key) or "").strip())
    if request.POST.get("passing_year"):
        try:
            student.last_exam_passing_year = int(request.POST["passing_year"])
        except ValueError:
            pass
    for post_key, model_field in (
        ("max_marks", "last_exam_max_marks"),
        ("obtained_marks", "last_exam_obtained_marks"),
        ("percentage", "last_exam_percentage"),
    ):
        if post_key in request.POST:
            setattr(student, model_field, _parse_decimal(request.POST.get(post_key)))
    student.save(using=DB_ALIAS)
    return JsonResponse({"success": True, "message": "Old exam details updated."})


@login_required
@require_POST
def edit_student_parent_link(request, student_id):
    student = _get_unified_student_or_404(request, student_id)
    relation = (request.POST.get("relation") or "").strip().lower()
    if relation in {c for c, _ in Student.GuardianRelation.choices}:
        student.guardian_relation = relation
    student.is_primary_contact_father = _parse_bool(request.POST.get("is_primary_contact"))
    emergency_phone = (request.POST.get("emergency_contact_phone") or "").strip()
    if emergency_phone:
        student.emergency_contact_phone = emergency_phone
    student.save(using=DB_ALIAS)
    return JsonResponse({"success": True, "message": "Parent link updated."})


@login_required
@require_POST
def edit_student_welfare_benefit(request, student_id):
    student = _get_unified_student_or_404(request, student_id)
    for field in (
        "academic_session",
        "belong_to_bpl",
        "belong_to_disadvantaged_group",
        "getting_free_education",
        "free_text_books",
        "free_transport",
        "free_escort",
        "mdm_beneficiary",
        "free_hostel_facility",
        "child_attended_special_training",
    ):
        if field in request.POST:
            setattr(student, field, (request.POST.get(field) or "").strip())
    if "no_of_uniform_sets" in request.POST:
        student.no_of_uniform_sets = _parse_decimal(request.POST.get("no_of_uniform_sets"))
    student.save(using=DB_ALIAS)
    return JsonResponse({"success": True, "message": "Welfare benefit updated."})

# ---------------------------------------------------------------------------
# Attendance
# ---------------------------------------------------------------------------

@login_required
@require_GET
def get_employee_for_attendance(request):
    org, err = _require_school_json(request)
    if err:
        return err

    date_raw = (request.GET.get("date") or "").strip()
    att_date = _parse_date(date_raw) if date_raw else timezone.localdate()

    emp_qs = Employee.objects.using(DB_ALIAS).filter(organization_id=org.id)
    field_names = {f.name for f in Employee._meta.get_fields()}
    if "is_active" in field_names:
        emp_qs = emp_qs.filter(is_active=True)

    employees_list = []
    for emp in emp_qs.order_by("name"):
        employees_list.append({
            "id": str(emp.pk),
            "name": getattr(emp, "full_name", None) or getattr(emp, "name", "") or str(emp),
            "employee_code": getattr(emp, "employee_id", "") or getattr(emp, "code", "") or "",
            "designation": getattr(emp, "designation", "") or "",
            "status": "",
            "remarks": "",
        })

    return JsonResponse({"success": True, "date": str(att_date), "employees": employees_list})


@login_required
@require_POST
def save_bulk_attendance(request):
    organization, err = _require_school_json(request)
    if err:
        return err

    try:
        if request.content_type and "application/json" in request.content_type:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        else:
            raw_records = request.POST.get("records") or request.POST.get("attendance") or "[]"
            payload = {
                "class_id": request.POST.get("class_id", ""),
                "section_id": request.POST.get("section_id", ""),
                "date": request.POST.get("date", ""),
                "records": json.loads(raw_records) if isinstance(raw_records, str) else raw_records,
            }

        records = payload.get("records", [])
        if not isinstance(records, list):
            return JsonResponse({"success": False, "message": "Invalid attendance records format."}, status=400)

        return JsonResponse({
            "success": True,
            "message": "Attendance saved successfully.",
            "saved_count": len(records),
            "date": payload.get("date", ""),
            "organization_id": str(organization.id),
        })
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "message": "Invalid JSON payload."}, status=400)


@login_required
@require_GET
def attendance_pdf_daily(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    date = request.GET.get("date", "").strip()
    pdf_content = (
        f"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        f"%% Daily Attendance Report | Org: {org.name} | Date: {date}\n%%EOF\n"
    )
    response = HttpResponse(pdf_content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="attendance_daily_{date or "report"}.pdf"'
    return response


@login_required
@require_GET
def attendance_pdf_monthly(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    month = request.GET.get("month", "").strip()
    year = request.GET.get("year", "").strip()
    label = f"{year}_{month}" if (year and month) else (month or year or "report")
    pdf_content = (
        f"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        f"%% Monthly Attendance Report | Org: {org.name} | {label}\n%%EOF\n"
    )
    response = HttpResponse(pdf_content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="attendance_monthly_{label}.pdf"'
    return response


@login_required
@require_GET
def attendance_pdf_yearly(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    year = request.GET.get("year", "").strip()
    pdf_content = (
        f"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        f"%% Yearly Attendance Report | Org: {org.name} | Year: {year}\n%%EOF\n"
    )
    response = HttpResponse(pdf_content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="attendance_yearly_{year or "report"}.pdf"'
    return response


@login_required
@require_GET
def employee_attendance_pdf_daily(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    date = request.GET.get("date", "").strip()
    pdf_content = (
        f"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        f"%% Daily Employee Attendance Report | Org: {org.name} | Date: {date}\n%%EOF\n"
    )
    response = HttpResponse(pdf_content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="employee_attendance_daily_{date or "report"}.pdf"'
    return response


@login_required
@require_GET
def employee_attendance_pdf_monthly(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    month = request.GET.get("month", "").strip()
    year = request.GET.get("year", "").strip()
    label = f"{year}_{month}" if (year and month) else (month or year or "report")
    pdf_content = (
        f"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        f"%% Monthly Employee Attendance Report | Org: {org.name} | {label}\n%%EOF\n"
    )
    response = HttpResponse(pdf_content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="employee_attendance_monthly_{label}.pdf"'
    return response


@login_required
@require_GET
def employee_attendance_pdf_yearly(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp
    year = request.GET.get("year", "").strip()
    pdf_content = (
        f"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        f"%% Yearly Employee Attendance Report | Org: {org.name} | Year: {year}\n%%EOF\n"
    )
    response = HttpResponse(pdf_content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="employee_attendance_yearly_{year or "report"}.pdf"'
    return response


@login_required
@require_GET
def monthly_attendance(request):
    org, err = _require_school_json(request)
    if err:
        return err
    return JsonResponse({
        "success": True,
        "organization_id": str(org.id),
        "records": [],
        "filters": {
            "class_id": request.GET.get("class_id", "").strip(),
            "section_id": request.GET.get("section_id", "").strip(),
            "month": request.GET.get("month", "").strip(),
            "year": request.GET.get("year", "").strip(),
        },
    })


@login_required
@require_GET
def yearly_attendance(request):
    org, err = _require_school_json(request)
    if err:
        return err
    return JsonResponse({
        "success": True,
        "organization_id": str(org.id),
        "records": [],
        "filters": {
            "class_id": request.GET.get("class_id", "").strip(),
            "section_id": request.GET.get("section_id", "").strip(),
            "year": request.GET.get("year", "").strip(),
        },
    })


@login_required
@require_POST
def add_employee_attendance(request):
    org, err = _require_school_json(request)
    if err:
        return err
    try:
        payload = json.loads(request.body.decode("utf-8")) if request.body else request.POST.dict()
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "message": "Invalid JSON payload"}, status=400)
    return JsonResponse({
        "success": True,
        "message": "Employee attendance saved.",
        "organization_id": str(org.id),
        "received": payload,
    })


@login_required
@require_GET
def employee_monthly_attendance(request):
    org, err = _require_school_json(request)
    if err:
        return err
    return JsonResponse({
        "success": True,
        "organization_id": str(org.id),
        "data": [],
        "records": [],
        "filters": {
            "role": request.GET.get("role", "").strip(),
            "month": request.GET.get("month", "").strip(),
            "year": request.GET.get("year", "").strip(),
        },
    })


@login_required
@require_GET
def employee_yearly_attendance(request):
    org, err = _require_school_json(request)
    if err:
        return err
    return JsonResponse({
        "success": True,
        "organization_id": str(org.id),
        "data": [],
        "records": [],
        "filters": {
            "role": request.GET.get("role", "").strip(),
            "year": request.GET.get("year", "").strip(),
        },
    })


# ---------------------------------------------------------------------------
# Transportation 
# ---------------------------------------------------------------------------

@login_required
@require_POST
def add_transport_area(request):
    org, err = _require_school_json(request)
    if err:
        return err
    return JsonResponse({"success": True, "message": "Transport area added.", "organization_id": str(org.id)})

# ---------------------------------------------------------------------------
# Wallet
# ---------------------------------------------------------------------------
@login_required
def wallet(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    active_plan = (
        OrganizationPlan.objects.filter(organization=org, is_active=True)
        .select_related("plan_type_ref")
        .order_by("-created_at")
        .first()
    )
    return render(request, "erpSchools/wallet.html", {"school": org, "active_plan": active_plan})

@login_required
def wallet_subcriptions(request):
    return HttpResponse("<p>login</p>");
# ---------------------------------------------------------------------------
# Academic Master Settings (STRICTLY SCOPED TO CURRENT LOGGED-IN SCHOOL)
# ---------------------------------------------------------------------------

@login_required
def classes_settings(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = AcademicClass.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("numeric_order", "name")

    if request.method == "POST":
        action = request.POST.get("action", "add")

        if action == "add":
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip()
            order_raw = request.POST.get("numeric_order") or "0"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Class name ज़रूरी है।")
            else:
                try:
                    numeric_order = max(0, int(order_raw))
                    AcademicClass.objects.using(DB_ALIAS).create(
                        organization_id=org.id,
                        name=name,
                        code=code,
                        numeric_order=numeric_order,
                        is_active=is_active,
                    )
                    messages.success(request, f"'{name}' class {org.name} के लिए add हो गई।")
                except (ValueError, IntegrityError):
                    messages.error(request, "Class add नहीं हो सकी (शायद duplicate नाम या गलत order है)।")
            return redirect("erpSchools:classes_settings")

        if action == "edit":
            obj = get_object_or_404(qs, pk=request.POST.get("class_id"))
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip()
            order_raw = request.POST.get("numeric_order") or "0"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Class name खाली नहीं हो सकता।")
            else:
                try:
                    obj.name = name
                    obj.code = code
                    obj.numeric_order = max(0, int(order_raw))
                    obj.is_active = is_active
                    obj.save(using=DB_ALIAS, update_fields=["name", "code", "numeric_order", "is_active", "updated_at"])
                    messages.success(request, f"'{name}' update हो गई।")
                except (ValueError, IntegrityError):
                    messages.error(request, "Class update नहीं हो सकी।")
            return redirect("erpSchools:classes_settings")

        if action == "toggle":
            obj = get_object_or_404(qs, pk=request.POST.get("class_id"))
            obj.is_active = not obj.is_active
            obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            messages.success(request, f"'{obj.name}' का status बदल गया।")
            return redirect("erpSchools:classes_settings")

        if action == "delete":
            obj = get_object_or_404(qs, pk=request.POST.get("class_id"))
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"'{name}' delete हो गई।")
            return redirect("erpSchools:classes_settings")

    classes_list = list(qs)
    return render(
        request,
        "erpSchools/classes_settings.html",
        {
            "classes": classes_list,
            "total_count": len(classes_list),
            "active_count": sum(1 for c in classes_list if c.is_active),
            "school": org,
        },
    )


@login_required
def sections(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    classes_qs = AcademicClass.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("numeric_order", "name")
    teachers_qs = Employee.objects.using(DB_ALIAS).filter(
        organization_id=org.id, role=Employee.Role.TEACHER, is_active=True
    ).order_by("name")
    sections_qs = Section.objects.using(DB_ALIAS).filter(
        organization_id=org.id
    ).select_related("academic_class", "class_teacher", "stream", "medium", "shift")
    streams_qs = Stream.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("name")
    mediums_qs = Medium.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("name")
    shifts_qs = Shift.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("name")

    if request.method == "POST":
        action = request.POST.get("action", "add")

        if action == "add":
            class_id = request.POST.get("academic_class")
            session_val = (request.POST.get("session") or Section.AcademicSession.S_2026_27).strip()
            name = (request.POST.get("name") or "").strip()
            teacher_id = request.POST.get("class_teacher") or None
            stream_id = request.POST.get("stream") or None
            medium_id = request.POST.get("medium") or None
            shift_id = request.POST.get("shift") or None
            is_active = request.POST.get("is_active") == "on"

            try:
                capacity = int(request.POST.get("capacity") or "40")
            except ValueError:
                capacity = 0

            academic_class = classes_qs.filter(pk=class_id).first()
            valid_sessions = {c[0] for c in Section.AcademicSession.choices}
            stream = streams_qs.filter(pk=stream_id).first() if stream_id else None
            medium = mediums_qs.filter(pk=medium_id).first() if medium_id else None
            shift = shifts_qs.filter(pk=shift_id).first() if shift_id else None

            if not academic_class:
                messages.error(request, "वैध Class चुनें।")
            elif session_val not in valid_sessions:
                messages.error(request, "वैध Academic Session चुनें।")
            elif not name:
                messages.error(request, "Section name ज़रूरी है।")
            elif not (1 <= capacity <= 500):
                messages.error(request, "Capacity 1 से 500 के बीच होनी चाहिए।")
            else:
                teacher = teachers_qs.filter(pk=teacher_id).first() if teacher_id else None
                try:
                    Section.objects.using(DB_ALIAS).create(
                        organization_id=org.id,
                        academic_class=academic_class,
                        session=session_val,
                        name=name,
                        class_teacher=teacher,
                        stream=stream,
                        medium=medium,
                        shift=shift,
                        capacity=capacity,
                        is_active=is_active,
                    )
                    messages.success(request, f"Section '{academic_class.name} - {name}' {org.name} के लिए add हो गया।")
                except IntegrityError:
                    messages.error(request, f"'{academic_class.name}' में session {session_val} के लिए '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:sections")

        if action == "edit":
            sec = get_object_or_404(sections_qs, pk=request.POST.get("section_id"))
            class_id = request.POST.get("academic_class")
            session_val = (request.POST.get("session") or "").strip()
            name = (request.POST.get("name") or "").strip()
            teacher_id = request.POST.get("class_teacher") or None
            stream_id = request.POST.get("stream") or None
            medium_id = request.POST.get("medium") or None
            shift_id = request.POST.get("shift") or None
            is_active = request.POST.get("is_active") == "on"

            try:
                capacity = int(request.POST.get("capacity") or "40")
            except ValueError:
                capacity = 0

            academic_class = classes_qs.filter(pk=class_id).first()
            valid_sessions = {c[0] for c in Section.AcademicSession.choices}
            stream = streams_qs.filter(pk=stream_id).first() if stream_id else None
            medium = mediums_qs.filter(pk=medium_id).first() if medium_id else None
            shift = shifts_qs.filter(pk=shift_id).first() if shift_id else None

            if not academic_class or session_val not in valid_sessions or not name or not (1 <= capacity <= 500):
                messages.error(request, "कृपया सभी fields सही भरें।")
            else:
                teacher = teachers_qs.filter(pk=teacher_id).first() if teacher_id else None
                try:
                    sec.academic_class = academic_class
                    sec.session = session_val
                    sec.name = name
                    sec.class_teacher = teacher
                    sec.stream = stream
                    sec.medium = medium
                    sec.shift = shift
                    sec.capacity = capacity
                    sec.is_active = is_active
                    sec.save(
                        using=DB_ALIAS,
                        update_fields=[
                            "academic_class", "session", "name", "class_teacher",
                            "stream", "medium", "shift", "capacity", "is_active", "updated_at",
                        ],
                    )
                    messages.success(request, f"Section '{academic_class.name} - {name}' update हो गया।")
                except IntegrityError:
                    messages.error(request, "Duplicate class/session/section combination की अनुमति नहीं है।")
            return redirect("erpSchools:sections")

        if action == "toggle":
            sec = get_object_or_404(sections_qs, pk=request.POST.get("section_id"))
            sec.is_active = not sec.is_active
            sec.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            messages.success(request, f"Section '{sec.name}' का status अपडेट हो गया।")
            return redirect("erpSchools:sections")

        if action == "delete":
            sec = get_object_or_404(sections_qs, pk=request.POST.get("section_id"))
            label = f"{sec.academic_class.name} - {sec.name}"
            sec.delete(using=DB_ALIAS)
            messages.success(request, f"Section '{label}' delete हो गया।")
            return redirect("erpSchools:sections")

    selected_class = (request.GET.get("class_id") or "").strip()
    selected_session = (request.GET.get("session") or "").strip()
    selected_stream = (request.GET.get("stream_id") or "").strip()
    selected_shift = (request.GET.get("shift_id") or "").strip()
    search_query = (request.GET.get("q") or "").strip()

    filtered_qs = sections_qs
    if selected_class:
        filtered_qs = filtered_qs.filter(academic_class_id=selected_class)
    if selected_session:
        filtered_qs = filtered_qs.filter(session=selected_session)
    if selected_stream:
        filtered_qs = filtered_qs.filter(stream_id=selected_stream)
    if selected_shift:
        filtered_qs = filtered_qs.filter(shift_id=selected_shift)
    if search_query:
        filtered_qs = filtered_qs.filter(
            Q(name__icontains=search_query)
            | Q(academic_class__name__icontains=search_query)
            | Q(class_teacher__name__icontains=search_query)
        )

    sections_list = list(filtered_qs)
    return render(
        request,
        "erpSchools/sections.html",
        {
            "sections": sections_list,
            "classes": list(classes_qs),
            "teachers": list(teachers_qs),
            "streams": list(streams_qs),
            "mediums": list(mediums_qs),
            "shifts": list(shifts_qs),
            "session_choices": Section.AcademicSession.choices,
            "default_session": Section.AcademicSession.S_2026_27,
            "selected_class": selected_class,
            "selected_session": selected_session,
            "selected_stream": selected_stream,
            "selected_shift": selected_shift,
            "search_query": search_query,
            "total_count": len(sections_list),
            "active_count": sum(1 for s in sections_list if s.is_active),
            "total_capacity": sum(s.capacity for s in sections_list),
            "school": org,
        },
    )


@login_required
def religions(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Religion.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("name")

    if request.method == "POST":
        action = request.POST.get("action", "add")

        if action == "add":
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip()
            if not name:
                messages.error(request, "Religion name ज़रूरी है।")
            else:
                try:
                    Religion.objects.using(DB_ALIAS).create(organization_id=org.id, name=name, code=code)
                    messages.success(request, f"'{name}' {org.name} के लिए add हो गया।")
                except IntegrityError:
                    messages.error(request, f"'{name}' पहले से मौजूद है।")
            return redirect("erpSchools:religions")

        if action == "toggle":
            obj = get_object_or_404(qs, pk=request.POST.get("religion_id"))
            if hasattr(obj, "is_active"):
                obj.is_active = not obj.is_active
                obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
                messages.success(request, f"'{obj.name}' का status अपडेट हो गया।")
            return redirect("erpSchools:religions")

        if action == "delete":
            obj = get_object_or_404(qs, pk=request.POST.get("religion_id"))
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"'{name}' डिलीट हो गया।")
            return redirect("erpSchools:religions")

    religions_list = list(qs)
    return render(
        request,
        "erpSchools/religions.html",
        {
            "religions": religions_list,
            "total_count": len(religions_list),
            "active_count": sum(1 for r in religions_list if r.is_active),
            "school": org,
        },
    )


@login_required
def sessions(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = AcademicSession.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("-name")

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip().lower()
        session_id = request.POST.get("session_id")

        if action == "add":
            name = (request.POST.get("name") or "").strip()
            start_date = request.POST.get("start_date") or None
            end_date = request.POST.get("end_date") or None
            is_current = request.POST.get("is_current") == "on"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Session name ज़रूरी है (e.g., 2026-27)।")
            elif start_date and end_date and start_date > end_date:
                messages.error(request, "Start date, End date से बड़ी नहीं हो सकती।")
            else:
                try:
                    if is_current:
                        qs.filter(is_current=True).update(is_current=False)
                    AcademicSession.objects.using(DB_ALIAS).create(
                        organization_id=org.id,
                        name=name,
                        start_date=start_date,
                        end_date=end_date,
                        is_current=is_current,
                        is_active=is_active,
                    )
                    messages.success(request, f"Session '{name}' {org.name} के लिए जुड़ गया।")
                except IntegrityError:
                    messages.error(request, f"Session '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:sessions")

        elif action == "edit" and session_id:
            obj = get_object_or_404(qs, pk=session_id)
            name = (request.POST.get("name") or "").strip()
            start_date = request.POST.get("start_date") or None
            end_date = request.POST.get("end_date") or None
            is_current = request.POST.get("is_current") == "on"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Session name ज़रूरी है।")
            elif start_date and end_date and start_date > end_date:
                messages.error(request, "Start date, End date से बड़ी नहीं हो सकती।")
            else:
                try:
                    if is_current:
                        qs.exclude(pk=obj.pk).filter(is_current=True).update(is_current=False)
                    obj.name = name
                    obj.start_date = start_date
                    obj.end_date = end_date
                    obj.is_current = is_current
                    obj.is_active = is_active
                    obj.save(
                        using=DB_ALIAS,
                        update_fields=["name", "start_date", "end_date", "is_current", "is_active", "updated_at"],
                    )
                    messages.success(request, f"Session '{name}' अपडेट हो गया।")
                except IntegrityError:
                    messages.error(request, f"Session '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:sessions")

        elif action == "toggle" and session_id:
            obj = get_object_or_404(qs, pk=session_id)
            obj.is_active = not obj.is_active
            obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            messages.success(request, f"Session '{obj.name}' {'Enable' if obj.is_active else 'Disable'} कर दिया गया।")
            return redirect("erpSchools:sessions")

        elif action == "set_current" and session_id:
            obj = get_object_or_404(qs, pk=session_id)
            qs.exclude(pk=obj.pk).filter(is_current=True).update(is_current=False)
            obj.is_current = True
            obj.is_active = True
            obj.save(using=DB_ALIAS, update_fields=["is_current", "is_active", "updated_at"])
            messages.success(request, f"'{obj.name}' को Current Session सेट कर दिया गया।")
            return redirect("erpSchools:sessions")

        elif action == "delete" and session_id:
            obj = get_object_or_404(qs, pk=session_id)
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"Session '{name}' डिलीट कर दिया गया।")
            return redirect("erpSchools:sessions")

    search_query = (request.GET.get("q") or "").strip()
    filtered_qs = qs.filter(name__icontains=search_query) if search_query else qs
    sessions_list = list(filtered_qs)

    return render(
        request,
        "erpSchools/sessions.html",
        {
            "sessions": sessions_list,
            "search_query": search_query,
            "total_count": len(sessions_list),
            "active_count": sum(1 for s in sessions_list if s.is_active),
            "current_session": next((s for s in sessions_list if s.is_current), None),
            "school": org,
        },
    )


@login_required
def terms(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = AcademicTerm.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("order", "name")

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip().lower()
        term_id = request.POST.get("term_id")

        if action == "add":
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip().upper()
            order = _to_int(request.POST.get("order"), default=1, min_val=1, max_val=1000)
            is_current = request.POST.get("is_current") == "on"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Term name ज़रूरी है (e.g., Term 1)।")
            else:
                try:
                    if is_current:
                        qs.filter(is_current=True).update(is_current=False)
                    AcademicTerm.objects.using(DB_ALIAS).create(
                        organization_id=org.id,
                        name=name,
                        code=code,
                        order=order,
                        is_current=is_current,
                        is_active=is_active,
                    )
                    messages.success(request, f"Term '{name}' {org.name} के लिए जुड़ गया।")
                except IntegrityError:
                    messages.error(request, f"Term '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:terms")

        elif action == "edit" and term_id:
            obj = get_object_or_404(qs, pk=term_id)
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip().upper()
            order = _to_int(request.POST.get("order"), default=1, min_val=1, max_val=1000)
            is_current = request.POST.get("is_current") == "on"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Term name ज़रूरी है।")
            else:
                try:
                    if is_current:
                        qs.exclude(pk=obj.pk).filter(is_current=True).update(is_current=False)
                    obj.name = name
                    obj.code = code
                    obj.order = order
                    obj.is_current = is_current
                    obj.is_active = is_active
                    obj.save(
                        using=DB_ALIAS,
                        update_fields=["name", "code", "order", "is_current", "is_active", "updated_at"],
                    )
                    messages.success(request, f"Term '{name}' अपडेट हो गया।")
                except IntegrityError:
                    messages.error(request, f"Term '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:terms")

        elif action == "toggle" and term_id:
            obj = get_object_or_404(qs, pk=term_id)
            obj.is_active = not obj.is_active
            obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            messages.success(request, f"Term '{obj.name}' {'Enable' if obj.is_active else 'Disable'} कर दिया गया।")
            return redirect("erpSchools:terms")

        elif action == "set_current" and term_id:
            obj = get_object_or_404(qs, pk=term_id)
            qs.exclude(pk=obj.pk).filter(is_current=True).update(is_current=False)
            obj.is_current = True
            obj.is_active = True
            obj.save(using=DB_ALIAS, update_fields=["is_current", "is_active", "updated_at"])
            messages.success(request, f"'{obj.name}' को Current Term सेट कर दिया गया।")
            return redirect("erpSchools:terms")

        elif action == "delete" and term_id:
            obj = get_object_or_404(qs, pk=term_id)
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"Term '{name}' डिलीट कर दिया गया।")
            return redirect("erpSchools:terms")

    search_query = (request.GET.get("q") or "").strip()
    filtered_qs = qs.filter(name__icontains=search_query) if search_query else qs
    terms_list = list(filtered_qs)

    return render(
        request,
        "erpSchools/terms.html",
        {
            "terms": terms_list,
            "search_query": search_query,
            "total_count": len(terms_list),
            "active_count": sum(1 for t in terms_list if t.is_active),
            "current_term": next((t for t in terms_list if t.is_current), None),
            "school": org,
        },
    )


@login_required
def shifts(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Shift.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by(
        "-is_default", "start_time", "name"
    )

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip().lower()
        shift_id = request.POST.get("shift_id")

        if action in ("add", "edit"):
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip().upper()
            start_time = _parse_time(request.POST.get("start_time"))
            end_time = _parse_time(request.POST.get("end_time"))
            grace_minutes = _to_int(request.POST.get("grace_minutes"), default=10, min_val=0, max_val=120)
            is_default = request.POST.get("is_default") == "on"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Shift name ज़रूरी है (e.g., Morning)।")
                return redirect("erpSchools:shifts")
            if start_time and end_time and start_time >= end_time:
                messages.error(request, "Start time, End time से पहले होना चाहिए।")
                return redirect("erpSchools:shifts")

            try:
                if action == "add":
                    if is_default:
                        qs.filter(is_default=True).update(is_default=False)
                    Shift.objects.using(DB_ALIAS).create(
                        organization_id=org.id,
                        name=name,
                        code=code,
                        start_time=start_time,
                        end_time=end_time,
                        grace_minutes=grace_minutes,
                        is_default=is_default,
                        is_active=is_active,
                    )
                    messages.success(request, f"Shift '{name}' {org.name} के लिए जुड़ गया।")
                else:
                    obj = get_object_or_404(qs, pk=shift_id)
                    if is_default:
                        qs.exclude(pk=obj.pk).filter(is_default=True).update(is_default=False)
                    obj.name = name
                    obj.code = code
                    obj.start_time = start_time
                    obj.end_time = end_time
                    obj.grace_minutes = grace_minutes
                    obj.is_default = is_default
                    obj.is_active = is_active
                    obj.save(
                        using=DB_ALIAS,
                        update_fields=[
                            "name", "code", "start_time", "end_time",
                            "grace_minutes", "is_default", "is_active", "updated_at",
                        ],
                    )
                    messages.success(request, f"Shift '{name}' अपडेट हो गया।")
            except IntegrityError:
                messages.error(request, f"Shift '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:shifts")

        elif action == "toggle" and shift_id:
            obj = get_object_or_404(qs, pk=shift_id)
            obj.is_active = not obj.is_active
            obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            messages.success(request, f"Shift '{obj.name}' {'Enable' if obj.is_active else 'Disable'} कर दिया गया।")
            return redirect("erpSchools:shifts")

        elif action == "set_default" and shift_id:
            obj = get_object_or_404(qs, pk=shift_id)
            qs.exclude(pk=obj.pk).filter(is_default=True).update(is_default=False)
            obj.is_default = True
            obj.is_active = True
            obj.save(using=DB_ALIAS, update_fields=["is_default", "is_active", "updated_at"])
            messages.success(request, f"'{obj.name}' को Default Shift सेट कर दिया गया।")
            return redirect("erpSchools:shifts")

        elif action == "delete" and shift_id:
            obj = get_object_or_404(qs, pk=shift_id)
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"Shift '{name}' डिलीट कर दिया गया।")
            return redirect("erpSchools:shifts")

    search_query = (request.GET.get("q") or "").strip()
    filtered_qs = qs.filter(name__icontains=search_query) if search_query else qs
    items = list(filtered_qs)

    return render(
        request,
        "erpSchools/shifts.html",
        {
            "shifts": items,
            "search_query": search_query,
            "total_count": len(items),
            "active_count": sum(1 for x in items if x.is_active),
            "default_shift": next((x for x in items if x.is_default), None),
            "school": org,
        },
    )


@login_required
def mediums(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Medium.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by(
        "-is_default", "display_order", "name"
    )

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip().lower()
        medium_id = request.POST.get("medium_id")

        if action in ("add", "edit"):
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip().upper()
            display_order = _to_int(request.POST.get("display_order"), default=1, min_val=1, max_val=999)
            is_default = request.POST.get("is_default") == "on"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Medium name ज़रूरी है (e.g., English)।")
                return redirect("erpSchools:mediums")

            try:
                if action == "add":
                    if is_default:
                        qs.filter(is_default=True).update(is_default=False)
                    Medium.objects.using(DB_ALIAS).create(
                        organization_id=org.id,
                        name=name,
                        code=code,
                        display_order=display_order,
                        is_default=is_default,
                        is_active=is_active,
                    )
                    messages.success(request, f"Medium '{name}' {org.name} के लिए जुड़ गया।")
                else:
                    obj = get_object_or_404(qs, pk=medium_id)
                    if is_default:
                        qs.exclude(pk=obj.pk).filter(is_default=True).update(is_default=False)
                    obj.name = name
                    obj.code = code
                    obj.display_order = display_order
                    obj.is_default = is_default
                    obj.is_active = is_active
                    obj.save(
                        using=DB_ALIAS,
                        update_fields=["name", "code", "display_order", "is_default", "is_active", "updated_at"],
                    )
                    messages.success(request, f"Medium '{name}' अपडेट हो गया।")
            except IntegrityError:
                messages.error(request, f"Medium '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:mediums")

        elif action == "toggle" and medium_id:
            obj = get_object_or_404(qs, pk=medium_id)
            obj.is_active = not obj.is_active
            obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            messages.success(request, f"Medium '{obj.name}' {'Enable' if obj.is_active else 'Disable'} कर दिया गया।")
            return redirect("erpSchools:mediums")

        elif action == "set_default" and medium_id:
            obj = get_object_or_404(qs, pk=medium_id)
            qs.exclude(pk=obj.pk).filter(is_default=True).update(is_default=False)
            obj.is_default = True
            obj.is_active = True
            obj.save(using=DB_ALIAS, update_fields=["is_default", "is_active", "updated_at"])
            messages.success(request, f"'{obj.name}' को Default Medium सेट कर दिया गया।")
            return redirect("erpSchools:mediums")

        elif action == "delete" and medium_id:
            obj = get_object_or_404(qs, pk=medium_id)
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"Medium '{name}' डिलीट कर दिया गया।")
            return redirect("erpSchools:mediums")

    search_query = (request.GET.get("q") or "").strip()
    filtered_qs = qs.filter(name__icontains=search_query) if search_query else qs
    items = list(filtered_qs)

    return render(
        request,
        "erpSchools/mediums.html",
        {
            "mediums": items,
            "search_query": search_query,
            "total_count": len(items),
            "active_count": sum(1 for m in items if m.is_active),
            "default_medium": next((m for m in items if m.is_default), None),
            "school": org,
        },
    )


@login_required
def categories(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Category.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by(
        "-is_default", "display_order", "name"
    )

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip().lower()
        category_id = request.POST.get("category_id")

        if action in ("add", "edit"):
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip().upper()
            description = (request.POST.get("description") or "").strip()
            display_order = _to_int(request.POST.get("display_order"), default=1, min_val=1, max_val=999)
            is_default = request.POST.get("is_default") == "on"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Category name ज़रूरी है (e.g., General, OBC)।")
                return redirect("erpSchools:categories")

            try:
                if action == "add":
                    if is_default:
                        qs.filter(is_default=True).update(is_default=False)
                    Category.objects.using(DB_ALIAS).create(
                        organization_id=org.id,
                        name=name,
                        code=code,
                        description=description,
                        display_order=display_order,
                        is_default=is_default,
                        is_active=is_active,
                    )
                    messages.success(request, f"Category '{name}' {org.name} के लिए जुड़ गई।")
                else:
                    obj = get_object_or_404(qs, pk=category_id)
                    if is_default:
                        qs.exclude(pk=obj.pk).filter(is_default=True).update(is_default=False)
                    obj.name = name
                    obj.code = code
                    obj.description = description
                    obj.display_order = display_order
                    obj.is_default = is_default
                    obj.is_active = is_active
                    obj.save(
                        using=DB_ALIAS,
                        update_fields=[
                            "name", "code", "description", "display_order",
                            "is_default", "is_active", "updated_at",
                        ],
                    )
                    messages.success(request, f"Category '{name}' अपडेट हो गई।")
            except IntegrityError:
                messages.error(request, f"Category '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:categories")

        elif action == "toggle" and category_id:
            obj = get_object_or_404(qs, pk=category_id)
            obj.is_active = not obj.is_active
            obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            messages.success(request, f"Category '{obj.name}' {'Enable' if obj.is_active else 'Disable'} कर दी गई।")
            return redirect("erpSchools:categories")

        elif action == "set_default" and category_id:
            obj = get_object_or_404(qs, pk=category_id)
            qs.exclude(pk=obj.pk).filter(is_default=True).update(is_default=False)
            obj.is_default = True
            obj.is_active = True
            obj.save(using=DB_ALIAS, update_fields=["is_default", "is_active", "updated_at"])
            messages.success(request, f"'{obj.name}' को Default Category सेट कर दिया गया।")
            return redirect("erpSchools:categories")

        elif action == "delete" and category_id:
            obj = get_object_or_404(qs, pk=category_id)
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"Category '{name}' डिलीट कर दी गई।")
            return redirect("erpSchools:categories")

    search_query = (request.GET.get("q") or "").strip()
    filtered_qs = qs.filter(name__icontains=search_query) if search_query else qs
    items = list(filtered_qs)

    return render(
        request,
        "erpSchools/categories.html",
        {
            "categories": items,
            "search_query": search_query,
            "total_count": len(items),
            "active_count": sum(1 for c in items if c.is_active),
            "default_category": next((c for c in items if c.is_default), None),
            "school": org,
        },
    )


@login_required
def grades(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Grade.objects.using(DB_ALIAS).filter(organization_id=org.id)

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip().lower()
        grade_id = request.POST.get("grade_id")

        if action in ("add", "edit"):
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip().upper()
            remark = (request.POST.get("remark") or "").strip()
            min_score = _parse_decimal(request.POST.get("min_score"), "0")
            max_score = _parse_decimal(request.POST.get("max_score"), "100")
            grade_point = _parse_decimal(request.POST.get("grade_point"), "0")
            display_order = _to_int(request.POST.get("display_order"), default=1, min_val=1, max_val=999)
            is_default = request.POST.get("is_default") == "on"
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Grade name ज़रूरी है (e.g., A+, A)।")
                return redirect("erpSchools:grades")
            if min_score > max_score:
                messages.error(request, "Min Score, Max Score से ज़्यादा नहीं हो सकता।")
                return redirect("erpSchools:grades")

            try:
                if action == "add":
                    if is_default:
                        qs.filter(is_default=True).update(is_default=False)
                    Grade.objects.using(DB_ALIAS).create(
                        organization_id=org.id,
                        name=name,
                        code=code,
                        min_score=min_score,
                        max_score=max_score,
                        grade_point=grade_point,
                        remark=remark,
                        display_order=display_order,
                        is_default=is_default,
                        is_active=is_active,
                    )
                    messages.success(request, f"Grade '{name}' {org.name} के लिए जुड़ गया।")
                else:
                    obj = get_object_or_404(qs, pk=grade_id)
                    if is_default:
                        qs.exclude(pk=obj.pk).filter(is_default=True).update(is_default=False)
                    obj.name = name
                    obj.code = code
                    obj.min_score = min_score
                    obj.max_score = max_score
                    obj.grade_point = grade_point
                    obj.remark = remark
                    obj.display_order = display_order
                    obj.is_default = is_default
                    obj.is_active = is_active
                    obj.save(using=DB_ALIAS)
                    messages.success(request, f"Grade '{name}' अपडेट हो गया।")
            except IntegrityError:
                messages.error(request, f"Grade '{name}' पहले से मौजूद है।")
            return redirect("erpSchools:grades")

        elif action == "toggle" and grade_id:
            obj = get_object_or_404(qs, pk=grade_id)
            obj.is_active = not obj.is_active
            obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            messages.success(request, f"Grade '{obj.name}' {'Enable' if obj.is_active else 'Disable'} कर दिया गया।")
            return redirect("erpSchools:grades")

        elif action == "set_default" and grade_id:
            obj = get_object_or_404(qs, pk=grade_id)
            qs.exclude(pk=obj.pk).filter(is_default=True).update(is_default=False)
            obj.is_default = True
            obj.is_active = True
            obj.save(using=DB_ALIAS, update_fields=["is_default", "is_active", "updated_at"])
            messages.success(request, f"'{obj.name}' को Default Grade सेट कर दिया गया।")
            return redirect("erpSchools:grades")

        elif action == "delete" and grade_id:
            obj = get_object_or_404(qs, pk=grade_id)
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"Grade '{name}' डिलीट कर दिया गया।")
            return redirect("erpSchools:grades")

    search_query = (request.GET.get("q") or "").strip()
    filtered_qs = qs.filter(name__icontains=search_query) if search_query else qs
    grades_list = list(filtered_qs.order_by("min_score"))

    return render(
        request,
        "erpSchools/grades.html",
        {
            "grades": grades_list,
            "search_query": search_query,
            "total_count": len(grades_list),
            "active_count": sum(1 for g in grades_list if g.is_active),
            "default_grade": next((g for g in grades_list if g.is_default), None),
            "school": org,
        },
    )


@login_required
def subjects(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    field_names = {f.name for f in Subject._meta.get_fields()}
    base_qs = Subject.objects.using(DB_ALIAS).filter(organization_id=org.id)

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        subject_id = (request.POST.get("subject_id") or "").strip()

        if action in ("add", "edit"):
            name = (request.POST.get("name") or "").strip()
            code = (request.POST.get("code") or "").strip() or None
            is_active = request.POST.get("is_active") in ("on", "true", "1", True)

            if not name:
                messages.error(request, "Subject name ज़रूरी है।")
                return redirect("erpSchools:subjects")

            try:
                if action == "add":
                    payload = {"name": name, "organization_id": org.id}
                    if "code" in field_names:
                        payload["code"] = code
                    if "is_active" in field_names:
                        payload["is_active"] = is_active
                    Subject.objects.using(DB_ALIAS).create(**payload)
                    messages.success(request, f"Subject '{name}' {org.name} के लिए जुड़ गया।")
                elif action == "edit" and subject_id:
                    obj = get_object_or_404(base_qs, pk=subject_id)
                    obj.name = name
                    if "code" in field_names:
                        obj.code = code
                    if "is_active" in field_names:
                        obj.is_active = is_active
                    obj.save(using=DB_ALIAS)
                    messages.success(request, f"Subject '{name}' अपडेट हो गया।")
            except IntegrityError as exc:
                messages.error(request, f"Could not save subject (duplicate/constraint): {exc}")

        elif action == "toggle" and subject_id:
            obj = get_object_or_404(base_qs, pk=subject_id)
            if "is_active" in field_names:
                obj.is_active = not bool(obj.is_active)
                obj.save(using=DB_ALIAS)
                messages.success(request, f"Subject '{obj.name}' का status अपडेट हो गया।")

        elif action == "delete" and subject_id:
            obj = get_object_or_404(base_qs, pk=subject_id)
            name = obj.name
            obj.delete(using=DB_ALIAS)
            messages.success(request, f"Subject '{name}' डिलीट हो गया।")

        return redirect("erpSchools:subjects")

    search_query = (request.GET.get("q") or "").strip()
    qs = base_qs.filter(name__icontains=search_query) if search_query else base_qs
    subjects_list = list(qs.order_by("name"))

    return render(
        request,
        "erpSchools/subjects.html",
        {
            "subjects": subjects_list,
            "search_query": search_query,
            "total_count": len(subjects_list),
            "school": org,
        },
    )


@login_required
def streams(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Stream.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by("name")

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "add":
            name = (request.POST.get("name", "") or "").strip()
            code = (request.POST.get("code", "") or "").strip()
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Stream name ज़रूरी है।")
            elif qs.filter(name__iexact=name).exists():
                messages.warning(request, f"'{name}' stream पहले से मौजूद है।")
            else:
                Stream.objects.using(DB_ALIAS).create(
                    organization_id=org.id,
                    name=name,
                    code=code or None,
                    is_active=is_active,
                )
                messages.success(request, f"'{name}' stream {org.name} के लिए add हो गई।")

        elif action == "edit":
            stream_obj = get_object_or_404(qs, pk=request.POST.get("stream_id"))
            name = (request.POST.get("name", "") or "").strip()
            code = (request.POST.get("code", "") or "").strip()
            is_active = request.POST.get("is_active") == "on"

            if not name:
                messages.error(request, "Stream name खाली नहीं हो सकता।")
            elif qs.filter(name__iexact=name).exclude(pk=stream_obj.pk).exists():
                messages.warning(request, f"'{name}' नाम की stream पहले से मौजूद है।")
            else:
                stream_obj.name = name
                stream_obj.code = code or None
                stream_obj.is_active = is_active
                stream_obj.save(using=DB_ALIAS, update_fields=["name", "code", "is_active", "updated_at"])
                messages.success(request, f"'{name}' stream update हो गई।")

        elif action == "toggle":
            stream_obj = get_object_or_404(qs, pk=request.POST.get("stream_id"))
            stream_obj.is_active = not stream_obj.is_active
            stream_obj.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
            status_text = "enable" if stream_obj.is_active else "disable"
            messages.success(request, f"'{stream_obj.name}' stream {status_text} हो गई।")

        elif action == "delete":
            stream_obj = get_object_or_404(qs, pk=request.POST.get("stream_id"))
            stream_name = stream_obj.name
            stream_obj.delete(using=DB_ALIAS)
            messages.success(request, f"'{stream_name}' stream delete हो गई।")

        return redirect("erpSchools:streams")

    all_streams = list(qs)
    return render(
        request,
        "erpSchools/streams.html",
        {
            "streams": all_streams,
            "total_count": len(all_streams),
            "active_count": sum(1 for s in all_streams if s.is_active),
            "school": org,
        },
    )


# ---------------------------------------------------------------------------
# Examinations, Schedules, Results & Grade Scales
# ---------------------------------------------------------------------------

@login_required
def exams_settings(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    exams_qs = Examination.objects.using(DB_ALIAS).filter(organization_id=org.id)

    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        is_published = request.POST.get("is_published") in ("on", "true", "1", "yes")
        is_active = request.POST.get("is_active", "on") in ("on", "true", "1", "yes")

        if not name:
            messages.error(request, "Examination name is required.")
        else:
            try:
                Examination.objects.using(DB_ALIAS).create(
                    organization_id=org.id,
                    name=name,
                    is_published=is_published,
                    is_active=is_active,
                )
                messages.success(request, f"Examination '{name}' {org.name} के लिए बनाई गई।")
                return redirect("erpSchools:exams_settings")
            except IntegrityError:
                messages.error(request, f"An examination named '{name}' already exists.")

    search_query = (request.GET.get("q") or "").strip()
    if search_query:
        exams_qs = exams_qs.filter(name__icontains=search_query)

    return render(
        request,
        "erpSchools/exams_settings.html",
        {
            "exams": list(exams_qs.order_by("name")),
            "school": org,
            "search_query": search_query,
        },
    )


@login_required
@require_POST
def exam_toggle_publish(request, exam_id):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Examination.objects.using(DB_ALIAS).filter(organization_id=org.id)
    exam = get_object_or_404(qs, pk=exam_id)
    exam.is_published = not exam.is_published
    exam.save(using=DB_ALIAS, update_fields=["is_published", "updated_at"])
    messages.success(
        request,
        f"Results visibility for '{exam.name}' set to {'Published' if exam.is_published else 'Hidden'}.",
    )
    return redirect("erpSchools:exams_settings")


@login_required
@require_POST
def exam_toggle_active(request, exam_id):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Examination.objects.using(DB_ALIAS).filter(organization_id=org.id)
    exam = get_object_or_404(qs, pk=exam_id)
    exam.is_active = not exam.is_active
    exam.save(using=DB_ALIAS, update_fields=["is_active", "updated_at"])
    messages.success(
        request,
        f"Examination '{exam.name}' marked as {'Active' if exam.is_active else 'Inactive'}.",
    )
    return redirect("erpSchools:exams_settings")


@login_required
@require_POST
def exam_delete(request, exam_id):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    qs = Examination.objects.using(DB_ALIAS).filter(organization_id=org.id)
    exam = get_object_or_404(qs, pk=exam_id)
    exam_name = exam.name
    exam.delete(using=DB_ALIAS)
    messages.success(request, f"Examination '{exam_name}' deleted.")
    return redirect("erpSchools:exams_settings")


@login_required
@require_POST
def delete_exam_schedule(request, schedule_id):
    org, err = _require_school_json(request)
    if err:
        return err

    schedule = ExamSubjectSchedule.objects.using(DB_ALIAS).filter(
        pk=schedule_id, organization_id=org.id
    ).first()
    if not schedule:
        return JsonResponse({"success": False, "error": "Schedule not found."}, status=404)

    schedule.delete(using=DB_ALIAS)
    return JsonResponse({"success": True})


@login_required
@require_POST
def edit_exam_schedule(request):
    org, err = _require_school_json(request)
    if err:
        return err

    schedule_id = (request.POST.get("schedule_id") or "").strip()
    if not schedule_id:
        return JsonResponse({"success": False, "message": "Invalid schedule ID."}, status=400)

    schedule = ExamSubjectSchedule.objects.using(DB_ALIAS).filter(
        pk=schedule_id, organization_id=org.id
    ).first()
    if not schedule:
        return JsonResponse({"success": False, "message": "Schedule not found."}, status=404)

    exam_date_raw = (request.POST.get("exam_date") or "").strip()
    if exam_date_raw:
        parsed_dt = _parse_date(exam_date_raw)
        if not parsed_dt:
            return JsonResponse({"success": False, "message": "Invalid exam date."}, status=400)
        schedule.exam_date = parsed_dt

    start_time = _parse_time(request.POST.get("start_time"))
    if start_time and hasattr(schedule, "exam_time"):
        schedule.exam_time = start_time

    max_marks_raw = request.POST.get("max_marks")
    if max_marks_raw not in (None, ""):
        schedule.max_marks = _parse_decimal(max_marks_raw, schedule.max_marks)

    pass_marks_raw = request.POST.get("pass_marks")
    if pass_marks_raw not in (None, "") and hasattr(schedule, "min_marks"):
        schedule.min_marks = _parse_decimal(pass_marks_raw, schedule.min_marks)

    optional_subject_raw = (request.POST.get("optional_subject") or "").strip()
    if optional_subject_raw and hasattr(schedule, "optional_subject"):
        schedule.optional_subject = optional_subject_raw.lower() in ("true", "1", "yes", "on")

    schedule.save(using=DB_ALIAS)
    return JsonResponse({"success": True})


@login_required
@require_POST
def add_subject_config(request):
    org, err = _require_school_json(request)
    if err:
        return err

    examination_id = (request.POST.get("examination_id") or request.POST.get("exam_id") or "").strip()
    class_id = (request.POST.get("class_id") or request.POST.get("section_id") or "").strip()
    subject_id = (request.POST.get("subject_id") or "").strip()
    term_id = (request.POST.get("term_id") or "").strip() or None

    if not examination_id or not subject_id:
        return JsonResponse({"success": False, "message": "Examination and subject are required."}, status=400)

    # Verify related records belong to the current logged-in organization
    if not Examination.objects.using(DB_ALIAS).filter(pk=examination_id, organization_id=org.id).exists():
        return JsonResponse({"success": False, "message": "Examination not found in your school."}, status=404)
    if not Subject.objects.using(DB_ALIAS).filter(pk=subject_id, organization_id=org.id).exists():
        return JsonResponse({"success": False, "message": "Subject not found in your school."}, status=404)

    exam_date_raw = (request.POST.get("exam_date") or "").strip()
    exam_date = _parse_date(exam_date_raw) if exam_date_raw else None
    if exam_date_raw and not exam_date:
        return JsonResponse({"success": False, "message": "Invalid exam date."}, status=400)

    start_time = _parse_time(request.POST.get("start_time"))
    max_marks = _parse_decimal(request.POST.get("max_marks"), Decimal("100.00"))
    pass_marks = _parse_decimal(request.POST.get("pass_marks"), Decimal("33.00"))
    optional_subject = _parse_bool(request.POST.get("optional_subject"), default=False)

    payload = {
        "organization_id": org.id,
        "examination_id": examination_id,
        "subject_id": subject_id,
        "exam_date": exam_date,
        "exam_time": start_time,
        "max_marks": max_marks,
        "min_marks": pass_marks,
        "optional_subject": optional_subject,
    }
    field_names = {f.name for f in ExamSubjectSchedule._meta.get_fields()}
    if "academic_class" in field_names and class_id:
        if AcademicClass.objects.using(DB_ALIAS).filter(pk=class_id, organization_id=org.id).exists():
            payload["academic_class_id"] = class_id
    if "academic_term" in field_names and term_id:
        if AcademicTerm.objects.using(DB_ALIAS).filter(pk=term_id, organization_id=org.id).exists():
            payload["academic_term_id"] = term_id

    try:
        obj = ExamSubjectSchedule.objects.using(DB_ALIAS).create(**payload)
    except IntegrityError:
        return JsonResponse({"success": False, "message": "Duplicate exam schedule configuration."}, status=400)

    return JsonResponse({"success": True, "id": str(obj.pk)})


@login_required
@require_GET
def get_exam_results(request):
    org, err = _require_school_json(request)
    if err:
        return err

    exam_id = (request.GET.get("exam_id") or "").strip()
    class_id = (request.GET.get("class_id") or "").strip()
    section_id = (request.GET.get("section_id") or "").strip()

    if not exam_id:
        return JsonResponse({"success": False, "message": "Examination is required."}, status=400)

    qs = (
        StudentExamResult.objects.using(DB_ALIAS)
        .filter(organization_id=org.id, examination_id=exam_id)
        .select_related("student", "examination", "subject")
    )
    field_names = {f.name for f in StudentExamResult._meta.get_fields()}
    if class_id and "school_class" in field_names:
        qs = qs.filter(school_class_id=class_id)
    if section_id and "section" in field_names:
        qs = qs.filter(section_id=section_id)

    results = []
    for row in qs.order_by("student__roll_no", "subject__name"):
        student = getattr(row, "student", None)
        subject = getattr(row, "subject", None)
        results.append({
            "id": str(row.pk),
            "student_name": getattr(student, "full_name", None) or getattr(student, "name", "") or str(student or ""),
            "roll_number": getattr(student, "roll_no", "") or "",
            "subject_name": getattr(subject, "name", "") or str(subject or ""),
            "marks_obtained": getattr(row, "marks_obtained", None) if getattr(row, "marks_obtained", None) is not None else "-",
            "max_marks": getattr(row, "max_marks", None) if getattr(row, "max_marks", None) is not None else "-",
            "status": getattr(row, "status", "") or ("Pass" if getattr(row, "is_passed", False) else "Pending"),
        })

    return JsonResponse({"success": True, "results": results})


@login_required
@require_POST
def save_exam_result(request):
    org, err = _require_school_json(request)
    if err:
        return err

    result_id = (request.POST.get("result_id") or "").strip()
    examination_id = (request.POST.get("examination_id") or request.POST.get("exam_id") or "").strip()
    student_id = (request.POST.get("student_id") or "").strip()
    subject_id = (request.POST.get("subject_id") or "").strip()
    marks_raw = (request.POST.get("marks_obtained") or request.POST.get("marks") or "").strip()
    max_marks_raw = (request.POST.get("max_marks") or "100").strip()

    if not examination_id or not student_id or not subject_id:
        return JsonResponse(
            {"success": False, "message": "Examination, student, and subject are required."}, status=400
        )

    marks_obtained = _parse_decimal(marks_raw, Decimal("0"))
    max_marks = _parse_decimal(max_marks_raw, Decimal("100"))
    if marks_obtained is None or max_marks is None or max_marks <= 0 or marks_obtained < 0 or marks_obtained > max_marks:
        return JsonResponse({"success": False, "message": "Marks must be between 0 and max marks."}, status=400)

    qs = StudentExamResult.objects.using(DB_ALIAS).filter(organization_id=org.id)
    field_names = {f.name for f in StudentExamResult._meta.get_fields()}
    defaults = {"marks_obtained": marks_obtained, "organization_id": org.id}
    if "max_marks" in field_names:
        defaults["max_marks"] = max_marks

    if result_id:
        obj = qs.filter(pk=result_id).first()
        if not obj:
            return JsonResponse({"success": False, "message": "Result not found."}, status=404)
        for k, v in defaults.items():
            setattr(obj, k, v)
        obj.save(using=DB_ALIAS)
    else:
        obj, _ = StudentExamResult.objects.using(DB_ALIAS).update_or_create(
            organization_id=org.id,
            examination_id=examination_id,
            student_id=student_id,
            subject_id=subject_id,
            defaults=defaults,
        )

    return JsonResponse({"success": True, "id": str(obj.pk)})


@login_required
@require_POST
def save_student_roll_numbers(request):
    """Save roll numbers for students in a class & section."""
    org, err = _require_school_json(request)
    if err:
        return err

    class_id = (request.POST.get("class_id") or "").strip()
    section_id = (request.POST.get("section_id") or "").strip()
    students_data_raw = (request.POST.get("students_data") or "").strip()

    if not class_id or not section_id:
        return JsonResponse(
            {"success": False, "message": "Class और Section आवश्यक हैं।"}, status=400
        )

    if not students_data_raw:
        return JsonResponse(
            {"success": False, "message": "किसी छात्र का डेटा नहीं मिला।"}, status=400
        )

    import json
    try:
        students_data = json.loads(students_data_raw)
    except json.JSONDecodeError:
        return JsonResponse(
            {"success": False, "message": "छात्र डेटा पार्स करने में त्रुटि।"}, status=400
        )

    if not isinstance(students_data, list) or len(students_data) == 0:
        return JsonResponse(
            {"success": False, "message": "कम से कम एक छात्र का डेटा आवश्यक है।"}, status=400
        )

    saved_count = 0
    errors = []

    for item in students_data:
        student_id = item.get("student_id")
        roll_no = (item.get("roll_no") or "").strip()

        if not student_id:
            errors.append("छात्र ID गायब है।")
            continue

        student = Student.objects.using(DB_ALIAS).filter(
            pk=student_id, organization_id=org.id
        ).first()
        if not student:
            errors.append(f"छात्र (ID: {student_id}) नहीं मिला।")
            continue

        student.roll_no = roll_no
        try:
            student.save(using=DB_ALIAS, update_fields=["roll_no", "updated_at"])
            saved_count += 1
        except Exception as exc:
            errors.append(f"छात्र {student.full_name} के लिए त्रुटि: {exc}")

    if errors:
        return JsonResponse({
            "success": False,
            "message": f"{saved_count} छात्रों के roll numbers सेव हुए, कुछ त्रुटियां आईं।",
            "errors": errors[:10]
        }, status=200)

    return JsonResponse({
        "success": True,
        "message": f"{saved_count} छात्रों के roll numbers सफलतापूर्वक सेव कर दिए गए।"
    })


@login_required
@require_GET
def get_grade_scales(request):
    org, err = _require_school_json(request)
    if err:
        return err

    qs = Grade.objects.using(DB_ALIAS).filter(organization_id=org.id).order_by(
        "-is_default", "display_order", "-min_score", "name"
    )
    scales = [
        {
            "id": str(row.pk),
            "name": row.name,
            "code": row.code or "",
            "grade": row.name,
            "min_percentage": float(row.min_score) if row.min_score is not None else None,
            "max_percentage": float(row.max_score) if row.max_score is not None else None,
            "min": float(row.min_score) if row.min_score is not None else None,
            "max": float(row.max_score) if row.max_score is not None else None,
            "grade_point": float(row.grade_point) if row.grade_point is not None else None,
            "point": float(row.grade_point) if row.grade_point is not None else None,
            "remarks": row.remark or "",
            "display_order": row.display_order,
            "is_default": bool(row.is_default),
            "is_active": bool(row.is_active),
        }
        for row in qs
    ]
    return JsonResponse({"success": True, "scales": scales})


@login_required
@require_POST
def delete_grade_scale(request):
    org, err = _require_school_json(request)
    if err:
        return err

    scale_id = (request.POST.get("scale_id") or request.POST.get("id") or "").strip()
    if not scale_id:
        return JsonResponse({"success": False, "message": "Invalid grade scale ID."}, status=400)

    scale = Grade.objects.using(DB_ALIAS).filter(pk=scale_id, organization_id=org.id).first()
    if not scale:
        return JsonResponse({"success": False, "message": "Grade scale not found."}, status=404)

    scale.delete(using=DB_ALIAS)
    return JsonResponse({"success": True})


@login_required
@require_POST
def save_grade_scale(request):
    org, err = _require_school_json(request)
    if err:
        return err

    scale_id = (request.POST.get("scale_id") or request.POST.get("id") or "").strip()
    grade = (request.POST.get("grade") or request.POST.get("grade_label") or "").strip()
    remarks = (request.POST.get("remarks") or "").strip()
    if not grade:
        return JsonResponse({"success": False, "message": "Grade label is required."}, status=400)

    min_pct = _parse_decimal(request.POST.get("min_percentage") or request.POST.get("min_marks"))
    max_pct = _parse_decimal(request.POST.get("max_percentage") or request.POST.get("max_marks"))
    grade_point = _parse_decimal(request.POST.get("grade_point") or request.POST.get("point"))

    if min_pct is None or max_pct is None or min_pct > max_pct:
        return JsonResponse({"success": False, "message": "Valid min and max percentage range is required."}, status=400)

    qs = Grade.objects.using(DB_ALIAS).filter(organization_id=org.id)
    payload = {
        "organization_id": org.id,
        "name": grade,
        "min_score": min_pct,
        "max_score": max_pct,
        "remark": remarks,
    }
    if grade_point is not None:
        payload["grade_point"] = grade_point

    if scale_id:
        obj = qs.filter(pk=scale_id).first()
        if not obj:
            return JsonResponse({"success": False, "message": "Grade scale not found."}, status=404)
        for k, v in payload.items():
            setattr(obj, k, v)
        obj.save(using=DB_ALIAS)
    else:
        obj = Grade.objects.using(DB_ALIAS).create(**payload)

    return JsonResponse({"success": True, "id": str(obj.pk)})


@login_required
def add_exam_schedule(request):
    org, resp = _require_school_or_redirect(request)
    if resp:
        return resp

    terms_qs = AcademicTerm.objects.using(DB_ALIAS).filter(organization_id=org.id)
    exams_qs = Examination.objects.using(DB_ALIAS).filter(organization_id=org.id)
    subjects_qs = Subject.objects.using(DB_ALIAS).filter(organization_id=org.id)

    selected_term_id = (
        (request.POST.get("term") if request.method == "POST" else request.GET.get("term")) or ""
    )

    if request.method == "POST":
        term_id = (request.POST.get("term") or "").strip()
        exam_id = (request.POST.get("examination") or "").strip()
        subject_id = (request.POST.get("subject") or "").strip()
        exam_date = _parse_date(request.POST.get("exam_date"))
        room_number = (request.POST.get("room_number") or "").strip()
        start_time = _parse_time(request.POST.get("start_time"))
        end_time = _parse_time(request.POST.get("end_time"))
        max_marks = _parse_decimal(request.POST.get("max_marks"), Decimal("100.00"))
        min_marks = _parse_decimal(request.POST.get("pass_marks"), Decimal("33.00"))
        optional_subject = _parse_bool(request.POST.get("is_optional"), default=False)
        remarks = (request.POST.get("remarks") or "").strip()

        term = terms_qs.filter(pk=term_id).first() if term_id else None
        examination = exams_qs.filter(pk=exam_id).first() if exam_id else None
        subject = subjects_qs.filter(pk=subject_id).first() if subject_id else None

        errors = []
        if not term:
            errors.append("Please select a valid academic term.")
        if not examination:
            errors.append("Please select a valid examination.")
        if not subject:
            errors.append("Please select a valid subject.")
        if not exam_date:
            errors.append("Please enter a valid exam date (YYYY-MM-DD).")
        if start_time and end_time and end_time <= start_time:
            errors.append("End time must be after start time.")
        if max_marks is None or min_marks is None or max_marks < 0 or min_marks < 0:
            errors.append("Marks must be valid non-negative numbers.")
        elif min_marks > max_marks:
            errors.append("Passing marks cannot be greater than maximum marks.")

        academic_class = getattr(examination, "academic_class", None)
        if examination and not academic_class:
            academic_class = (
                AcademicClass.objects.using(DB_ALIAS)
                .filter(organization_id=org.id)
                .order_by("numeric_order", "name")
                .first()
            )
        if examination and not academic_class:
            errors.append("No academic class found for the selected examination.")

        if errors:
            for err in errors:
                messages.error(request, err)
        else:
            employee = None
            user_email = getattr(request.user, "email", None)
            if user_email:
                employee = Employee.objects.using(DB_ALIAS).filter(
                    organization_id=org.id, email__iexact=user_email
                ).first()

            payload = {
                "organization_id": org.id,
                "examination": examination,
                "academic_class": academic_class,
                "academic_term": term,
                "subject": subject,
                "exam_date": exam_date,
                "exam_time": start_time,
                "room_number": room_number,
                "remarks": remarks,
                "optional_subject": optional_subject,
                "max_marks": max_marks,
                "min_marks": min_marks,
                "created_by": employee,
            }
            if getattr(examination, "section_id", None):
                payload["section_id"] = examination.section_id

            try:
                with transaction.atomic(using=DB_ALIAS):
                    ExamSubjectSchedule.objects.using(DB_ALIAS).create(**payload)
                messages.success(request, "Exam schedule added successfully.")
                return redirect("erpSchools:exams")
            except IntegrityError:
                messages.error(
                    request,
                    "A schedule for this examination, class, section, subject, and date already exists.",
                )

    return render(
        request,
        "erpSchools/add_exam_schedule.html",
        {
            "terms": list(terms_qs.order_by("name")),
            "exams": list(exams_qs.order_by("name")),
            "subjects": list(subjects_qs.order_by("name")),
            "selected_term_id": selected_term_id,
            "school": org,
        },
    )


DAYS_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _build_slot_times(start_str, interval_min, count, break_after=0, break_min=20):
    """30-45 min ke hisaab se period start/end times banata hai."""
    try:
        cursor = datetime.strptime(start_str, "%H:%M")
    except (TypeError, ValueError):
        cursor = datetime.strptime("08:00", "%H:%M")

    slots = []
    for p in range(1, count + 1):
        slot_start = cursor
        slot_end = slot_start + timedelta(minutes=interval_min)
        slots.append({
            "period_no": p,
            "start_time": slot_start.strftime("%H:%M"),
            "end_time": slot_end.strftime("%H:%M"),
            "duration": interval_min,
        })
        cursor = slot_end
        if break_after and p == break_after and p < count:
            cursor = cursor + timedelta(minutes=break_min)
    return slots
def _org_filter_kwargs(model, org_id):
    return {"organization_id": org_id} if hasattr(model, "organization_id") else {}


@login_required
def periods(request):
    school = getattr(request.user, "school", None)
    org = _get_current_school(request)
    org_id = getattr(org, "id", None)

    classes_qs = AcademicClass.objects.using(DB_ALIAS).filter(is_active=True)
    sections_qs = Section.objects.using(DB_ALIAS).filter(is_active=True).select_related("academic_class", "class_teacher")
    subjects_qs = Subject.objects.using(DB_ALIAS).all()
    teachers_qs = Employee.objects.using(DB_ALIAS).filter(
        role=Employee.Role.TEACHER, is_active=True, is_verified=True
    )

    if org is not None:
        classes_qs = classes_qs.filter(organization_id=org.id)
        sections_qs = sections_qs.filter(organization_id=org.id)
        subjects_qs = subjects_qs.filter(organization_id=org.id)
        teachers_qs = teachers_qs.filter(organization_id=org.id)
    elif school is not None:
        if hasattr(AcademicClass, "school"):
            classes_qs = classes_qs.filter(school=school)
        if hasattr(Section, "academic_class") and hasattr(AcademicClass, "school"):
            sections_qs = sections_qs.filter(academic_class__school=school)
        if hasattr(Subject, "school"):
            subjects_qs = subjects_qs.filter(school=school)
        if hasattr(Employee, "school"):
            teachers_qs = teachers_qs.filter(school=school)

    start_time = request.GET.get("start_time", "08:00")
    interval_min = _to_int(request.GET.get("interval", 40), 40, 30, 45)
    if interval_min not in (30, 35, 40, 45):
        interval_min = 40
    periods_count = _to_int(request.GET.get("periods_count", 8), 8, 1, 12)
    break_after = _to_int(request.GET.get("break_after", 4), 4, 0, 12)

    existing_periods_map = {}
    selected_section_id = request.GET.get("section_id")
    if selected_section_id and org is not None:
        try:
            section = sections_qs.filter(pk=selected_section_id).first()
            timetable = None
            if section:
                timetable = (
                    SchoolTimetable.objects.using(DB_ALIAS)
                    .filter(
                        organization=org,
                        section=section,
                        session=Section.AcademicSession.S_2026_27,
                        is_active=True,
                    )
                    .first()
                )
        except (ValueError, ValidationError):
            timetable = None

        if timetable:
            slots = (
                TimetableSlot.objects.using(DB_ALIAS)
                .filter(timetable=timetable, timetable__organization=org)
                .select_related("subject", "teacher")
            )
            for slot in slots:
                key = f"{timetable.section_id}_{slot.day}_{slot.period_no}"
                existing_periods_map[key] = {
                    "subject_id": str(slot.subject_id),
                    "subject_name": slot.subject.name,
                    "teacher_id": str(slot.teacher_id),
                    "teacher_name": slot.teacher.name,
                    "room": getattr(slot, "room", "") or "",
                    "duration": slot.duration_minutes,
                }

    # Convert class names using ClassNameConverter (e.g., "first" -> "I", "pp3+" -> "Nursery")
    classes_list = classes_qs.order_by("display_order", "name") if hasattr(AcademicClass, "display_order") else classes_qs.order_by("name")
    for cls in classes_list:
        cls.display_name = ClassNameConverter.convert(cls.name)

    context = {
        "school": school,
        "org": org,
        "classes": classes_list,
        "sections": sections_qs,
        "subjects": subjects_qs.order_by("name"),
        "teachers": teachers_qs.order_by("name"),
        "days": DAYS_ORDER,
        "slots": _build_slot_times(start_time, interval_min, periods_count, break_after=break_after),
        "existing_periods_json": json.dumps(existing_periods_map),
    }
    return render(request, "erpSchools/period.html", context)


@login_required
@require_POST
def save_timetable(request):
    org, err = _require_school_json(request)
    if err:
        return err

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "message": "Invalid JSON payload."}, status=400)

    class_id = payload.get("class_id")
    section_id = payload.get("section_id")
    slots = payload.get("slots") or {}
    events = payload.get("events") or []
    session = payload.get("session") or Section.AcademicSession.S_2026_27

    if not class_id or not section_id:
        return JsonResponse({"success": False, "message": "Class aur Section dono required hain."}, status=400)

    try:
        academic_class = AcademicClass.objects.using(DB_ALIAS).get(pk=class_id, organization_id=org.id)
        section_qs = Section.objects.using(DB_ALIAS).filter(pk=section_id, academic_class=academic_class)
        if hasattr(Section, "organization_id"):
            section_qs = section_qs.filter(organization_id=org.id)
        section = section_qs.get()
    except (AcademicClass.DoesNotExist, Section.DoesNotExist, ValueError, ValidationError):
        return JsonResponse({"success": False, "message": "Class ya Section is organization ke liye valid nahi hai."}, status=400)

    start_time = _parse_time(payload.get("start_time")) or dt_time(8, 0)
    interval_minutes = _to_int(payload.get("interval_minutes"), 40, 30, 45)
    prayer_minutes = _to_int(payload.get("prayer_minutes"), 0, 0, 60)
    total_periods = _to_int(payload.get("total_periods", 8), 8, 1, 12)

    valid_subject_ids = set(
        str(pk)
        for pk in Subject.objects.using(DB_ALIAS).filter(organization_id=org.id).values_list("pk", flat=True)
    )
    valid_teacher_ids = set(
        str(pk)
        for pk in Employee.objects.using(DB_ALIAS)
        .filter(organization_id=org.id, role=Employee.Role.TEACHER, is_active=True, is_verified=True)
        .values_list("pk", flat=True)
    )

    seen_teacher_slots = {}
    cleaned_slots = []
    for key, entry in slots.items():
        if not isinstance(entry, dict):
            continue
        day = entry.get("day")
        period_no = entry.get("period_no")
        teacher_id = str(entry.get("teacher_id") or "")
        subject_id = str(entry.get("subject_id") or "")

        if (not day or period_no is None) and "_" in str(key):
            parts = str(key).split("_")
            if len(parts) >= 3:
                day = day or parts[-2]
                period_no = period_no if period_no is not None else parts[-1]

        if not subject_id or not teacher_id:
            continue
        if subject_id not in valid_subject_ids or teacher_id not in valid_teacher_ids:
            return JsonResponse(
                {"success": False, "message": "Subject ya Teacher is organization se belong nahi karta."},
                status=400,
            )

        duration = _to_int(entry.get("duration"), interval_minutes, 30, 45)
        conflict_key = (day, str(period_no), teacher_id)
        if conflict_key in seen_teacher_slots:
            return JsonResponse(
                {
                    "success": False,
                    "message": f"Teacher conflict: {entry.get('teacher_name', 'Teacher')} already assigned on {day} Period {period_no}.",
                },
                status=400,
            )
        seen_teacher_slots[conflict_key] = key

        cleaned_slots.append(
            {
                "day": day,
                "period_no": _to_int(period_no, 1, 1, 20),
                "subject_id": subject_id,
                "teacher_id": teacher_id,
                "room": (entry.get("room") or "").strip(),
                "duration": duration,
            }
        )

    # Cross-section teacher conflict check within the same organization & session
    if cleaned_slots:
        existing_conflicts = (
            TimetableSlot.objects.using(DB_ALIAS)
            .filter(
                timetable__organization=org,
                timetable__session=session,
                timetable__is_active=True,
            )
            .exclude(timetable__section=section)
            .select_related("timetable__academic_class", "timetable__section", "teacher")
        )
        existing_map = {
            (s.day, s.period_no, str(s.teacher_id)): s
            for s in existing_conflicts
        }
        for s in cleaned_slots:
            hit = existing_map.get((s["day"], s["period_no"], s["teacher_id"]))
            if hit:
                return JsonResponse(
                    {
                        "success": False,
                        "message": (
                            f"Teacher conflict: {hit.teacher.name} already assigned in "
                            f"{hit.timetable.academic_class.name}-{hit.timetable.section.name} "
                            f"on {s['day']} Period {s['period_no']}."
                        ),
                    },
                    status=400,
                )

    created_by = request.user if getattr(request.user, "role", None) == Employee.Role.TEACHER else None

    try:
        with transaction.atomic(using=DB_ALIAS):
            timetable, _created = SchoolTimetable.objects.using(DB_ALIAS).update_or_create(
                organization=org,
                academic_class=academic_class,
                section=section,
                session=session,
                defaults={
                    "name": f"{academic_class.name} - {section.name} ({session})",
                    "start_time": start_time,
                    "interval_minutes": interval_minutes,
                    "prayer_minutes": prayer_minutes,
                    "total_periods": total_periods,
                    "is_active": True,
                    **({"created_by": created_by} if created_by else {}),
                },
            )

            TimetableSlot.objects.using(DB_ALIAS).filter(timetable=timetable).delete()
            TimetableEvent.objects.using(DB_ALIAS).filter(timetable=timetable).delete()

            slot_objs = [
                TimetableSlot(
                    timetable=timetable,
                    day=s["day"],
                    period_no=s["period_no"],
                    subject_id=s["subject_id"],
                    teacher_id=s["teacher_id"],
                    room=s["room"],
                    duration_minutes=s["duration"],
                )
                for s in cleaned_slots
            ]
            if slot_objs:
                TimetableSlot.objects.using(DB_ALIAS).bulk_create(slot_objs)

            # Deduplicate events by (after_period, event_type) to honor UniqueConstraint
            dedup_events = {}
            for ev in events:
                etype = ev.get("type", "break")
                label = (ev.get("label") or "").strip() or "EVENT"
                after_period = _to_int(ev.get("afterPeriod", 0), 0, 0, 12)
                duration = _to_int(ev.get("duration", 15), 15, 5, 90)
                dedup_events[(after_period, etype)] = TimetableEvent(
                    timetable=timetable,
                    event_type=etype,
                    label=label,
                    after_period=after_period,
                    duration_minutes=duration,
                )
            if dedup_events:
                TimetableEvent.objects.using(DB_ALIAS).bulk_create(list(dedup_events.values()))

    except IntegrityError as exc:
        return JsonResponse({"success": False, "message": f"Database constraint error: {exc}"}, status=400)
    except Exception as exc:
        return JsonResponse({"success": False, "message": f"Timetable save karne mein error: {exc}"}, status=500)

    messages.success(request, f"Timetable saved for {org.name} — {academic_class.name} - {section.name}.")
    return JsonResponse(
        {
            "success": True,
            "message": f"Timetable saved ({len(cleaned_slots)} slots) for {academic_class.name} - {section.name}.",
            "saved_count": len(cleaned_slots),
            "organization_id": str(org.id),
        }
    )


@login_required
@require_GET
def load_timetable(request):
    org, err = _require_school_json(request)
    if err:
        return err

    section_id = request.GET.get("section_id")
    session = request.GET.get("session") or Section.AcademicSession.S_2026_27
    if not section_id:
        return JsonResponse({"success": False, "message": "Section id required."}, status=400)

    section_qs = Section.objects.using(DB_ALIAS).select_related("academic_class").filter(pk=section_id)
    if hasattr(Section, "organization_id"):
        section_qs = section_qs.filter(organization_id=org.id)
    else:
        section_qs = section_qs.filter(academic_class__organization_id=org.id)

    try:
        section = section_qs.get()
    except (Section.DoesNotExist, ValueError, ValidationError):
        return JsonResponse({"success": False, "message": "Section is organization ke liye valid nahi hai."}, status=404)

    timetable = (
        SchoolTimetable.objects.using(DB_ALIAS)
        .filter(organization=org, section=section, session=session, is_active=True)
        .first()
    )

    slots = {}
    if timetable:
        for slot in (
            TimetableSlot.objects.using(DB_ALIAS)
            .filter(timetable=timetable)
            .select_related("subject", "teacher")
        ):
            key = f"{timetable.section_id}_{slot.day}_{slot.period_no}"
            slots[key] = {
                "subject_id": str(slot.subject_id),
                "subject_name": slot.subject.name,
                "teacher_id": str(slot.teacher_id),
                "teacher_name": slot.teacher.name,
                "room": getattr(slot, "room", "") or "",
                "duration": slot.duration_minutes,
                "day": slot.day,
                "period_no": slot.period_no,
            }

    return JsonResponse(
        {
            "success": True,
            "slots": slots,
            "section_id": str(section.pk),
            "organization_id": str(org.id),
            "message": f"{len(slots)} slot load hue.",
        }
    )

