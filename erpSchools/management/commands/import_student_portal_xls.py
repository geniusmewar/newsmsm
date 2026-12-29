import os
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

import pandas as pd
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from organizationApp.models import Organization
from erpSchools.models import (
    AcademicClass,
    StudentAddress,
    StudentAdmission,
    StudentFitness,
    StudentOldExam,
    StudentParent,
    StudentParentLink,
    Student,
    StudentWelfareBenefit,
)


CLASS_NAME_MAP = {
    "pp3+": "Nursery",
    "pp4+": "KG",
    "pp5+": "Prep",
    "first": "I",
    "second": "II",
    "third": "III",
    "fourth": "IV",
    "fifth": "V",
    "sixth": "VI",
    "seventh": "VII",
    "eight": "VIII",
    "eighth": "VIII",
    "ninth": "IX",
    "tenth": "X",
    "eleventh": "XI",
    "twelth": "XII",
    "twelfth": "XII",
}


def normalize_class_name(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    raw = str(value).strip()
    if not raw or raw.lower() in {"nan", "none", "not applicable", "n/a"}:
        return ""
    cleaned = re.sub(r"\s+", " ", raw.lower()).replace("pp.", "pp")
    return CLASS_NAME_MAP.get(cleaned, raw)


def clean_str(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null"}:
        return ""
    return text


def parse_date_ddmmyyyy(value):
    text = clean_str(value)
    if not text or text.lower() in {"not applicable", "n/a"}:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_int(value):
    text = clean_str(value)
    if not text or text.lower() in {"not applicable", "n/a"}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def parse_decimal(value):
    text = clean_str(value)
    if not text or text.lower() in {"not applicable", "n/a"}:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def split_full_name(full_name: str):
    parts = [p for p in re.split(r"\s+", full_name.strip()) if p]
    if not parts:
        return "Unknown", "", ""
    if len(parts) == 1:
        return parts[0], "", ""
    if len(parts) == 2:
        return parts[0], "", parts[1]
    return parts[0], " ".join(parts[1:-1]), parts[-1]


def map_gender(value: str) -> str:
    g = clean_str(value).lower()
    if g in {"m", "male"}:
        return Student.Gender.MALE
    if g in {"f", "female"}:
        return Student.Gender.FEMALE
    return Student.Gender.OTHER


def map_area_type(value: str) -> str:
    a = clean_str(value).lower()
    if a == "rural":
        return StudentAddress.AreaType.RURAL
    if a == "urban":
        return StudentAddress.AreaType.URBAN
    return ""


class Command(BaseCommand):
    help = "Read demo.xls / HTML export row-by-row by column name and save into organization-scoped DB."

    def add_arguments(self, parser):
        parser.add_argument("file_path", type=str, help="Path to demo.xls")
        parser.add_argument("--org-id", required=True, type=str, help="Organization UUID/PK")
        parser.add_argument("--db", default="institution", type=str, help="Database alias (default/institution)")
        parser.add_argument("--dry-run", action="store_true", help="Validate without committing")

    def handle(self, *args, **options):
        file_path = options["file_path"]
        org_id = options["org_id"]
        db_alias = options["db"]
        dry_run = options["dry_run"]

        # Organization lives on the 'default' database (see InstitutionRouter);
        # student records are written to db_alias ('institution').
        try:
            org = Organization.objects.using("default").get(pk=org_id)
        except Organization.DoesNotExist as exc:
            raise CommandError(f"Organization not found: {org_id}") from exc

        ext = os.path.splitext(file_path)[1].lower()
        df = None
        read_error = None

        if ext in (".xls", ".xlsx"):
            # openpyxl handles .xlsx; xlrd handles true binary .xls (if installed).
            # Many school-portal "*.xls" exports are really HTML tables, so try
            # pd.read_html first for .xls before falling back to xlrd.
            if ext == ".xlsx":
                try:
                    df = pd.read_excel(file_path, engine="openpyxl")
                except Exception as exc:  # noqa: BLE001
                    raise CommandError(
                        f"Could not read Excel file '{file_path}': {exc}"
                    ) from exc
            else:  # .xls
                # Try HTML table first (common for portal .xls exports).
                try:
                    tables = pd.read_html(file_path)
                    if tables:
                        df = tables[0]
                except Exception:
                    df = None
                # Fall back to xlrd engine for true binary .xls.
                if df is None or df.empty:
                    try:
                        df = pd.read_excel(file_path, engine="xlrd")
                    except Exception as exc:  # noqa: BLE001
                        read_error = exc
                        df = None
            if df is None or df.empty:
                hint = ""
                if read_error:
                    hint = (
                        f" ({read_error}). "
                        "Install xlrd (pip install xlrd) for true binary .xls "
                        "support, or upload a .xlsx / HTML table file."
                    )
                raise CommandError(f"Could not read data from '{file_path}'{hint}")
        else:
            tables = pd.read_html(file_path)
            if not tables:
                raise CommandError(f"No table found in {file_path}")
            df = tables[0]

        if df is None or df.empty:
            raise CommandError(f"No data rows found in {file_path}")
        saved_count = 0

        with transaction.atomic(using=db_alias):
            for idx, row in df.iterrows():
                row_data = {str(col).strip(): row[col] for col in df.columns}

                sr_no = clean_str(row_data.get("SR No.")) or clean_str(row_data.get("Admission Number/SR No"))
                if not sr_no:
                    self.stderr.write(f"Row {idx + 1}: skipped (missing SR No.)")
                    continue

                full_name = clean_str(row_data.get("Student Name"))
                first_name, middle_name, last_name = split_full_name(full_name)
                dob = parse_date_ddmmyyyy(row_data.get("DOB"))
                if not dob:
                    self.stderr.write(f"Row {idx + 1} (SR {sr_no}): skipped (invalid DOB)")
                    continue

                session = clean_str(row_data.get("Session")) or "2026-27"
                mapped_class_name = normalize_class_name(row_data.get("Studying in Class"))
                academic_class = (
                    AcademicClass.objects.using(db_alias)
                    .filter(organization_id=org.id, name__iexact=mapped_class_name)
                    .first()
                    if mapped_class_name
                    else None
                )

                email_val = clean_str(row_data.get("Email Address"))
                if "@" not in email_val:
                    email_val = ""

                student, _ = Student.objects.using(db_alias).update_or_create(
                    organization=org,
                    sr_no=sr_no,
                    defaults={
                        "serial_no": parse_int(row_data.get("S.No.")),
                        "student_nic_id": clean_str(row_data.get("Student NIC ID")),
                        "first_name": first_name,
                        "middle_name": middle_name,
                        "last_name": last_name,
                        "gender": map_gender(row_data.get("Gender")),
                        "date_of_birth": dob,
                        "current_class": academic_class,
                        "social_category": clean_str(row_data.get("Social Category")),
                        "aadhar_no": clean_str(row_data.get("Aadhar Number"))[:20],
                        "religion": clean_str(row_data.get("Religion")),
                        "mother_tongue": clean_str(row_data.get("Mother Tongue")),
                        "mobile_number": clean_str(row_data.get("Mobile Number"))[:20],
                        "email_address": email_val[:150],
                        "is_rte": clean_str(row_data.get("Getting Free Education")).lower() == "yes",
                        "is_active": True,
                    },
                )

                # Father & Mother records + links
                mobile = clean_str(row_data.get("Mobile Number"))[:20]
                father_name = clean_str(row_data.get("Father Name"))
                if father_name:
                    father, _ = StudentParent.objects.using(db_alias).get_or_create(
                        organization=org,
                        full_name=father_name,
                        phone=mobile,
                        defaults={"email": email_val, "is_active": True},
                    )
                    StudentParentLink.objects.using(db_alias).get_or_create(
                        student=student,
                        parent=father,
                        defaults={
                            "relation": StudentParentLink.Relation.FATHER,
                            "is_primary_contact": True,
                            "is_emergency_contact": True,
                        },
                    )

                mother_name = clean_str(row_data.get("Mother Name"))
                if mother_name:
                    mother, _ = StudentParent.objects.using(db_alias).get_or_create(
                        organization=org,
                        full_name=mother_name,
                        phone=mobile,
                        defaults={"is_active": True},
                    )
                    StudentParentLink.objects.using(db_alias).get_or_create(
                        student=student,
                        parent=mother,
                        defaults={"relation": StudentParentLink.Relation.MOTHER},
                    )

                # Address
                locality = clean_str(row_data.get("Habitation or Locality"))
                area_type = map_area_type(row_data.get("Rural/Urban"))
                if locality or area_type:
                    StudentAddress.objects.using(db_alias).update_or_create(
                        student=student,
                        address_type=StudentAddress.AddressType.BOTH,
                        defaults={
                            "area_type": area_type,
                            "habitation_or_locality": locality,
                            "address_line_1": locality[:255],
                        },
                    )

                # Admission
                admission_date = parse_date_ddmmyyyy(row_data.get("Date of Admission")) or dob
                StudentAdmission.objects.using(db_alias).update_or_create(
                    student=student,
                    defaults={
                        "admission_no": clean_str(row_data.get("Admission Number/SR No")) or sr_no,
                        "admission_date": admission_date,
                        "academic_session": session,
                        "admitted_class": academic_class,
                        "studying_in_class_name": mapped_class_name or clean_str(row_data.get("Studying in Class")),
                        "class_studied_prev_year": normalize_class_name(row_data.get("Class Studied in Prev. Year")),
                        "prev_year_status_if_class_1": clean_str(row_data.get("If in Class 1, Status of Previous Year")),
                        "days_attended_prev_year": parse_int(row_data.get("Days child attended school (in the prev. year)")),
                        "medium_of_instruction": clean_str(row_data.get("Medium of Instruction")) or "Hindi",
                        "stream_name": clean_str(row_data.get("Stream (Grades 11 & 12)")),
                        "trade_or_sector": clean_str(row_data.get("Trade/Sector (Grades 9 to 12)")),
                    },
                )

                # Old Exam
                pct = parse_decimal(row_data.get("In Last Examination % Marks"))
                appeared = clean_str(row_data.get("In Last Examination Appeard"))
                passed = clean_str(row_data.get("In Last Examination Passed"))
                if pct is not None or appeared or passed:
                    StudentOldExam.objects.using(db_alias).update_or_create(
                        student=student,
                        exam_name="Last Examination",
                        defaults={
                            "appeared_in_last_exam": appeared,
                            "passed_in_last_exam": passed,
                            "percentage": pct,
                            "result_status": "Pass" if passed.lower() == "yes" else "N/A",
                        },
                    )

                # Fitness & CWSN
                StudentFitness.objects.using(db_alias).update_or_create(
                    student=student,
                    checkup_date=admission_date,
                    defaults={
                        "type_of_disability": clean_str(row_data.get("Type of Disablity")),
                        "cwsn_facilities": clean_str(row_data.get("Facilities received by CWSN")),
                        "iron_folic_acid_tablets": clean_str(row_data.get("Iron & Folic Acid Tablets")),
                        "deworming_tablets": clean_str(row_data.get("Deworming Tablets")),
                        "vitamin_a_supplement": clean_str(row_data.get("Vitamin-A Supplement")),
                    },
                )

                # Welfare Benefits
                StudentWelfareBenefit.objects.using(db_alias).update_or_create(
                    student=student,
                    academic_session=session,
                    defaults={
                        "belong_to_bpl": clean_str(row_data.get("Belong To BPL")),
                        "belong_to_disadvantaged_group": clean_str(row_data.get("Belong to Disadvantaged Group")),
                        "getting_free_education": clean_str(row_data.get("Getting Free Education")),
                        "no_of_uniform_sets": parse_decimal(row_data.get("No. Of Uniform Sets")),
                        "free_text_books": clean_str(row_data.get("Free Text Books")),
                        "free_transport": clean_str(row_data.get("Free Transport")),
                        "free_escort": clean_str(row_data.get("Free Escort")),
                        "mdm_beneficiary": clean_str(row_data.get("MDM Beneficiary")),
                        "free_hostel_facility": clean_str(row_data.get("Free Hostel Facility")),
                        "child_attended_special_training": clean_str(row_data.get("Child attended Special Training")),
                    },
                )

                saved_count += 1

            if dry_run:
                transaction.set_rollback(True, using=db_alias)

        mode_label = "DRY-RUN" if dry_run else "SAVED"
        self.stdout.write(self.style.SUCCESS(f"[{mode_label}] Processed {saved_count} rows for org={org.id} on db={db_alias}."))