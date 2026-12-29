from django.contrib import admin
from .models import (
    Organization,
    OrganizationMembership,
    OrganizationPlan,
    OrganizationPlanType,
)


@admin.register(OrganizationPlanType)
class OrganizationPlanTypeAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "code", "org_type", "billing_cycle", "default_amount", "is_active")
    list_filter = ("org_type", "billing_cycle", "is_active")
    search_fields = ("name", "code")
    prepopulated_fields = {"slug": ("name",)} if False else {}


@admin.register(OrganizationPlan)
class OrganizationPlanAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "organization",
        "org_type",
        "plan_type_code",
        "max_students",
        "min_students",
        "session_name",
        "start_date",
        "end_date",
        "is_session_active",
        "amount",
        "discount",
        "billing_cycle",
        "is_active",
        "created_at",
    )
    list_filter = (
        "plan_type_code",
        "organization__org_type",
        "billing_cycle",
        "is_active",
        "is_session_active",
        "created_at",
    )
    search_fields = (
        "id",
        "name",
        "organization__name",
        "organization__code",
        "plan_type_code",
        "session_name",
    )
    autocomplete_fields = ["organization"]
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 25

    @admin.display(ordering="organization__org_type", description="Org Type")
    def org_type(self, obj):
        return obj.organization.get_org_type_display()



@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name", "org_type", "status", "is_verified", "is_active", "created_at")
    list_filter = ("org_type", "status", "is_verified", "is_active")
    search_fields = ("code", "name", "email", "phone", "gstin")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(OrganizationMembership)
class OrganizationMembershipAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "organization", "role", "is_default", "is_active", "joined_at")
    list_filter = ("role", "is_default", "is_active")
    search_fields = ("user__username", "user__email", "organization__name", "organization__code")
    autocomplete_fields = ["organization", "user"]
