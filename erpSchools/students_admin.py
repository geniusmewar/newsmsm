from django.contrib import admin
from django.utils.html import format_html
from .student_models import Student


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


@admin.register(Student)
class StudentAdmin(InstitutionModelAdmin):
    list_display = (
        "sr_no",
        "full_name_display",
        "organization_name",
        "student_nic_id",
        "academic_session",
        "studying_in_class_name",
        "current_class",
        "current_section",
        "category",
        "gender",
        "mobile_number",
        "status",
        "is_active",
    )
    list_filter = (
        "status",
        "is_active",
        "is_rte",
        "academic_session",
        "gender",
        "area_type",
        "category",
        "current_class",
        "current_section",
    )
    search_fields = (
        "sr_no",
        "admission_no",
        "student_nic_id",
        "first_name",
        "middle_name",
        "last_name",
        "father_name",
        "mother_name",
        "mobile_number",
        "email_address",
        "aadhar_no",
    )
    raw_id_fields = ("organization",)
    list_select_related = ("current_class", "current_section", "stream", "category", "admitted_class")
    ordering = ("academic_session", "first_name", "last_name")
    readonly_fields = ("id", "computed_bmi_display", "photo_preview", "created_at", "updated_at")
    list_per_page = 50
    date_hierarchy = "admission_date"
    actions = ("mark_active", "mark_inactive")

    @admin.display(description="Student Name", ordering="first_name")
    def full_name_display(self, obj: Student) -> str:
        return obj.full_name

    @admin.display(description="Calculated BMI")
    def computed_bmi_display(self, obj: Student) -> str:
        bmi = obj.computed_bmi()
        return str(bmi) if bmi is not None else "-"

    @admin.display(description="Photo Preview")
    def photo_preview(self, obj: Student) -> str:
        if obj.photo:
            return format_html(
                '<img src="{}" style="height:64px;width:64px;object-fit:cover;border-radius:6px;" />',
                obj.photo.url,
            )
        return "-"

    @admin.display(description="Organization")
    def organization_name(self, obj: Student):
        if not obj.organization_id:
            return "-"
        from organizationApp.models import Organization

        org = Organization.objects.filter(pk=obj.organization_id).only("name").first()
        return org.name if org else obj.organization_id

    @admin.action(description="Mark selected students as Active")
    def mark_active(self, request, queryset):
        queryset.using(self.using).update(status=Student.Status.ACTIVE, is_active=True)

    @admin.action(description="Mark selected students as Inactive")
    def mark_inactive(self, request, queryset):
        queryset.using(self.using).update(status=Student.Status.INACTIVE, is_active=False)