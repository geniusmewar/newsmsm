from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from .models import (
    AcademicClass,
    AcademicSession,
    AcademicTerm,
    Category,
    Employee,
    Examination,
    ExaminationEnrollment,
    ExamSubjectSchedule,
    Grade,
    MonthlyAttendanceRegister,
    Section,
    Shift,
    Stream,
    StudentAttendance,
    Subject,
    Medium,
    Religion,
    Wing,
    SchoolTimetable,
    TimetableSlot,
    TimetableEvent,
)

from .student_models import Student

# students_admin registers StudentAdmin for the Student model with the
# admin site (required by autocomplete_fields referencing "student").
from . import students_admin  # noqa: F401

class InstitutionModelAdmin(admin.ModelAdmin):
    using = "institution"

    def get_queryset(self, request):
        return super().get_queryset(request).using(self.using)

    def save_model(self, request, obj, form, change):
        obj.save(using=self.using)

    def delete_model(self, request, obj):
        obj.delete(using=self.using)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.remote_field.model._meta.app_label == "erpSchools":
            kwargs["using"] = self.using
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
# ---------------------------------------------------------------------------
# Inline Classes
# ---------------------------------------------------------------------------


class StudentAttendanceInline(admin.TabularInline):
    model = StudentAttendance
    extra = 1
    autocomplete_fields = ["student"]


class ExamSubjectScheduleInline(admin.TabularInline):
    model = ExamSubjectSchedule
    extra = 1
    autocomplete_fields = ["academic_class", "section", "stream", "subject"]
    fields = (
        "academic_class",
        "section",
        "stream",
        "subject",
        "exam_date",
        "exam_time",
        "max_marks",
        "min_marks",
    )


class ExaminationEnrollmentInline(admin.TabularInline):
    model = ExaminationEnrollment
    extra = 1
    fk_name = "examination"
    autocomplete_fields = ["academic_class", "section", "student"]
    fields = (
        "academic_class",
        "section",
        "student",
        "exam_roll_no",
        "status",
    )


# ---------------------------------------------------------------------------
# employee Members (Teachers, Support employee, Librarians, Accountants)
# ---------------------------------------------------------------------------

@admin.register(Employee)
class EmployeeAdmin(InstitutionModelAdmin):
    list_display = (
        "name",
        "role",
        "employee_type",
        "gender",
        "grade",
        "organization_id",
        "is_active",
        "is_verified",
        "date_joined",
    )
    list_filter = ("role", "employee_type", "gender", "grade", "is_active", "is_verified")
    search_fields = ("name", "qualification", "email", "phone", "id")
    raw_id_fields = ("organization",)
    list_editable = ("is_active",)
    readonly_fields = ("verified_at", "permissions")
    fieldsets = (
        (
            "Basic Info",
            {
                "fields": (
                    "organization",
                    "name",
                    "role",
                    "employee_type",
                    "gender",
                    "qualification",
                    "subject",
                    "grade",
                    "rating",
                    "is_active",
                )
            },
        ),
        (
            "Verification",
            {
                "fields": (
                    "is_verified",
                    "verified_at",
                    "permissions",
                ),
                "classes": ("collapse",),
            },
        ),
        (
            "Personal Details",
            {
                "fields": (
                    "date_of_birth",
                    "date_of_joining",
                    "blood_group",
                    "phone",
                    "email",
                    "address",
                    "district",
                    "state",
                    "pincode",
                )
            },
        ),
        ("Photos", {"fields": ("photo", "signature")}),
        (
            "Bank Details",
            {
                "fields": (
                    "bank_name",
                    "account_number",
                    "ifsc_code",
                    "bank_branch",
                    "salary",
                )
            },
        ),
    )

# ---------------------------------------------------------------------------
# Academic Stream
# ---------------------------------------------------------------------------




@admin.register(Stream)
class StreamAdmin(InstitutionModelAdmin):
    list_display = ("name", "code", "organization_id", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "code")



# ---------------------------------------------------------------------------
# Academic Student Management
# ---------------------------------------------------------------------------






# ---------------------------------------------------------------------------
# Attendance
# ---------------------------------------------------------------------------


@admin.register(MonthlyAttendanceRegister)
class MonthlyAttendanceRegisterAdmin(InstitutionModelAdmin):
    list_display = (
        "academic_class",
        "section",
        "session",
        "month",
        "year",
        "total_working_days",
        "marked_by",
        "is_locked",
        "organization_name",
    )
    list_filter = (
        "session",
        "year",
        "month",
        "academic_class",
        "is_locked",
    )
    search_fields = (
        "academic_class__name",
        "section__name",
        "session",
        "marked_by__name",
    )
    autocomplete_fields = ["academic_class", "section", "marked_by"]
    list_editable = ("is_locked",)

    def organization_name(self, obj):
        if obj.organization_id:
            try:
                from organizationApp.models import Organization

                org = Organization.objects.filter(id=obj.organization_id).first()
                return org.name if org else "-"
            except Exception:
                return "-"
        return "-"

    organization_name.short_description = "Organization"
    inlines = [StudentAttendanceInline]
    list_per_page = 25


@admin.register(StudentAttendance)
class StudentAttendanceAdmin(admin.ModelAdmin):
    list_display = ("student", "register", "date", "status", "remarks")
    list_filter = ("status", "date", "register__session", "register__month", "register__year")
    search_fields = ("student__first_name", "student__sr_no", "register__academic_class__name")
    autocomplete_fields = ["register", "student"]
    list_editable = ("status",)
    list_per_page = 30


# ---------------------------------------------------------------------------
# Subjects and Examinations
# ---------------------------------------------------------------------------


@admin.register(Subject)
class SubjectAdmin(InstitutionModelAdmin):
    list_display = ("name", "code", "is_optional", "organization_name", "is_active")
    list_filter = ("is_optional", "is_active")
    search_fields = ("name", "code")

    def organization_name(self, obj):
        if obj.organization_id:
            try:
                from organizationApp.models import Organization

                org = Organization.objects.filter(id=obj.organization_id).first()
                return org.name if org else "-"
            except Exception:
                return "-"
        return "-"

    organization_name.short_description = "Organization"



@admin.register(Examination)
class ExaminationAdmin(InstitutionModelAdmin):
    list_display = (
        "name",
        "organization_id",
        "is_published",
        "is_active",
        "created_at",
        "updated_at",
    )
    list_filter = ("is_published", "is_active")
    search_fields = ("name",)
    raw_id_fields = ("organization",)
    ordering = ("name",)

@admin.register(ExamSubjectSchedule)
class ExamSubjectScheduleAdmin(InstitutionModelAdmin):
    list_display = (
        "examination",
        "academic_term",
        "academic_class",
        "section",
        "subject",
        "exam_date",
        "exam_time",
        "room_number",
        "optional_subject",
        "max_marks",
        "min_marks",
    )
    list_filter = (
        "academic_term",
        "examination",
        "academic_class",
        "section",
        "subject",
        "optional_subject",
    )
    search_fields = (
        "examination__name",
        "academic_class__name",
        "subject__name",
        "room_number",
    )
    autocomplete_fields = ["examination", "academic_class", "section", "subject"]



@admin.register(ExaminationEnrollment)
class ExaminationEnrollmentAdmin(InstitutionModelAdmin):
    list_display = (
        "student",
        "examination",
        "academic_class",
        "section",
        "exam_roll_no",
        "status",
        "organization_name",
        "created_at",
    )
    list_filter = (
        "examination",
        "academic_class",
        "section",
        "status",
    )
    search_fields = (
        "student__first_name",
        "student__last_name",
        "student__sr_no",
        "exam_roll_no",
        "examination__name",
        "academic_class__name",
    )
    autocomplete_fields = [
        "examination",
        "academic_class",
        "section",
        "student",
    ]
    list_editable = ("exam_roll_no", "status")
    readonly_fields = ("created_at", "updated_at")
    ordering = (
        "examination",
        "academic_class__numeric_order",
        "section__name",
        "exam_roll_no",
        "student__first_name",
    )
    list_per_page = 30

    def organization_name(self, obj):
        if obj.organization_id:
            try:
                from organizationApp.models import Organization

                org = Organization.objects.filter(id=obj.organization_id).first()
                return org.name if org else "-"
            except Exception:
                return "-"
        return "-"

    organization_name.short_description = "Organization"
@admin.register(AcademicClass)
class AcademicClassAdmin(InstitutionModelAdmin):
    list_display = ("name", "numeric_order", "code", "organization_name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")
    list_editable = ("numeric_order", "is_active")
    ordering = ("numeric_order", "name")

    def organization_name(self, obj):
        if obj.organization_id:
            from organizationApp.models import Organization

            org = Organization.objects.filter(id=obj.organization_id).first()
            return org.name if org else "-"
        return "-"

    organization_name.short_description = "Organization"

@admin.register(Wing)
class WingAdmin(InstitutionModelAdmin):
    list_display = ("name", "code", "organization_id", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")

@admin.register(Section)


class SectionAdmin(InstitutionModelAdmin):
    list_display = (
        "name",
        "academic_class",
        "session",
        "stream",
        "medium",
        "shift",
        "wing",
        "class_teacher",
        "capacity",
        "is_active",
    )
    list_filter = ("session", "is_active", "academic_class", "stream", "medium", "shift", "wing")
    search_fields = ("name", "academic_class__name", "class_teacher__name")
    autocomplete_fields = ("academic_class", "class_teacher")
    list_select_related = ("academic_class", "stream", "medium", "shift", "wing", "class_teacher")
    @admin.action(description="Mark selected mediums as active")
    def activate_mediums(self, request, queryset):
        updated = queryset.using(self.using).update(is_active=True)
        self.message_user(request, f"{updated} medium(s) activated.", messages.SUCCESS)

    @admin.action(description="Mark selected mediums as inactive")
    def deactivate_mediums(self, request, queryset):
        updated = queryset.using(self.using).update(is_active=False)
        self.message_user(request, f"{updated} medium(s) deactivated.", messages.SUCCESS)


@admin.register(AcademicSession)
class AcademicSessionAdmin(InstitutionModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_current", "is_active", "organization_id")
    list_filter = ("is_current", "is_active")
    search_fields = ("name",)
    ordering = ("-name",)



@admin.register(AcademicTerm)
class AcademicTermAdmin(InstitutionModelAdmin):
    list_display = (
        "name",
        "code",
        "organization_id",
        "order",
        "is_current",
        "is_active",
        "updated_at",
    )
    list_filter = ("is_current", "is_active")
    search_fields = ("name", "code")
    raw_id_fields = ("organization",)
    ordering = ("order", "name")





@admin.register(Shift)
class ShiftAdmin(InstitutionModelAdmin):
    list_display = ("name", "code", "start_time", "end_time", "grace_minutes", "is_default", "is_active")
    list_filter = ("is_default", "is_active")
    search_fields = ("name", "code")
    ordering = ("-is_default", "start_time", "name")


@admin.register(Medium)
class MediumAdmin(InstitutionModelAdmin):
    list_display = ("name", "code", "display_order", "is_default", "is_active", "organization_id")
    list_filter = ("is_default", "is_active")
    search_fields = ("name", "code")
    ordering = ("-is_default", "display_order", "name")


@admin.register(Category)
class CategoryAdmin(InstitutionModelAdmin):
    list_display = ("name", "code", "display_order", "is_default", "is_active", "organization_id")
    list_filter = ("is_default", "is_active")
    search_fields = ("name", "code", "description")
    ordering = ("-is_default", "display_order", "name")


@admin.register(Religion)
class ReligionAdmin(InstitutionModelAdmin):
    list_display = ("name", "code", "is_active", "organization_id", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "code")
    ordering = ("name",)

@admin.register(Grade)
class GradeAdmin(InstitutionModelAdmin):
    list_display = (
        "name",
        "code",
        "min_score",
        "max_score",
        "grade_point",
        "display_order",
        "is_default",
        "is_active",
        "organization_id",
    )
    list_filter = ("is_default", "is_active")
    search_fields = ("name", "code", "remark")
    ordering = ("-is_default", "display_order", "-min_score", "name")









    
class OrgScopedTimetableAdmin(InstitutionModelAdmin):
    def _user_org_id(self, request):
        """
        Resolve the currently logged-in organization id from the session
        (same logic as _get_current_school in views.py).
        """
        org_id = (
            request.session.get("school_id")
            or request.session.get("organization_id")
            or request.session.get("org_id")
        )
        if not org_id:
            return None

        from organizationApp.models import Organization, OrganizationMembership

        try:
            org = (
                Organization.objects.filter(
                    id=org_id, is_active=True, deleted_at__isnull=True
                )
                .first()
            )
        except (ValueError, ValidationError):
            return None

        if not org:
            return None

        has_membership = OrganizationMembership.objects.filter(
            user=request.user,
            organization_id=org.id,
            is_active=True,
        ).exists()
        if has_membership or org.owner_id == request.user.id or request.user.is_superuser:
            return str(org.id)
        return None

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        org_id = self._user_org_id(request)
        if not org_id:
            return qs.none()
        if self.model is SchoolTimetable:
            return qs.filter(organization_id=org_id)
        return qs.filter(timetable__organization_id=org_id)

    def save_model(self, request, obj, form, change):
        # Set organization on SchoolTimetable (it has a direct organization field)
        if self.model is SchoolTimetable and not getattr(obj, "organization_id", None):
            org_id = self._user_org_id(request)
            if org_id:
                obj.organization_id = org_id
        super().save_model(request, obj, form, change)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Restrict the timetable foreign key to the logged-in org's timetables
        # so slots/events cannot be assigned to another organization's timetable.
        if db_field.name == "timetable" and self.model is not SchoolTimetable:
            org_id = self._user_org_id(request)
            if org_id and not request.user.is_superuser:
                kwargs["queryset"] = SchoolTimetable.objects.filter(
                    organization_id=org_id, is_active=True
                )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

@admin.register(SchoolTimetable)
class SchoolTimetableAdmin(OrgScopedTimetableAdmin):
    list_display = (
        "name",
        "academic_class",
        "section",
        "session",
        "start_time",
        "interval_minutes",
        "prayer_minutes",
        "total_periods",
        "is_active",
        "organization_name",
    )
    list_filter = ("session", "is_active", "academic_class", "section")
    search_fields = ("name", "academic_class__name", "section__name")
    autocomplete_fields = ("academic_class", "section")
    list_editable = ("is_active",)
    list_select_related = ("academic_class", "section")

    def organization_name(self, obj):
        if obj.organization_id:
            try:
                from organizationApp.models import Organization

                org = Organization.objects.filter(id=obj.organization_id).first()
                return org.name if org else "-"
            except Exception:
                return "-"
        return "-"

    organization_name.short_description = "Organization"


@admin.register(TimetableSlot)
class TimetableSlotAdmin(OrgScopedTimetableAdmin):
    list_display = (
        "timetable",
        "day",
        "period_no",
        "subject",
        "teacher",
        "duration_minutes",
    )
    list_filter = ("day", "subject", "teacher")
    search_fields = (
        "subject__name",
        "teacher__name",
        "timetable__academic_class__name",
        "timetable__section__name",
    )
    autocomplete_fields = ("timetable", "subject", "teacher")
    list_select_related = ("timetable", "subject", "teacher")


@admin.register(TimetableEvent)
class TimetableEventAdmin(OrgScopedTimetableAdmin):
    list_display = (
        "timetable",
        "event_type",
        "label",
        "after_period",
        "duration_minutes",
    )
    list_filter = ("event_type", "after_period")
    search_fields = (
        "label",
        "timetable__academic_class__name",
        "timetable__section__name",
    )
    autocomplete_fields = ("timetable",)

