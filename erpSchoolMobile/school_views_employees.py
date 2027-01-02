from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.apps import apps
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from organizationApp.models import Organization
from .school_views_login import org_login_required

MAX_IMAGE_BYTES = 500 * 1024

ROLE_DISPLAY_MAP = {
    "principal": "Principal",
    "vice_principal": "Vice Principal",
    "headmaster": "Headmaster",
    "teacher": "Teacher",
    "pgt": "PGT",
    "tgt": "TGT",
    "prt": "PRT",
    "ntt": "NTT",
    "sport_coach": "Sport Coach",
    "computer_teacher": "Computer Teacher",
    "school_admin": "School Admin",
    "office_manager": "Office Manager",
    "receptionist": "Receptionist",
    "accountant": "Accountant",
    "librarian": "Librarian",
    "lab_assistant": "Lab Assistant",
    "ldc": "LDC",
    "udc": "UDC",
    "peon": "Peon",
    "security_guard": "Security Guard",
    "driver": "Driver",
    "conductor": "Conductor",
    "other": "Other",
}

TEACHING_ROLES = {
    "principal",
    "vice_principal",
    "headmaster",
    "teacher",
    "pgt",
    "tgt",
    "prt",
    "ntt",
    "sport_coach",
    "computer_teacher",
}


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


def _parse_decimal(value: str):
    if value is None or str(value).strip() == "":
        return None
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return None


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


def _resolve_name(emp) -> str:
    for attr in ("full_name", "name"):
        val = getattr(emp, attr, None)
        if val:
            return str(val)
    parts = [
        getattr(emp, "first_name", "") or "",
        getattr(emp, "middle_name", "") or "",
        getattr(emp, "last_name", "") or "",
    ]
    joined = " ".join(p.strip() for p in parts if p and p.strip())
    if joined:
        return joined
    user = getattr(emp, "user", None)
    if user:
        full = user.get_full_name() if hasattr(user, "get_full_name") else ""
        return full or getattr(user, "username", "") or f"Employee #{emp.pk}"
    return f"Employee #{emp.pk}"


def _employee_card_dict(emp) -> dict:
    role = (
        getattr(emp, "designation", None)
        or getattr(emp, "role", None)
        or getattr(emp, "employee_type", None)
        or "other"
    )
    role_str = str(role).lower()
    return {
        "id": str(emp.pk),
        "name": _resolve_name(emp),
        "qualification": getattr(emp, "qualification", "") or "",
        "is_verified": bool(getattr(emp, "is_verified", False)),
        "role": role_str,
        "get_role_display": ROLE_DISPLAY_MAP.get(role_str, role_str.replace("_", " ").title()),
        "subject": getattr(emp, "department", "") or getattr(emp, "subject", "") or "General",
        "grade": getattr(emp, "grade", "") or "",
        "rating": getattr(emp, "rating", "") or "",
        "phone": getattr(emp, "phone", "") or getattr(emp, "mobile_number", "") or "",
        "email": getattr(emp, "email", "") or "",
    }


def _employee_detail_dict(emp) -> dict:
    dob = getattr(emp, "date_of_birth", None)
    doj = getattr(emp, "date_of_joining", None)
    role = getattr(emp, "designation", None) or getattr(emp, "role", None) or ""
    return {
        "id": str(emp.pk),
        "first_name": getattr(emp, "first_name", "") or "",
        "middle_name": getattr(emp, "middle_name", "") or "",
        "last_name": getattr(emp, "last_name", "") or "",
        "email": getattr(emp, "email", "") or "",
        "phone": getattr(emp, "phone", "") or getattr(emp, "mobile_number", "") or "",
        "gender": getattr(emp, "gender", "") or "",
        "employee_type": getattr(emp, "employee_type", "") or "",
        "designation": role,
        "role": role,
        "department": getattr(emp, "department", "") or "",
        "subject": getattr(emp, "subject", "") or "",
        "date_of_birth": dob.isoformat() if dob else "",
        "date_of_joining": doj.isoformat() if doj else "",
        "blood_group": getattr(emp, "blood_group", "") or "",
        "qualification": getattr(emp, "qualification", "") or "",
        "experience": getattr(emp, "experience", "") or "",
        "salary": str(getattr(emp, "salary", "") or ""),
        "address": getattr(emp, "address", "") or "",
        "district": getattr(emp, "district", "") or "",
        "state": getattr(emp, "state", "") or "",
        "pincode": getattr(emp, "pincode", "") or "",
        "bank_name": getattr(emp, "bank_name", "") or "",
        "account_number": getattr(emp, "account_number", "") or "",
        "ifsc_code": getattr(emp, "ifsc_code", "") or "",
        "bank_branch": getattr(emp, "bank_branch", "") or "",
        "is_active": bool(getattr(emp, "is_active", True)),
    }


def _apply_employee_post_data(emp, request, is_create: bool = False):
    first_name = (request.POST.get("first_name") or "").strip()
    middle_name = (request.POST.get("middle_name") or "").strip()
    last_name = (request.POST.get("last_name") or "").strip()
    full_name = " ".join(p for p in (first_name, middle_name, last_name) if p)

    _set_if_field(emp, "first_name", first_name)
    _set_if_field(emp, "middle_name", middle_name)
    _set_if_field(emp, "last_name", last_name)
    if full_name:
        _set_if_field(emp, "full_name", full_name)
        _set_if_field(emp, "name", full_name)

    email = (request.POST.get("email") or "").strip()
    phone = (request.POST.get("phone") or "").strip()
    _set_if_field(emp, "email", email)
    _set_if_field(emp, "phone", phone)
    _set_if_field(emp, "mobile_number", phone)
    _set_if_field(emp, "gender", (request.POST.get("gender") or "").strip().lower())
    _set_if_field(emp, "employee_type", (request.POST.get("employee_type") or "").strip().lower())

    designation = (request.POST.get("designation") or "").strip().lower()
    _set_if_field(emp, "designation", designation)
    _set_if_field(emp, "role", designation)

    department = (request.POST.get("department") or "").strip()
    _set_if_field(emp, "department", department)
    _set_if_field(emp, "subject", department)

    dob = _parse_date(request.POST.get("date_of_birth", ""))
    doj = _parse_date(request.POST.get("date_of_joining", ""))
    if dob:
        _set_if_field(emp, "date_of_birth", dob)
    if doj:
        _set_if_field(emp, "date_of_joining", doj)

    _set_if_field(emp, "blood_group", (request.POST.get("blood_group") or "").strip())
    _set_if_field(emp, "qualification", (request.POST.get("qualification") or "").strip())
    _set_if_field(emp, "experience", (request.POST.get("experience") or "").strip())

    salary = _parse_decimal(request.POST.get("salary"))
    if salary is not None:
        _set_if_field(emp, "salary", salary)

    _set_if_field(emp, "address", (request.POST.get("address") or "").strip())
    _set_if_field(emp, "district", (request.POST.get("district") or "").strip())
    _set_if_field(emp, "state", (request.POST.get("state") or "").strip())
    _set_if_field(emp, "pincode", (request.POST.get("pincode") or "").strip())
    _set_if_field(emp, "bank_name", (request.POST.get("bank_name") or "").strip())
    _set_if_field(emp, "account_number", (request.POST.get("account_number") or "").strip())
    _set_if_field(emp, "ifsc_code", (request.POST.get("ifsc_code") or "").strip())
    _set_if_field(emp, "bank_branch", (request.POST.get("bank_branch") or "").strip())

    is_active = request.POST.get("is_active") in {"on", "true", "1", "yes"} if "is_active" in request.POST else is_create
    _set_if_field(emp, "is_active", is_active)

    for upload_key, field_name in (("photo", "photo"), ("signature", "signature")):
        upload = request.FILES.get(upload_key)
        if upload and _has_field(type(emp), field_name):
            setattr(emp, field_name, upload)


def _validate_upload_sizes(request):
    for key in ("photo", "signature"):
        upload = request.FILES.get(key)
        if upload and upload.size > MAX_IMAGE_BYTES:
            return f"{key.title()} 500 KB से ज़्यादा नहीं होना चाहिए।"
    return None


@never_cache
@org_login_required
def school_employee(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    employees = []
    if EmployeeModel:
        qs = EmployeeModel.objects.filter(**_org_filter_kwargs(EmployeeModel, school))
        if _has_field(EmployeeModel, "is_active"):
            qs = qs.filter(is_active=True)
        employees = [_employee_card_dict(emp) for emp in qs]

    teacher_count = admin_count = accountant_count = librarian_count = 0
    for item in employees:
        role = item["role"]
        if role in TEACHING_ROLES:
            teacher_count += 1
        elif role in {"admin", "school_admin", "office_manager"}:
            admin_count += 1
        elif role == "accountant":
            accountant_count += 1
        elif role == "librarian":
            librarian_count += 1

    context = {
        "school": school,
        "employee_list": employees,
        "teacher_count": teacher_count,
        "admin_count": admin_count,
        "accountant_count": accountant_count,
        "librarian_count": librarian_count,
    }
    return render(request, "erpSchoolMobile/school_employees.html", context)


@never_cache
@org_login_required
@require_POST
def school_add_employee(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    size_err = _validate_upload_sizes(request)
    if size_err:
        return JsonResponse({"success": False, "message": size_err}, status=400)

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    if not EmployeeModel:
        return JsonResponse({"success": False, "message": "Employee model not found."}, status=400)

    first_name = (request.POST.get("first_name") or "").strip()
    last_name = (request.POST.get("last_name") or "").strip()
    if not first_name or not last_name:
        return JsonResponse({"success": False, "message": "First name और Last name ज़रूरी हैं."}, status=400)

    emp = EmployeeModel(**_org_filter_kwargs(EmployeeModel, school))
    _apply_employee_post_data(emp, request, is_create=True)
    emp.save()

    return JsonResponse({"success": True, "id": str(emp.pk), "message": "Employee added successfully."})


@never_cache
@org_login_required
@require_POST
def school_edit_employee(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    size_err = _validate_upload_sizes(request)
    if size_err:
        return JsonResponse({"success": False, "message": size_err}, status=400)

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    emp_id = (request.POST.get("employee_id") or "").strip()
    emp = (
        EmployeeModel.objects.filter(pk=emp_id, **_org_filter_kwargs(EmployeeModel, school)).first()
        if EmployeeModel
        else None
    )
    if not emp:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    _apply_employee_post_data(emp, request, is_create=False)
    emp.save()
    return JsonResponse({"success": True, "message": "Employee updated successfully."})


@never_cache
@org_login_required
@require_GET
def school_get_employee(request, employee_id):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    emp = (
        EmployeeModel.objects.filter(pk=employee_id, **_org_filter_kwargs(EmployeeModel, school)).first()
        if EmployeeModel
        else None
    )
    if not emp:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    return JsonResponse({"success": True, "employee": _employee_detail_dict(emp)})


@never_cache
@org_login_required
@require_GET
def school_erpSchools_get_employee(request, employee_id=None):
    target_id = employee_id or (request.GET.get("employee_id") or "").strip()
    if not target_id:
        return JsonResponse({"success": False, "message": "employee_id is required."}, status=400)
    return school_get_employee(request, target_id)


@never_cache
@org_login_required
@require_POST
def school_verify_employee(request, employee_id):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    emp = (
        EmployeeModel.objects.filter(pk=employee_id, **_org_filter_kwargs(EmployeeModel, school)).first()
        if EmployeeModel
        else None
    )
    if not emp:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    _set_if_field(emp, "is_verified", True)
    emp.save()
    return JsonResponse({"success": True, "message": "Employee verified successfully."})


@never_cache
@org_login_required
@require_POST
def school_delete_employee(request, employee_id):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    EmployeeModel = _get_model("erpSchools", "Employee") or _get_model("erpSchools", "Staff")
    emp_id = employee_id or (request.POST.get("employee_id") or "").strip()
    emp = (
        EmployeeModel.objects.filter(pk=emp_id, **_org_filter_kwargs(EmployeeModel, school)).first()
        if EmployeeModel
        else None
    )
    if not emp:
        return JsonResponse({"success": False, "message": "Employee not found."}, status=404)

    if _has_field(EmployeeModel, "is_active"):
        emp.is_active = False
        emp.save(update_fields=["is_active"])
    else:
        emp.delete()
    return JsonResponse({"success": True, "message": "Employee deleted successfully."})
