import uuid
from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


class OrganizationPlanType(models.Model):
    """Dynamic plan types per organization type (e.g., School Starter, NGO Pro)."""

    class BillingCycle(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        QUARTERLY = "quarterly", "Quarterly"
        YEARLY = "yearly", "Yearly"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    org_type = models.CharField(
        max_length=32,
        choices=[],  # populated in __init__ or via Organization.OrgType.choices
        db_index=True,
        help_text="Target organization type; leave blank for universal plans",
    )
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    billing_cycle = models.CharField(
        max_length=20, choices=BillingCycle.choices, default=BillingCycle.MONTHLY
    )
    default_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    default_discount = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    features = models.JSONField(default=dict, blank=True)
    max_students = models.PositiveIntegerField(
        null=True, blank=True, help_text="Maximum students allowed under this plan type"
    )
    min_students = models.PositiveIntegerField(
        null=True, blank=True, default=0, help_text="Minimum students required under this plan type"
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "organization_plan_types"
        ordering = ["org_type", "default_amount", "name"]
        indexes = [
            models.Index(fields=["org_type", "is_active"], name="orgptype_org_active_idx"),
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self._meta.get_field("org_type")
        if not field.choices:
            field.choices = [("", "All Organization Types")] + list(Organization.OrgType.choices)

    def __str__(self) -> str:
        label = self.get_org_type_display() if self.org_type else "All Types"
        return f"{self.name} ({label})"


class Organization(models.Model):
    class OrgType(models.TextChoices):
        COMPANY = "company", "Company / Pvt Ltd / LLP"
        PROPRIETORSHIP = "proprietorship", "Proprietorship"
        PARTNERSHIP = "partnership", "Partnership"
        SCHOOL_INSTITUTE = "school_institute", "School / Educational Institute"
        NGO_TRUST = "ngo_trust", "NGO / Trust / Society"
        GOVERNMENT_CSC = "government_csc", "Government / CSC / Service Center"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PENDING_VERIFICATION = "pending_verification", "Pending Verification"
        SUSPENDED = "suspended", "Suspended"
        INACTIVE = "inactive", "Inactive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32, unique=True, db_index=True, help_text="Short internal/display org code, e.g., ORG001")
    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=200, db_index=True)
    legal_name = models.CharField(max_length=255, blank=True, default="")
    display_name = models.CharField(max_length=200, blank=True, default="")
    org_type = models.CharField(max_length=32, choices=OrgType.choices, default=OrgType.COMPANY, db_index=True)
    description = models.TextField(blank=True, default="")
    tagline = models.CharField(max_length=255, blank=True, default="")

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_organizations")
    parent_organization = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="child_organizations", help_text="Optional parent/branch/franchise hierarchy")

    email = models.EmailField(max_length=254, db_index=True)
    secondary_email = models.EmailField(max_length=254, blank=True, default="")
    phone = models.CharField(max_length=20, db_index=True)
    alternate_phone = models.CharField(max_length=20, blank=True, default="")
    website = models.URLField(max_length=255, blank=True, default="")

    address_line_1 = models.CharField(max_length=255)
    address_line_2 = models.CharField(max_length=255, blank=True, default="")
    landmark = models.CharField(max_length=150, blank=True, default="")
    city = models.CharField(max_length=100, db_index=True)
    district = models.CharField(max_length=100, blank=True, default="", db_index=True)
    state = models.CharField(max_length=100, db_index=True)
    country = models.CharField(max_length=100, default="India", db_index=True)
    postal_code = models.CharField(max_length=20, db_index=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    logo = models.ImageField(upload_to="organizations/logos/", null=True, blank=True)
    banner = models.ImageField(upload_to="organizations/banners/", null=True, blank=True)
    primary_color = models.CharField(max_length=7, blank=True, default="#1E40AF")
    secondary_color = models.CharField(max_length=7, blank=True, default="#0F172A")

    gstin = models.CharField(
        max_length=15,
        blank=True,
        default="",
        validators=[
            RegexValidator(
                regex=r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$",
                message="Enter a valid 15-character GSTIN.",
                code="invalid_gstin",
            )
        ],
    )
    pan_number = models.CharField(max_length=10, blank=True, default="")
    cin_or_reg_no = models.CharField(max_length=64, blank=True, default="")
    udise = models.BigIntegerField(null=True, blank=True)
    udyam_no = models.CharField(max_length=32, blank=True, default="")
    ngo_no = models.CharField(max_length=32, blank=True, default="")

    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    currency = models.CharField(max_length=3, default="INR")
    language = models.CharField(max_length=16, default="en")

    social_links = models.JSONField(default=dict, blank=True)
    org_settings = models.JSONField(default=dict, blank=True)
    extra_metadata = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING_VERIFICATION, db_index=True)
    is_verified = models.BooleanField(default=False, db_index=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_organizations")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="updated_organizations")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "organizations"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "is_active"], name="org_status_active_idx"),
            models.Index(fields=["state", "district", "city"], name="org_location_idx"),
            models.Index(fields=["owner", "is_active"], name="org_owner_active_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["gstin"],
                condition=models.Q(gstin__gt="") & models.Q(deleted_at__isnull=True),
                name="unique_active_org_gstin",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"

    def mark_verified(self, user=None) -> None:
        self.is_verified = True
        self.status = self.Status.ACTIVE
        self.verified_at = timezone.now()
        if user:
            self.updated_by = user
        self.save(update_fields=["is_verified", "status", "verified_at", "updated_by", "updated_at"])


class OrganizationPlan(models.Model):
    """Registered plan assignment for an organization using a dynamic OrganizationPlanType."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="plans",
        help_text="Organization this plan is associated with",
    )
    plan_type_code = models.CharField(
    max_length=20,
    default="basic",
    help_text="Legacy plan type code before FK migration",
    )
    plan_type_ref = models.ForeignKey(
      OrganizationPlanType,
      on_delete=models.PROTECT,
      null=True,
      blank=True,
      related_name="organization_plans_ref",
      help_text="Reference to the dynamic plan type (optional)",
  )

 
    name = models.CharField(max_length=200, blank=True, help_text="Optional custom display label")
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Amount in INR")
    discount = models.DecimalField(max_digits=5, decimal_places=2, default=0.00, help_text="Discount percentage")
    billing_cycle = models.CharField(
        max_length=20,
        choices=OrganizationPlanType.BillingCycle.choices,
        default=OrganizationPlanType.BillingCycle.MONTHLY,
    )
    description = models.TextField(blank=True, default="", help_text="Plan description/features")
    session_name = models.CharField(max_length=50, blank=True, default="", help_text="e.g., 2026-27")
    start_date = models.DateField(null=True, blank=True, help_text="Plan session start date")
    end_date = models.DateField(null=True, blank=True, help_text="Plan session end date")
    is_session_active = models.BooleanField(default=False, help_text="Whether the plan session is currently active")
    max_students = models.PositiveIntegerField(
        null=True, blank=True, help_text="Maximum students allowed (overrides plan type limit)"
    )
    min_students = models.PositiveIntegerField(
        null=True, blank=True, default=0, help_text="Minimum students required"
    )
    is_active = models.BooleanField(default=True, help_text="Whether the plan is active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "organization_plans"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "is_active"], name="orgplan_org_active_idx"),
            models.Index(fields=["plan_type_code", "is_active"], name="orgplan_type_active_idx"),
            models.Index(fields=["session_name"], name="orgplan_session_idx"),
        ]

    def save(self, *args, **kwargs):
      if not self.name and self.plan_type_ref_id:
          self.name = self.plan_type_ref.name
      super().save(*args, **kwargs)


    def __str__(self) -> str:
        if self.name:
            label = self.name
        elif getattr(self, "plan_type_ref_id", None):
            label = self.plan_type_ref.name
        elif getattr(self, "plan_type_id", None):
            label = self.plan_type.name
        else:
            label = getattr(self, "plan_type_code", None) or "Plan"
        org_name = self.organization.name if self.organization_id else "No Organization"
        return f"{label} - {org_name}"



class OrganizationMembership(models.Model):
    """Links users to multiple organizations with role and default-org support."""

    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        MANAGER = "manager", "Manager"
        MEMBER = "member", "Member"
        VIEWER = "viewer", "Viewer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="organization_memberships")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    designation = models.CharField(max_length=120, blank=True, default="")
    is_default = models.BooleanField(default=False, help_text="Active/default organization when user logs in")
    is_active = models.BooleanField(default=True, db_index=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "organization_memberships"
        ordering = ["-is_default", "joined_at"]
        indexes = [
            models.Index(fields=["user", "is_active"], name="orgmem_user_active_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["organization", "user"], name="unique_org_user_membership"),
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(is_default=True, is_active=True),
                name="unique_user_default_org",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} -> {self.organization} [{self.role}]"
