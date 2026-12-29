import uuid
from django.db import models
from django.utils import timezone


class Student(models.Model):
    """Unified student model combining profile, parent, address, admission,
    old exam, health, and welfare fields into a single table.
    """

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"
        OTHER = "other", "Other"

    class BloodGroup(models.TextChoices):
        A_POS = "A+", "A+"
        A_NEG = "A-", "A-"
        B_POS = "B+", "B+"
        B_NEG = "B-", "B-"
        AB_POS = "AB+", "AB+"
        AB_NEG = "AB-", "AB-"
        O_POS = "O+", "O+"
        O_NEG = "O-", "O-"
        UNKNOWN = "unknown", "Unknown"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PASSED_OUT = "passed_out", "Passed Out"
        TRANSFERRED = "transferred", "Transferred (TC)"
        DROPPED = "dropped", "Dropped Out"
        INACTIVE = "inactive", "Inactive"

    class AddressType(models.TextChoices):
        CURRENT = "current", "Current Address"
        PERMANENT = "permanent", "Permanent Address"
        BOTH = "both", "Current & Permanent (Same)"

    class AreaType(models.TextChoices):
        RURAL = "rural", "Rural"
        URBAN = "urban", "Urban"

    class GuardianRelation(models.TextChoices):
        FATHER = "father", "Father"
        MOTHER = "mother", "Mother"
        GUARDIAN = "guardian", "Guardian"
        OTHER = "other", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
    "organizationApp.Organization",
    on_delete=models.CASCADE,
    related_name="unified_students",
    db_column="organization",
    db_constraint=False,
)
    student_nic_id = models.CharField(max_length=32, blank=True, default="", db_index=True)
    sr_no = models.CharField(max_length=50, db_index=True)
    roll_no = models.CharField(max_length=32, blank=True, default="")
    first_name = models.CharField(max_length=100, db_index=True)
    middle_name = models.CharField(max_length=100, blank=True, default="")
    last_name = models.CharField(max_length=100, blank=True, default="")
    gender = models.CharField(max_length=12, choices=Gender.choices)
    date_of_birth = models.DateField()
    blood_group = models.CharField(
        max_length=10, choices=BloodGroup.choices, default=BloodGroup.UNKNOWN
    )
    photo = models.ImageField(upload_to="students/photos/", null=True, blank=True)

    current_class = models.ForeignKey(
        "AcademicClass",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="unified_students",
    )
    current_section = models.ForeignKey(
        "Section",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="unified_students",
    )
    stream = models.ForeignKey(
        "Stream",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="unified_students",
    )
    category = models.ForeignKey(
        "erpSchools.Category",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="unified_students",
    )

    is_rte = models.BooleanField(default=False, db_index=True, verbose_name="RTE Student")
    aadhar_no = models.CharField(max_length=20, blank=True, default="")
    religion = models.CharField(max_length=50, blank=True, default="")
    caste = models.CharField(max_length=50, blank=True, default="")
    mother_tongue = models.CharField(max_length=50, blank=True, default="")
    nationality = models.CharField(max_length=50, default="Indian")

    mobile_number = models.CharField(max_length=20, blank=True, default="", db_index=True)
    email_address = models.EmailField(max_length=150, blank=True, default="")

    father_name = models.CharField(max_length=150, blank=True, default="", db_index=True)
    father_phone = models.CharField(max_length=20, blank=True, default="")
    father_alternate_phone = models.CharField(max_length=20, blank=True, default="")
    father_email = models.EmailField(max_length=254, blank=True, default="")
    father_occupation = models.CharField(max_length=120, blank=True, default="")
    father_organization = models.CharField(max_length=150, blank=True, default="")
    father_qualification = models.CharField(max_length=120, blank=True, default="")
    father_annual_income = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    father_aadhar_no = models.CharField(max_length=20, blank=True, default="")
    father_photo = models.ImageField(upload_to="students/parents/father/", null=True, blank=True)

    mother_name = models.CharField(max_length=150, blank=True, default="", db_index=True)
    mother_phone = models.CharField(max_length=20, blank=True, default="")
    mother_alternate_phone = models.CharField(max_length=20, blank=True, default="")
    mother_email = models.EmailField(max_length=254, blank=True, default="")
    mother_occupation = models.CharField(max_length=120, blank=True, default="")
    mother_organization = models.CharField(max_length=150, blank=True, default="")
    mother_qualification = models.CharField(max_length=120, blank=True, default="")
    mother_annual_income = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    mother_aadhar_no = models.CharField(max_length=20, blank=True, default="")
    mother_photo = models.ImageField(upload_to="students/parents/mother/", null=True, blank=True)

    guardian_name = models.CharField(max_length=150, blank=True, default="")
    guardian_relation = models.CharField(
        max_length=16, choices=GuardianRelation.choices, default=GuardianRelation.FATHER
    )
    guardian_phone = models.CharField(max_length=20, blank=True, default="")
    is_primary_contact_father = models.BooleanField(default=True)
    emergency_contact_phone = models.CharField(max_length=20, blank=True, default="")

    address_type = models.CharField(
        max_length=16, choices=AddressType.choices, default=AddressType.BOTH
    )
    area_type = models.CharField(max_length=16, choices=AreaType.choices, blank=True, default="")
    habitation_or_locality = models.TextField(blank=True, default="")
    address_line_1 = models.CharField(max_length=255, blank=True, default="")
    address_line_2 = models.CharField(max_length=255, blank=True, default="")
    landmark = models.CharField(max_length=150, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    district = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    country = models.CharField(max_length=100, default="India")
    postal_code = models.CharField(max_length=20, blank=True, default="")

    admission_no = models.CharField(max_length=64, blank=True, default="", db_index=True)
    admission_date = models.DateField(default=timezone.now)
    academic_session = models.CharField(max_length=20, default="2026-27", db_index=True)
    admitted_class = models.ForeignKey(
        "AcademicClass",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="unified_admissions",
    )
    studying_in_class_name = models.CharField(max_length=50, blank=True, default="")
    class_studied_prev_year = models.CharField(max_length=50, blank=True, default="")
    prev_year_status_if_class_1 = models.CharField(max_length=100, blank=True, default="")
    days_attended_prev_year = models.PositiveIntegerField(null=True, blank=True)
    medium_of_instruction = models.CharField(max_length=50, blank=True, default="Hindi")
    stream_name = models.CharField(max_length=100, blank=True, default="")
    trade_or_sector = models.CharField(max_length=100, blank=True, default="")
    previous_school_name = models.CharField(max_length=255, blank=True, default="")
    previous_school_board = models.CharField(max_length=100, blank=True, default="")
    previous_school_address = models.CharField(max_length=255, blank=True, default="")
    tc_number = models.CharField(max_length=64, blank=True, default="")
    tc_date = models.DateField(null=True, blank=True)
    is_tc_submitted = models.BooleanField(default=False)
    is_birth_certificate_submitted = models.BooleanField(default=False)
    admission_remarks = models.TextField(blank=True, default="")

    last_exam_name = models.CharField(max_length=150, blank=True, default="Last Examination")
    last_exam_board_or_school = models.CharField(max_length=200, blank=True, default="")
    last_exam_passing_year = models.PositiveSmallIntegerField(null=True, blank=True)
    last_exam_roll_no = models.CharField(max_length=50, blank=True, default="")
    appeared_in_last_exam = models.CharField(max_length=32, blank=True, default="")
    passed_in_last_exam = models.CharField(max_length=32, blank=True, default="")
    last_exam_max_marks = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    last_exam_obtained_marks = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    last_exam_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    last_exam_grade_or_division = models.CharField(max_length=32, blank=True, default="")
    last_exam_result_status = models.CharField(max_length=32, default="Pass")
    last_exam_marksheet_file = models.FileField(upload_to="students/old_exams/", null=True, blank=True)

    height_cm = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    weight_kg = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    type_of_disability = models.CharField(
        max_length=100, blank=True, default="", help_text="Type of Disability"
    )
    fitness_remarks = models.TextField(blank=True, default="")

    belong_to_bpl = models.CharField(max_length=32, blank=True, default="")
    belong_to_disadvantaged_group = models.CharField(max_length=64, blank=True, default="")
    getting_free_education = models.CharField(max_length=32, blank=True, default="")
    no_of_uniform_sets = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    free_text_books = models.CharField(max_length=64, blank=True, default="")
    free_transport = models.CharField(max_length=64, blank=True, default="")
    free_escort = models.CharField(max_length=64, blank=True, default="")
    mdm_beneficiary = models.CharField(max_length=64, blank=True, default="")
    free_hostel_facility = models.CharField(max_length=64, blank=True, default="")
    child_attended_special_training = models.CharField(max_length=64, blank=True, default="")

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_verified = models.BooleanField(default=False, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_students_unified"
        ordering = ["first_name", "last_name"]
        verbose_name = "Student"
        verbose_name_plural = "Students"
        indexes = [
            models.Index(fields=["organization", "is_active", "status"], name="uni_stu_org_status_idx"),
            models.Index(fields=["organization", "current_class", "current_section"], name="uni_stu_org_cls_sec_idx"),
            models.Index(fields=["organization", "academic_session"], name="uni_stu_org_session_idx"),
            models.Index(fields=["organization", "is_rte"], name="uni_stu_org_rte_idx"),
            models.Index(fields=["organization", "student_nic_id"], name="uni_stu_org_nic_idx"),
            models.Index(fields=["organization", "mobile_number"], name="uni_stu_org_mobile_idx"),
            models.Index(fields=["organization", "is_verified"], name="uni_stu_org_verified_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "sr_no"],
                name="unique_org_unified_student_sr_no",
            )
        ]

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p).strip()

    def computed_bmi(self):
        if self.height_cm and self.weight_kg and self.height_cm > 0:
            height_m = float(self.height_cm) / 100.0
            return round(float(self.weight_kg) / (height_m ** 2), 1)
        return None

    def __str__(self) -> str:
        return f"{self.full_name} ({self.sr_no})"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)