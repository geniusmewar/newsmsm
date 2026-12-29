import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from uuid import UUID

import openpyxl
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST

from organizationApp.models import Organization, OrganizationMembership, OrganizationPlan
from .models import AcademicClass, AcademicSession, Category, Section
from .student_models import Student

DB_ALIAS = "institution"

HEADER_ALIASES = {
    "session": "academic_session",
    "student nic id": "student_nic_id",
    "sr no.": "sr_no",
    "sr no": "sr_no",
    "aadhar number": "aadhar_no",
    "aadhaar number": "aadhar_no",
    "student name": "student_name",
    "father name": "father_name",
    "mother name": "mother_name",
    "dob": "date_of_birth",
    "gender": "gender",
    "social category": "social_category",
    "religion": "religion",
    "mother tongue": "mother_tongue",
    "rural/urban": "area_type",
    "habitation or locality": "habitation_or_locality",
    "date of admission": "admission_date",
    "admission number/sr no": "admission_no",
    "belong to bpl": "belong_to_bpl",
    "belong to disadvantaged group": "belong_to_disadvantaged_group",
    "getting free education": "getting_free_education",
    "studying in class": "studying_in_class_name",
    "class studied in prev. year": "class_studied_prev_year",
    "if in class 1, status of previous year": "prev_year_status_if_class_1",
    "days child attended school (in the prev. year)": "days_attended_prev_year",
    "medium of instruction": "medium_of_instruction",
    "type of disablity": "type_of_disability",
    "type of disability": "type_of_disability",
    "no. of uniform sets": "no_of_uniform_sets",
    "free text books": "free_text_books",
    "free transport": "free_transport",
    "free escort": "free_escort",
    "mdm beneficiary": "mdm_beneficiary",
    "free hostel facility": "free_hostel_facility",
    "child attended special training": "child_attended_special_training",
    "in last examination appeard": "appeared_in_last_exam",
    "in last examination appeared": "appeared_in_last_exam",
    "in last examination passed": "passed_in_last_exam",
    "in last examination % marks": "last_exam_percentage",
    "stream (grades 11 & 12)": "stream_name",
    "trade/sector (grades 9 to 12)": "trade_or_sector",
    "mobile number": "mobile_number",
    "email address": "email_address",
}


class _HTMLTableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_cell = False
        self.rows = []
        self.current_row = []
        self.buf = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.current_row = []
        elif tag in ("td", "th"):
            self.in_cell = True
            self.buf = []

    def handle_data(self, data):
        if self.in_cell:
            self.buf.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.in_cell:
            self.current_row.append(re.sub(r"\s+", " ", "".join(self.buf)).strip())
            self.in_cell = False
        elif tag == "tr" and self.current_row:
            self.rows.append(self.current_row)


def _norm_header(val) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val).strip().lower())


def _clean_str(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s.lower() in {"nan", "none", "null"} else s


def _parse_int(val):
    s = _clean_str(val)
    if not s or s.lower() in {"not applicable", "n/a", "-"}:
        return None
    try:
        return int(float(s))
    except (ValueError, TypeError):
        return None


def _parse_decimal(val):
    s = _clean_str(val)
    if not s or s.lower() in {"not applicable", "n/a", "none", "-"}:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _parse_bool(val, default=False) -> bool:
    s = _clean_str(val).lower()
    if s in {"1", "true", "yes", "y", "t"}:
        return True
    if s in {"0", "false", "no", "n", "f", "not applicable", ""}:
        return False
    return default


def _parse_date(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip().split(" ")[0]
    if not s or s.lower() in {"nan", "none", "null", "nat"}:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_gender(val) -> str:
    s = _clean_str(val).lower()
    if s in {"m", "male", "boy"}:
        return Student.Gender.MALE
    if s in {"f", "female", "girl"}:
        return Student.Gender.FEMALE
    return Student.Gender.OTHER


def _parse_area_type(val) -> str:
    s = _clean_str(val).lower()
    if s.startswith("rur"):
        return Student.AreaType.RURAL
    if s.startswith("urb"):
        return Student.AreaType.URBAN
    return ""


def _split_name(full_name: str):
    parts = [p for p in full_name.split() if p]
    if not parts:
        return "", "", ""
    if len(parts) == 1:
        return parts[0], "", ""
    if len(parts) == 2:
        return parts[0], "", parts[1]
    return parts[0], " ".join(parts[1:-1]), parts[-1]


def _resolve_organization(request):
    candidates = [
        request.POST.get("organization_id"),
        request.POST.get("school_id"),
        request.session.get("school_id"),
        request.session.get("organization_id"),
        request.session.get("org_id"),
    ]
    for raw in candidates:
        if not raw:
            continue
        try:
            org_uuid = UUID(str(raw).strip())
        except ValueError:
            continue
        org = Organization.objects.filter(
            pk=org_uuid, is_active=True, deleted_at__isnull=True
        ).first()
        if not org:
            continue
        user = request.user
        if (
            user.is_superuser
            or org.owner_id == user.id
            or OrganizationMembership.objects.filter(
                user=user, organization_id=org.id, is_active=True
            ).exists()
        ):
            return org

    if request.user.is_superuser:
        return Organization.objects.filter(
            is_active=True, deleted_at__isnull=True
        ).order_by("pk").first()
    return None


def _resolve_category(name: str, organization_id):
    clean = _clean_str(name)
    if not clean or clean.lower() in {"not applicable", "n/a"}:
        return None
    qs = Category.objects.using(DB_ALIAS).filter(organization_id=organization_id)
    existing = qs.filter(name__iexact=clean).first()
    if existing:
        return existing
    return Category.objects.using(DB_ALIAS).create(
        organization_id=organization_id,
        name=clean,
    )


def _rows_from_matrix(matrix):
    it = iter(matrix)
    raw_headers = next(it, None)
    if not raw_headers:
        return []
    headers = [_norm_header(h) for h in raw_headers]
    records = []
    for idx, row in enumerate(it, start=2):
        if not row or all(_clean_str(v) == "" for v in row):
            continue
        rec = {}
        for col_i, h in enumerate(headers):
            field = HEADER_ALIASES.get(h)
            if field and col_i < len(row):
                rec[field] = row[col_i]
        records.append((idx, rec))
    return records


def _iter_rows(uploaded_file):
    filename = (uploaded_file.name or "").lower()
    raw_bytes = uploaded_file.read()

    if filename.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
        ws = wb["first"] if "first" in wb.sheetnames else wb.active
        return _rows_from_matrix(ws.iter_rows(values_only=True))

    if filename.endswith(".csv"):
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        return _rows_from_matrix(csv.reader(io.StringIO(text)))

    if filename.endswith(".xls"):
        # Many ERP exports (including first.xls) save HTML tables with an .xls extension.
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        if "<table" in text.lower():
            parser = _HTMLTableParser()
            parser.feed(text)
            return _rows_from_matrix(parser.rows)
        raise ValueError("Legacy binary .xls is not supported; convert to .xlsx or .csv.")

    raise ValueError("Unsupported file format. Please upload .xls (HTML), .xlsx, or .csv.")


@login_required
@require_POST
def import_students_csv(request):
    uploaded_file = (
        request.FILES.get("file")
        or request.FILES.get("csv_file")
        or request.FILES.get("excel_file")
    )
    if not uploaded_file:
        return JsonResponse({"ok": False, "error": "No file uploaded."}, status=400)

    organization = _resolve_organization(request)
    if organization is None or not getattr(organization, "id", None):
        return JsonResponse(
            {"ok": False, "error": "Could not determine the active organization."},
            status=400,
        )

    class_id = (request.POST.get("class_id") or "").strip() or None
    section_id = (request.POST.get("section_id") or "").strip() or None

    academic_class = None
    if class_id:
        academic_class = AcademicClass.objects.using(DB_ALIAS).filter(
            pk=class_id, organization_id=organization.id
        ).first()
        if not academic_class:
            return JsonResponse({"ok": False, "error": "Selected class is invalid."}, status=400)

    section = None
    if section_id:
        sec_qs = Section.objects.using(DB_ALIAS).filter(pk=section_id)
        if academic_class:
            sec_qs = sec_qs.filter(academic_class=academic_class)
        section = sec_qs.first()
        if not section:
            return JsonResponse({"ok": False, "error": "Selected section is invalid."}, status=400)

    try:
        rows = _iter_rows(uploaded_file)
    except Exception as exc:
        return JsonResponse({"ok": False, "error": f"Failed to read file: {exc}"}, status=400)

    if not rows:
        return JsonResponse({"ok": False, "error": "Uploaded file has no data rows."}, status=400)

    # -------------------------------------------------------------------------
    # Subscription plan limit check: ensure importing new students for the
    # current academic session does not exceed the org's plan max_students.
    # -------------------------------------------------------------------------
    active_plan = (
        OrganizationPlan.objects.filter(
            organization_id=organization.id, is_active=True
        )
        .select_related("plan_type_ref")
        .first()
    )

    max_students = None
    plan_session_name = None
    plan_is_session_active = False
    plan_start_date = None
    plan_end_date = None

    if active_plan:
        # Prefer per-organization plan max_students, fall back to plan type ref
        max_students = active_plan.max_students
        if max_students is None and active_plan.plan_type_ref:
            max_students = active_plan.plan_type_ref.max_students
        # Legacy fallback: read from features JSON
        if max_students is None:
            features = getattr(active_plan.plan_type_ref, "features", None) or {}
            if isinstance(features, dict):
                max_students = features.get("max_students")
        if max_students is None:
            code_limits = {"basic": 50, "standard": 200, "premium": 500, "enterprise": 0}
            max_students = code_limits.get(active_plan.plan_type_code)

        plan_session_name = getattr(active_plan, "session_name", "") or ""
        plan_is_session_active = getattr(active_plan, "is_session_active", False)
        plan_start_date = getattr(active_plan, "start_date", None)
        plan_end_date = getattr(active_plan, "end_date", None)

    if max_students is not None and max_students > 0:
        # Determine the session to enforce limit against.
        # Prefer the plan's session_name if the plan session is active;
        # otherwise fall back to the org's current academic session.
        session_name = plan_session_name or "2026-27"
        if plan_session_name and not plan_is_session_active:
            # Plan session marked inactive; fall back to org's current session.
            current_session = (
                AcademicSession.objects.filter(
                    organization_id=organization.id, is_current=True, is_active=True
                )
                .first()
            )
            session_name = current_session.name if current_session else "2026-27"

        # Validate plan date range if dates are set.
        from datetime import date as _date
        today = _date.today()
        if plan_start_date and today < plan_start_date:
            return JsonResponse(
                {
                    "ok": False,
                    "error": (
                        f"Your subscription plan session ({plan_session_name or 'N/A'}) "
                        f"has not started yet (starts {plan_start_date}). "
                        f"Please contact administrator or activate the plan session."
                    ),
                },
                status=400,
            )
        if plan_end_date and today > plan_end_date:
            return JsonResponse(
                {
                    "ok": False,
                    "error": (
                        f"Your subscription plan session ({plan_session_name or 'N/A'}) "
                        f"has expired on {plan_end_date}. "
                        f"Please renew your plan before importing students."
                    ),
                },
                status=400,
            )

        existing_count = Student.objects.using(DB_ALIAS).filter(
            organization_id=organization.id,
            academic_session=session_name,
            is_active=True,
        ).count()

        # Pre-validate rows to count how many would be NEW (not updates).
        valid_rows = []
        for row_num, rec in rows:
            sr_no = _clean_str(rec.get("sr_no")) or _clean_str(rec.get("admission_no"))
            student_name = _clean_str(rec.get("student_name"))
            dob = _parse_date(rec.get("date_of_birth"))
            if sr_no and student_name and dob:
                valid_rows.append((row_num, sr_no))

        if valid_rows:
            existing_sr_nos = set(
                Student.objects.using(DB_ALIAS)
                .filter(
                    organization_id=organization.id,
                    sr_no__in=[sr for _, sr in valid_rows],
                )
                .values_list("sr_no", flat=True)
            )
            new_students = sum(1 for _, sr in valid_rows if sr not in existing_sr_nos)

            if existing_count + new_students > max_students:
                return JsonResponse(
                    {
                        "ok": False,
                        "error": (
                            f"Student limit exceeded for the {session_name} session. "
                            f"Your current plan allows {max_students} students. "
                            f"You already have {existing_count} active students, "
                            f"and this import would add {new_students} new "
                            f"students (total would be {existing_count + new_students}). "
                            f"Please upgrade your subscription plan before importing."
                        ),
                    },
                    status=400,
                )

    created_count = 0
    updated_count = 0
    failed_count = 0
    errors = []
    default_admission_date = timezone.localdate()

    for row_num, rec in rows:
        sr_no = _clean_str(rec.get("sr_no")) or _clean_str(rec.get("admission_no"))
        student_name = _clean_str(rec.get("student_name"))
        dob = _parse_date(rec.get("date_of_birth"))

        if not sr_no:
            failed_count += 1
            errors.append({"row": row_num, "error": "Missing SR No."})
            continue
        if not student_name:
            failed_count += 1
            errors.append({"row": row_num, "sr_no": sr_no, "error": "Missing Student Name"})
            continue
        if not dob:
            failed_count += 1
            errors.append({"row": row_num, "sr_no": sr_no, "error": "Invalid or missing DOB"})
            continue

        first_name, middle_name, last_name = _split_name(student_name)
        admission_date = _parse_date(rec.get("admission_date")) or default_admission_date

        try:
            with transaction.atomic(using=DB_ALIAS):
                category = _resolve_category(rec.get("social_category"), organization.id)
                getting_free_edu = _clean_str(rec.get("getting_free_education"))

                defaults = {
                    "academic_session": _clean_str(rec.get("academic_session")) or "2026-27",
                    "student_nic_id": _clean_str(rec.get("student_nic_id")),
                    "aadhar_no": _clean_str(rec.get("aadhar_no")),
                    "first_name": first_name,
                    "middle_name": middle_name,
                    "last_name": last_name,
                    "father_name": _clean_str(rec.get("father_name")),
                    "mother_name": _clean_str(rec.get("mother_name")),
                    "date_of_birth": dob,
                    "gender": _parse_gender(rec.get("gender")),
                    "category": category,
                    "current_class": academic_class,
                    "admitted_class": academic_class,
                    "current_section": section,
                    "religion": _clean_str(rec.get("religion")),
                    "mother_tongue": _clean_str(rec.get("mother_tongue")),
                    "area_type": _parse_area_type(rec.get("area_type")),
                    "habitation_or_locality": _clean_str(rec.get("habitation_or_locality")),
                    "admission_date": admission_date,
                    "admission_no": _clean_str(rec.get("admission_no")) or sr_no,
                    "belong_to_bpl": _clean_str(rec.get("belong_to_bpl")),
                    "belong_to_disadvantaged_group": _clean_str(rec.get("belong_to_disadvantaged_group")),
                    "getting_free_education": getting_free_edu,
                    "is_rte": _parse_bool(getting_free_edu, default=False),
                    "studying_in_class_name": _clean_str(rec.get("studying_in_class_name"))
                    or (academic_class.name if academic_class else ""),
                    "class_studied_prev_year": _clean_str(rec.get("class_studied_prev_year")),
                    "prev_year_status_if_class_1": _clean_str(rec.get("prev_year_status_if_class_1")),
                    "days_attended_prev_year": _parse_int(rec.get("days_attended_prev_year")),
                    "medium_of_instruction": _clean_str(rec.get("medium_of_instruction")) or "Hindi",
                    "type_of_disability": _clean_str(rec.get("type_of_disability")),
                    "no_of_uniform_sets": _parse_decimal(rec.get("no_of_uniform_sets")),
                    "free_text_books": _clean_str(rec.get("free_text_books")),
                    "free_transport": _clean_str(rec.get("free_transport")),
                    "free_escort": _clean_str(rec.get("free_escort")),
                    "mdm_beneficiary": _clean_str(rec.get("mdm_beneficiary")),
                    "free_hostel_facility": _clean_str(rec.get("free_hostel_facility")),
                    "child_attended_special_training": _clean_str(rec.get("child_attended_special_training")),
                    "appeared_in_last_exam": _clean_str(rec.get("appeared_in_last_exam")),
                    "passed_in_last_exam": _clean_str(rec.get("passed_in_last_exam")),
                    "last_exam_percentage": _parse_decimal(rec.get("last_exam_percentage")),
                    "stream_name": _clean_str(rec.get("stream_name")),
                    "trade_or_sector": _clean_str(rec.get("trade_or_sector")),
                    "mobile_number": _clean_str(rec.get("mobile_number")),
                    "email_address": _clean_str(rec.get("email_address")),
                    "status": Student.Status.ACTIVE,
                    "is_active": True,
                }

                student = Student.objects.using(DB_ALIAS).filter(
                    organization_id=organization.id,
                    sr_no=sr_no,
                ).first()

                if student:
                    for k, v in defaults.items():
                        setattr(student, k, v)
                    student.organization_id = organization.id
                    student.save(using=DB_ALIAS)
                    created = False
                else:
                    Student.objects.using(DB_ALIAS).create(
                        organization_id=organization.id,
                        sr_no=sr_no,
                        **defaults,
                    )
                    created = True

            if created:
                created_count += 1
            else:
                updated_count += 1
        except IntegrityError as exc:
            failed_count += 1
            errors.append({"row": row_num, "sr_no": sr_no, "error": f"DB integrity error: {exc}"})
        except Exception as exc:
            failed_count += 1
            errors.append({"row": row_num, "sr_no": sr_no, "error": str(exc)})

    return JsonResponse(
        {
            "ok": True,
            "created": created_count,
            "updated": updated_count,
            "failed": failed_count,
            "errors": errors[:50],
        }
    )