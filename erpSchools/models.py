import uuid
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

# ---------------------------------------------------------------------------
# employee Members (Teachers, Support employee, Librarians, Accountants)
# ---------------------------------------------------------------------------
class Employee(models.Model):
    """Employees (teachers & support staff) associated with institutions."""

    class Role(models.TextChoices):
        TEACHER = "teacher", "Teacher"
        EMPLOYEE = "employee", "Support employee"
        LIBRARIAN = "librarian", "Librarian"
        ACCOUNTANT = "accountant", "Accountant"

    class Grade(models.TextChoices):
        A = "A", "A"
        B = "B", "B"
        C = "C", "C"
        D = "D", "D"
        NA = "na", "N/A"

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"
        OTHER = "other", "Other"

    class EmployeeType(models.TextChoices):
        TEACHING = "teaching", "Teaching"
        NON_TEACHING = "non_teaching", "Non-Teaching"
        ADMIN_EMPLOYEE = "admin_employee", "Admin Employee"
        SUPPORT_EMPLOYEE = "support_employee", "Support Employee"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="employees",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=200, db_index=True)
    qualification = models.CharField(max_length=255, blank=True, default="")
    experience = models.CharField(max_length=255, blank=True, default="")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.TEACHER)
    subject = models.CharField(max_length=100, blank=True, default="")
    grade = models.CharField(max_length=2, choices=Grade.choices, default=Grade.NA)
    rating = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(max_length=254, blank=True, default="")
    is_active = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=False, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    permissions = models.JSONField(default=dict, blank=True)
    date_joined = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Personal Details
    gender = models.CharField(max_length=12, choices=Gender.choices, blank=True, default="")
    employee_type = models.CharField(
        max_length=20, choices=EmployeeType.choices, blank=True, default=""
    )
    date_of_birth = models.DateField(null=True, blank=True)
    date_of_joining = models.DateField(null=True, blank=True)
    blood_group = models.CharField(max_length=10, blank=True, default="")

    # Address
    address = models.CharField(max_length=255, blank=True, default="")
    district = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    pincode = models.CharField(max_length=20, blank=True, default="")

    # Photos
    photo = models.ImageField(upload_to="employees/photos/", null=True, blank=True)
    signature = models.ImageField(upload_to="employees/signatures/", null=True, blank=True)

    # Bank Details
    bank_name = models.CharField(max_length=100, blank=True, default="")
    account_number = models.CharField(max_length=50, blank=True, default="")
    ifsc_code = models.CharField(max_length=20, blank=True, default="")
    bank_branch = models.CharField(max_length=100, blank=True, default="")

    # Salary
    salary = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "erp_employees"
        ordering = ["-is_active", "name"]
        verbose_name = "Employee"
        verbose_name_plural = "Employees"
        indexes = [
            models.Index(fields=["is_active", "role"], name="emp_active_role_idx"),
            models.Index(fields=["name"], name="emp_name_idx"),
            models.Index(fields=["employee_type"], name="emp_type_idx"),
        ]

    def __str__(self) -> str:
        return self.name




# ---------------------------------------------------------------------------
# Academic Structure  Class
# ---------------------------------------------------------------------------
class AcademicClass(models.Model):
    """Classes like Nursery, LKG, 1st ... 12th (per school)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="school_classes",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=32, blank=True, default="")
    numeric_order = models.PositiveSmallIntegerField(
        default=0, help_text="For sorting classes (e.g., Nursery=0, 1st=1, 10th=10)"
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_classes"
        ordering = ["numeric_order", "name"]
        verbose_name = "Class"
        verbose_name_plural = "Classes"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_class_name",
            )
        ]

    def __str__(self) -> str:
        org_code = ""
        if self.organization_id:
            try:
                from organizationApp.models import Organization

                org = Organization.objects.filter(id=self.organization_id).first()
                if org:
                    org_code = org.code
            except Exception:
                pass
        return f"{self.name} ({org_code})" if org_code else self.name

# ---------------------------------------------------------------------------
# Academic Structure  Stream
# ---------------------------------------------------------------------------
class Stream(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="school_streams",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=32, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_streams"
        ordering = ["name"]
        verbose_name = "Stream"
        verbose_name_plural = "Streams"

    def __str__(self) -> str:
        return self.name

# ---------------------------------------------------------------------------
# Academic Structure  Wings 
# ---------------------------------------------------------------------------

class Wing(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="school_wings",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=32, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_wings"
        ordering = ["name"]
        verbose_name = "Wing"
        verbose_name_plural = "Wings"

    def __str__(self) -> str:
        return self.name
# ---------------------------------------------------------------------------
# Academic Structure  Section
# ---------------------------------------------------------------------------

class Section(models.Model):
    """Sections like A, B, C inside a class."""

    class AcademicSession(models.TextChoices):
        S_2024_25 = "2024-25", "2024-25"
        S_2025_26 = "2025-26", "2025-26"
        S_2026_27 = "2026-27", "2026-27"
        S_2027_28 = "2027-28", "2027-28"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="student_sections",
        db_constraint=False,
        null=True,
        blank=True,
    )
    academic_class = models.ForeignKey(
        "AcademicClass",
        on_delete=models.CASCADE,
        related_name="sections",
    )
    session = models.CharField(
        max_length=20,
        choices=AcademicSession.choices,
        default=AcademicSession.S_2026_27,
        db_index=True,
        help_text="Select academic session for this section",
    )
    name = models.CharField(max_length=50)
    stream = models.ForeignKey(
        "Stream",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sections",
    )
    medium = models.ForeignKey(
        "Medium",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sections",
    )
    class_teacher = models.ForeignKey(
        "Employee",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_sections",
        limit_choices_to={"role": "TEACHER", "is_active": True},
        help_text="Select class teacher for this section",
    )
    shift = models.ForeignKey(
        "Shift",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sections",
    )
    wing = models.ForeignKey(
        "Wing",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sections",
    )
    capacity = models.PositiveIntegerField(default=40)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_sections"
        ordering = ["-session", "academic_class__numeric_order", "name"]
        verbose_name = "Section"
        verbose_name_plural = "Sections"
        constraints = [
            models.UniqueConstraint(
                fields=["academic_class", "session", "name", "stream", "medium", "shift"],
                name="unique_class_session_sec_variant",
                nulls_distinct=False,
            )
        ]

    def __str__(self) -> str:
        class_name = getattr(self.academic_class, "name", "")
        return f"{class_name} - {self.name} ({self.session})"



# ---------------------------------------------------------------------------
# Student Profile 
# --------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# Student Monthly Attendance Register, 
# ---------------------------------------------------------------------------
class MonthlyAttendanceRegister(models.Model):
    """Session-wise monthly attendance register header for a class & section."""

    class Month(models.IntegerChoices):
        JANUARY = 1, "January"
        FEBRUARY = 2, "February"
        MARCH = 3, "March"
        APRIL = 4, "April"
        MAY = 5, "May"
        JUNE = 6, "June"
        JULY = 7, "July"
        AUGUST = 8, "August"
        SEPTEMBER = 9, "September"
        OCTOBER = 10, "October"
        NOVEMBER = 11, "November"
        DECEMBER = 12, "December"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="attendance_registers",
        db_constraint=False,
              null=True,
             blank=True,    
    )
    academic_class = models.ForeignKey(
        AcademicClass,
        on_delete=models.CASCADE,
        related_name="attendance_registers",
    )
    section = models.ForeignKey(
        Section,
        on_delete=models.CASCADE,
        related_name="attendance_registers",
    )
    session = models.CharField(
        max_length=20,
        choices=Section.AcademicSession.choices,
        default=Section.AcademicSession.S_2026_27,
        db_index=True,
    )
    month = models.PositiveSmallIntegerField(choices=Month.choices, db_index=True)
    year = models.PositiveSmallIntegerField(default=2026, db_index=True)
    total_working_days = models.PositiveSmallIntegerField(
        default=0, help_text="Total school working days in this month"
    )
    marked_by = models.ForeignKey(
    Employee,
    on_delete=models.SET_NULL,
    null=True,
    blank=True,
    related_name="managed_attendance_registers",
)
    remarks = models.TextField(blank=True, default="")
    is_locked = models.BooleanField(
        default=False, help_text="Lock register after month-end verification"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_monthly_attendance_registers"
        ordering = ["-year", "-month", "academic_class__numeric_order", "section__name"]
        verbose_name = "Monthly Attendance Register"
        verbose_name_plural = "Monthly Attendance Registers"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "section", "session", "month", "year"],
                name="unique_monthly_attendance_register",
            )
        ]

    def __str__(self) -> str:
        return (
            f"{self.academic_class.name} - {self.section.name} | "
            f"{self.get_month_display()} {self.year} ({self.session})"
        )

# ---------------------------------------------------------------------------
# Student Monthly Attendance Register, 
# ---------------------------------------------------------------------------
class StudentAttendance(models.Model):
    """Daily student attendance entry inside a monthly register."""

    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        HALF_DAY = "half_day", "Half Day"
        LEAVE = "leave", "Leave"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    register = models.ForeignKey(
        MonthlyAttendanceRegister,
        on_delete=models.CASCADE,
        related_name="entries",
    )
    student = models.ForeignKey(
         "Student",
         on_delete=models.CASCADE,
         related_name="attendances",
     )
    date = models.DateField(default=timezone.now, db_index=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PRESENT,
        db_index=True,
    )
    remarks = models.CharField(max_length=255, blank=True, default="")
    marked_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_student_attendance"
        ordering = ["-date", "student__first_name"]
        verbose_name = "Student Attendance"
        verbose_name_plural = "Student Attendances"
        indexes = [
            models.Index(fields=["date", "status"], name="att_date_status_idx"),
            models.Index(fields=["student", "date"], name="att_student_date_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "date"],
                name="unique_student_daily_attendance",
            )
        ]

    def __str__(self) -> str:
        return f"{self.student.full_name} - {self.date} ({self.get_status_display()})"


# ---------------------------------------------------------------------------
# Subjects 
# ---------------------------------------------------------------------------

class Subject(models.Model):
    """Academic subjects per organization (school)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="school_subjects",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=120)  # e.g., Mathematics, Hindi, Physics
    code = models.CharField(max_length=32, blank=True, default="")
    is_optional = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_subjects"
        ordering = ["name"]
        verbose_name = "Subject"
        verbose_name_plural = "Subjects"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_subject",
            )
        ]

    def __str__(self) -> str:
        return self.name


# ---------------------------------------------------------------------------
# Examinations and Results
# ---------------------------------------------------------------------------

class Examination(models.Model):
    """Examination master (e.g., Unit Test 1, Half Yearly, Annual Exam)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="examinations",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=150)  # e.g., Annual Examination 2026-27
    is_published = models.BooleanField(
        default=False, help_text="Show results to students/parents app"
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_examinations"
        ordering = ["name"]
        verbose_name = "Examination"
        verbose_name_plural = "Examinations"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_exam_name",
            )
        ]

    def __str__(self) -> str:
        return self.name

# ---------------------------------------------------------------------------
# Examinations Subject Schedule (Class/Section/Stream/Subject with max & min passing numbers)
# ---------------------------------------------------------------------------
class ExamSubjectSchedule(models.Model):
    """Defines class/section/subject with max & min passing numbers."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="exam_subject_schedules",
        db_constraint=False,
        null=True,
        blank=True,
    )
    academic_term = models.ForeignKey(
        "AcademicTerm",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exam_subject_schedules",
    )
    examination = models.ForeignKey(
        "Examination",
        on_delete=models.CASCADE,
        related_name="subject_schedules",
    )
    academic_class = models.ForeignKey(
        "AcademicClass",
        on_delete=models.CASCADE,
        related_name="exam_schedules",
    )
    section = models.ForeignKey(
        "Section",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exam_schedules",
        help_text="Leave blank if common for all sections of the class",
    )
    subject = models.ForeignKey(
        "Subject",
        on_delete=models.CASCADE,
        related_name="exam_schedules",
    )
    exam_date = models.DateField(null=True, blank=True, verbose_name="Exam Date")
    exam_time = models.TimeField(null=True, blank=True, verbose_name="Exam Time")
    room_number = models.CharField(max_length=40, blank=True, default="", verbose_name="Room / Hall")
    remarks = models.CharField(max_length=255, blank=True, default="", verbose_name="Remarks")
    optional_subject = models.BooleanField(default=False, verbose_name="Optional Subject")
    max_marks = models.DecimalField(
        max_digits=6, decimal_places=2, default=100.00, verbose_name="Max Number"
    )
    min_marks = models.DecimalField(
        max_digits=6, decimal_places=2, default=33.00, verbose_name="Minimum Number"
    )
    created_by = models.ForeignKey(
        "Employee",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exam_subject_schedules",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_exam_subject_schedules"
        ordering = ["academic_class__numeric_order", "subject__name"]
        verbose_name = "Exam Subject Schedule"
        verbose_name_plural = "Exam Subject Schedules"
        constraints = [
            models.UniqueConstraint(
                fields=["examination", "academic_class", "section", "subject", "exam_date"],
                name="unique_exam_class_sec_subject_date",
            )
        ]

    def __str__(self) -> str:
        sec = f"-{self.section.name}" if self.section_id else ""
        return f"{self.examination.name} | {self.academic_class.name}{sec} - {self.subject.name}"


# ---------------------------------------------------------------------------
# Examinations Enrollment (Student-Class-Section mapping to an exam)
# ---------------------------------------------------------------------------
class ExaminationEnrollment(models.Model):
    """Maps students, classes, and sections to an examination within an organization."""

    class EligibilityStatus(models.TextChoices):
        ELIGIBLE = "eligible", "Eligible"
        DETAINED = "detained", "Detained"
        EXEMPTED = "exempted", "Exempted"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="examination_enrollments",
        db_constraint=False,
        null=True,
        blank=True,
    )
    examination = models.ForeignKey(
        Examination,
        on_delete=models.CASCADE,
        related_name="enrollments",
    )
    academic_class = models.ForeignKey(
        AcademicClass,
        on_delete=models.CASCADE,
        related_name="examination_enrollments",
    )
    section = models.ForeignKey(
        Section,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="examination_enrollments",
    )
    student = models.ForeignKey(
         "Student",
        on_delete=models.CASCADE,
        related_name="examination_enrollments",
    )
    exam_roll_no = models.CharField(max_length=32, blank=True, default="")
    status = models.CharField(
        max_length=16,
        choices=EligibilityStatus.choices,
        default=EligibilityStatus.ELIGIBLE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_examination_enrollments"
        ordering = ["academic_class__numeric_order", "section__name", "exam_roll_no", "student__first_name"]
        verbose_name = "Examination Enrollment"
        verbose_name_plural = "Examination Enrollments"
        indexes = [
            models.Index(
                fields=["organization", "examination", "academic_class", "section"],
                name="exam_enr_org_cls_sec_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["examination", "student"],
                name="unique_exam_student_enrollment",
            ),
        ]

    def clean(self):
        super().clean()
        if self.examination_id and self.organization_id and self.examination.organization_id != self.organization_id:
            raise ValidationError("Examination must belong to the same organization.")
        if self.student_id and self.organization_id and self.student.organization_id != self.organization_id:
            raise ValidationError("Student must belong to the same organization.")
        if self.academic_class_id and self.organization_id and self.academic_class.organization_id != self.organization_id:
            raise ValidationError("Class must belong to the same organization.")
        if self.section_id and self.academic_class_id and self.section.academic_class_id != self.academic_class_id:
            raise ValidationError("Section must belong to the selected class.")

    def __str__(self) -> str:
        sec = f"-{self.section.name}" if self.section_id else ""
        return f"{self.examination.name} | {self.student.full_name} ({self.academic_class.name}{sec})"
# ---------------------------------------------------------------------------
# Examinations Results (Student marks, grade, and attendance summary for an exam subject)
# ---------------------------------------------------------------------------
class StudentExamResult(models.Model):
    """Student marks, grade, and attendance summary for an exam subject."""

    class Grade(models.TextChoices):
        A_PLUS = "A+", "A+"
        A = "A", "A"
        B_PLUS = "B+", "B+"
        B = "B", "B"
        C = "C", "C"
        D = "D", "D"
        E = "E", "E (Fail)"
        AB = "AB", "Absent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule = models.ForeignKey(
        ExamSubjectSchedule,
        on_delete=models.CASCADE,
        related_name="results",
    )
    student = models.ForeignKey(
        "Student",
        on_delete=models.CASCADE,
        related_name="exam_results",
    )
    obtained_marks = models.DecimalField(
        max_digits=6, decimal_places=2, default=0.00, verbose_name="Obtained Number"
    )
    grade = models.CharField(
        max_length=4, choices=Grade.choices, blank=True, default=""
    )
    is_absent = models.BooleanField(default=False)
    total_attendance = models.PositiveSmallIntegerField(
        default=0, help_text="Total working days"
    )
    obtained_attendance = models.PositiveSmallIntegerField(
        default=0, help_text="Days student was present"
    )
    remarks = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_student_exam_results"
        ordering = ["student__first_name", "schedule__subject__name"]
        verbose_name = "Student Exam Result"
        verbose_name_plural = "Student Exam Results"
        indexes = [
            models.Index(fields=["schedule", "student"], name="exam_res_sched_stud_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "student"],
                name="unique_student_exam_subject_result",
            )
        ]

    @property
    def is_pass(self) -> bool:
        if self.is_absent:
            return False
        return self.obtained_marks >= self.schedule.min_marks

    def save(self, *args, **kwargs):
        if self.is_absent:
            self.grade = self.Grade.AB
        elif not self.grade and self.schedule_id and self.schedule.max_marks > 0:
            pct = (float(self.obtained_marks) / float(self.schedule.max_marks)) * 100.0
            if pct >= 90:
                self.grade = self.Grade.A_PLUS
            elif pct >= 80:
                self.grade = self.Grade.A
            elif pct >= 70:
                self.grade = self.Grade.B_PLUS
            elif pct >= 60:
                self.grade = self.Grade.B
            elif pct >= 50:
                self.grade = self.Grade.C
            elif pct >= 33:
                self.grade = self.Grade.D
            else:
                self.grade = self.Grade.E
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.student.full_name} - {self.schedule.subject.name}: {self.obtained_marks}/{self.schedule.max_marks}"



class Religion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
    "organizationApp.Organization",
    on_delete=models.CASCADE,
    related_name="religions",
    db_constraint=False,
    null=True,
    blank=True,
)
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "erp_religions"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
class AcademicSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="academic_sessions",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=20, help_text="e.g., 2026-27")
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_sessions"
        ordering = ["-name"]
        verbose_name = "Academic Session"
        verbose_name_plural = "Academic Sessions"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_academic_session_name",
                nulls_distinct=False,
            )
        ]

    def __str__(self) -> str:
        return self.name
    


class AcademicTerm(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="academic_terms",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=50, help_text="e.g., Term 1, Half Yearly, Final")
    code = models.CharField(max_length=20, blank=True, default="", help_text="e.g., T1, T2, FIN")
    order = models.PositiveSmallIntegerField(default=1)
    is_current = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_terms"
        ordering = ["order", "name"]
        verbose_name = "Academic Term"
        verbose_name_plural = "Academic Terms"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_term_name",
                nulls_distinct=False,
            )
        ]

    def __str__(self) -> str:
        return self.name



class Shift(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="shifts",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=50, help_text="e.g., Morning, Afternoon, Evening")
    code = models.CharField(max_length=20, blank=True, default="", help_text="e.g., MORN, AFT")
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    grace_minutes = models.PositiveSmallIntegerField(default=10)
    is_default = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_shifts"
        ordering = ["-is_default", "start_time", "name"]
        verbose_name = "Shift"
        verbose_name_plural = "Shifts"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_shift_name",
                nulls_distinct=False,
            )
        ]

    def __str__(self) -> str:
        return self.name


class Medium(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="school_mediums",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=50, help_text="e.g., English, Hindi")
    code = models.CharField(max_length=20, blank=True, default="", help_text="e.g., ENG, HIN")
    display_order = models.PositiveSmallIntegerField(default=1)
    is_default = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_mediums"
        ordering = ["-is_default", "display_order", "name"]
        verbose_name = "Medium"
        verbose_name_plural = "Mediums"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_medium_name",
                nulls_distinct=False,
            )
        ]

    def __str__(self) -> str:
        return self.name


    
class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="school_categories",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=50, help_text="e.g., General, OBC, SC, ST, EWS")
    code = models.CharField(max_length=20, blank=True, default="", help_text="e.g., GEN, OBC, SC")
    description = models.CharField(max_length=200, blank=True, default="")
    display_order = models.PositiveSmallIntegerField(default=1)
    is_default = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_categories"
        ordering = ["-is_default", "display_order", "name"]
        verbose_name = "Category"
        verbose_name_plural = "Categories"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_category_name",
                nulls_distinct=False,
            )
        ]

    def __str__(self) -> str:
        return self.name

class Grade(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="school_grades",
        db_constraint=False,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=20, help_text="e.g., A+, A, B+")
    code = models.CharField(max_length=20, blank=True, default="", help_text="e.g., G1, G2")
    min_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    max_score = models.DecimalField(max_digits=5, decimal_places=2, default=100)
    grade_point = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    remark = models.CharField(max_length=120, blank=True, default="")
    display_order = models.PositiveSmallIntegerField(default=1)
    is_default = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_grades"
        ordering = ["-is_default", "display_order", "-min_score", "name"]
        verbose_name = "Grade"
        verbose_name_plural = "Grades"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="unique_org_grade_name",
                nulls_distinct=False,
            )
        ]

    def __str__(self) -> str:
        return self.name

# ---------------------------------------------------------------------------
# Period / Timetable (Class & Section Wise Period Scheduler)
# ---------------------------------------------------------------------------


class SchoolTimetable(models.Model):
    """Header for a class & section wise period timetable."""

    class DayChoices(models.TextChoices):
        MONDAY = "Monday", "Monday"
        TUESDAY = "Tuesday", "Tuesday"
        WEDNESDAY = "Wednesday", "Wednesday"
        THURSDAY = "Thursday", "Thursday"
        FRIDAY = "Friday", "Friday"
        SATURDAY = "Saturday", "Saturday"

    class EventType(models.TextChoices):
        PRAYER = "prayer", "Prayer / Assembly"
        BREAK = "break", "Short Break / Recess"
        LUNCH = "lunch", "Lunch Break"
        DISPERSAL = "dispersal", "Dispersal / Closing"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        "organizationApp.Organization",
        on_delete=models.CASCADE,
        related_name="school_timetables",
        db_constraint=False,
        null=True,
        blank=True,
    )
    academic_class = models.ForeignKey(
        "AcademicClass",
        on_delete=models.CASCADE,
        related_name="timetables",
    )
    section = models.ForeignKey(
        "Section",
        on_delete=models.CASCADE,
        related_name="timetables",
    )
    session = models.CharField(
        max_length=20,
        choices=Section.AcademicSession.choices,
        default=Section.AcademicSession.S_2026_27,
        db_index=True,
    )
    name = models.CharField(max_length=150, blank=True, default="")
    start_time = models.TimeField(help_text="School start time")
    interval_minutes = models.PositiveSmallIntegerField(
        default=40, help_text="Period duration in minutes"
    )
    prayer_minutes = models.PositiveSmallIntegerField(
        default=0, help_text="Morning prayer/assembly duration"
    )
    total_periods = models.PositiveSmallIntegerField(default=8)
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        "Employee",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_timetables",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_timetables"
        ordering = ["-created_at"]
        verbose_name = "School Timetable"
        verbose_name_plural = "School Timetables"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "academic_class", "section", "session"],
                name="unique_org_class_section_session_timetable",
            )
        ]
        indexes = [
            models.Index(
                fields=["organization", "academic_class", "section", "is_active"],
                name="tt_org_cls_sec_active_idx",
            ),
        ]

    def __str__(self) -> str:
        cls = getattr(self.academic_class, "name", "")
        sec = getattr(self.section, "name", "")
        return f"{cls} - {sec} Timetable ({self.session})"



class TimetableSlot(models.Model):
    """Single period slot assignment (subject + teacher + room)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    timetable = models.ForeignKey(
        SchoolTimetable,
        on_delete=models.CASCADE,
        related_name="slots",
    )
    day = models.CharField(
        max_length=10,
        choices=SchoolTimetable.DayChoices.choices,
        db_index=True,
    )
    period_no = models.PositiveSmallIntegerField(help_text="Period number 1..N")
    subject = models.ForeignKey(
        "Subject",
        on_delete=models.CASCADE,
        related_name="timetable_slots",
    )
    teacher = models.ForeignKey(
        "Employee",
        on_delete=models.CASCADE,
        related_name="timetable_slots",
        limit_choices_to={"role": "TEACHER", "is_active": True},
    )
    room = models.CharField(max_length=50, blank=True, default="")
    duration_minutes = models.PositiveSmallIntegerField(default=40)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_timetable_slots"
        ordering = ["timetable", "day", "period_no"]
        verbose_name = "Timetable Slot"
        verbose_name_plural = "Timetable Slots"
        constraints = [
            models.UniqueConstraint(
                fields=["timetable", "day", "period_no"],
                name="unique_timetable_day_period",
            ),
            models.UniqueConstraint(
                fields=["timetable", "day", "period_no", "teacher"],
                name="unique_timetable_day_period_teacher",
            ),
        ]
        indexes = [
            models.Index(fields=["timetable", "day"], name="slot_timetable_day_idx"),
            models.Index(
                fields=["teacher", "day", "period_no"],
                name="slot_teacher_day_period_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.timetable} - {self.get_day_display()} P{self.period_no} - {self.subject.name}"



class TimetableEvent(models.Model):
    """Non-teaching events: Prayer, Break, Lunch, Dispersal."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    timetable = models.ForeignKey(
        SchoolTimetable,
        on_delete=models.CASCADE,
        related_name="events",
    )
    event_type = models.CharField(
        max_length=20,
        choices=SchoolTimetable.EventType.choices,
        db_index=True,
    )
    label = models.CharField(max_length=100)
    after_period = models.PositiveSmallIntegerField(
        default=0, help_text="0 = before first period"
    )
    duration_minutes = models.PositiveSmallIntegerField(default=15)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "erp_school_timetable_events"
        ordering = ["timetable", "after_period", "event_type"]
        verbose_name = "Timetable Event"
        verbose_name_plural = "Timetable Events"
        constraints = [
            models.UniqueConstraint(
                fields=["timetable", "after_period", "event_type"],
                name="unique_timetable_after_period_event",
            )
        ]

    def __str__(self) -> str:
        return f"{self.timetable} - {self.get_event_type_display()} ({self.label})"


