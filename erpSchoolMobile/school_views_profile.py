from decimal import Decimal, InvalidOperation

from django.apps import apps
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from organizationApp.models import Organization
from .school_views_login import org_login_required


def _get_model(app_label: str, model_name: str):
    """Safely fetch a Django model if present in the project."""
    try:
        return apps.get_model(app_label, model_name)
    except LookupError:
        return None


def _has_field(model, field_name: str) -> bool:
    if model is None:
        return False
    return any(getattr(f, "name", None) == field_name for f in model._meta.get_fields())


def _org_filter_kwargs(model, school: Organization) -> dict:
    if model is None:
        return {}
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
        .select_related("owner")
        .first()
    )


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


def _parse_decimal(value, default=Decimal("0")) -> Decimal:
    if value is None or str(value).strip() == "":
        return default
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return default


@never_cache
@org_login_required
def school_profile(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    context = {
        "school": school,
        "active_org_id": str(school.id),
        "active_org_name": school.display_name or school.name,
        "active_org_role": request.session.get("active_org_role", ""),
    }
    return render(request, "erpSchoolMobile/school_profile.html", context)


@never_cache
@org_login_required
def school_wallet(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    WalletModel = None
    for app_label, model_name in (
        ("erpSchools", "SchoolWallet"),
        ("organizationApp", "OrganizationWallet"),
        ("organizationApp", "Wallet"),
    ):
        try:
            WalletModel = apps.get_model(app_label, model_name)
            if WalletModel is not None:
                break
        except LookupError:
            continue

    wallet = None
    if WalletModel:
        if _has_field(WalletModel, "organization"):
            wallet = WalletModel.objects.filter(organization=school).first()
        elif _has_field(WalletModel, "school"):
            wallet = WalletModel.objects.filter(school=school).first()

    context = {
        "school": school,
        "wallet": wallet,
        "active_org_id": str(school.id),
        "active_org_name": school.display_name or school.name,
        "active_org_role": request.session.get("active_org_role", ""),
    }
    return render(request, "erpSchoolMobile/school_wallet.html", context)


@never_cache
@org_login_required
@require_GET
def school_get_school_profile(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    logo_url = ""
    logo_field = getattr(school, "logo", None)
    if logo_field:
        try:
            logo_url = logo_field.url
        except ValueError:
            logo_url = ""

    data = {
        "id": str(school.id),
        "name": getattr(school, "name", "") or "",
        "display_name": getattr(school, "display_name", "") or "",
        "udise": getattr(school, "udise", "") or "",
        "email": getattr(school, "email", "") or "",
        "phone": getattr(school, "phone", "") or "",
        "address_line_1": getattr(school, "address_line_1", "") or "",
        "city": getattr(school, "city", "") or "",
        "district": getattr(school, "district", "") or "",
        "state": getattr(school, "state", "") or "",
        "country": getattr(school, "country", "India") or "India",
        "postal_code": getattr(school, "postal_code", "") or "",
        "gstin": getattr(school, "gstin", "") or "",
        "pan_number": getattr(school, "pan_number", "") or "",
        "logo_url": logo_url,
    }
    return JsonResponse({"success": True, "data": data})


@never_cache
@org_login_required
@require_POST
def school_save_school_profile(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    name = (request.POST.get("name") or "").strip()
    email = (request.POST.get("email") or "").strip()
    if not name or not email:
        return JsonResponse({"success": False, "message": "Name और Email दोनों ज़रूरी हैं।"}, status=400)

    _set_if_field(school, "name", name)
    _set_if_field(school, "email", email)
    _set_if_field(school, "phone", (request.POST.get("phone") or "").strip())
    _set_if_field(school, "address_line_1", (request.POST.get("address_line_1") or "").strip())
    _set_if_field(school, "city", (request.POST.get("city") or "").strip())
    _set_if_field(school, "district", (request.POST.get("district") or "").strip())
    _set_if_field(school, "state", (request.POST.get("state") or "").strip())
    _set_if_field(school, "country", (request.POST.get("country") or "India").strip())
    _set_if_field(school, "postal_code", (request.POST.get("postal_code") or "").strip())
    _set_if_field(school, "gstin", (request.POST.get("gstin") or "").strip().upper())
    _set_if_field(school, "pan_number", (request.POST.get("pan_number") or "").strip().upper())

    if "logo" in request.FILES and _has_field(Organization, "logo"):
        school.logo = request.FILES["logo"]

    school.save()
    request.session["active_school_name"] = getattr(school, "display_name", None) or school.name

    return JsonResponse({"success": True, "message": "School profile updated successfully."})


# Wallet API endpoints (called by wallet.html frontend)

@never_cache
@org_login_required
@require_GET
def api_wallet_summary(request):
    """Return wallet balance/income/expense summary for the active school."""
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    WalletModel = None
    for app_label, model_name in (
        ("erpSchools", "SchoolWallet"),
        ("organizationApp", "OrganizationWallet"),
        ("organizationApp", "Wallet"),
    ):
        try:
            WalletModel = apps.get_model(app_label, model_name)
            if WalletModel is not None:
                break
        except LookupError:
            continue

    total_balance = Decimal("0")
    total_income = Decimal("0")
    total_expense = Decimal("0")

    if WalletModel:
        kw = _org_filter_kwargs(WalletModel, school)
        wallet = WalletModel.objects.filter(**kw).first()
        if wallet:
            if _has_field(WalletModel, "balance"):
                total_balance = _parse_decimal(getattr(wallet, "balance", 0))
            if _has_field(WalletModel, "total_income"):
                total_income = _parse_decimal(getattr(wallet, "total_income", 0))
            elif _has_field(WalletModel, "credit"):
                total_income = _parse_decimal(getattr(wallet, "credit", 0))
            if _has_field(WalletModel, "total_expense"):
                total_expense = _parse_decimal(getattr(wallet, "total_expense", 0))
            elif _has_field(WalletModel, "debit"):
                total_expense = _parse_decimal(getattr(wallet, "debit", 0))

    if total_balance == 0 and total_income == 0 and total_expense == 0:
        LedgerModel = _get_model("erpSchools", "FeeLedger") or _get_model("organizationApp", "WalletLedger") or _get_model("organizationApp", "WalletTransaction")
        if LedgerModel:
            kw = _org_filter_kwargs(LedgerModel, school)
            qs = LedgerModel.objects.filter(**kw)
            for row in qs:
                debit = _parse_decimal(getattr(row, "debit", 0))
                credit = _parse_decimal(getattr(row, "credit", 0))
                total_expense += debit
                total_income += credit
            total_balance = total_income - total_expense

    return JsonResponse({
        "success": True,
        "total_balance": str(total_balance),
        "total_income": str(total_income),
        "total_expense": str(total_expense),
    })


@never_cache
@org_login_required
@require_GET
def api_wallet_transactions(request):
    """Return wallet transaction ledger for the active school."""
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    TxModel = (
        _get_model("erpSchools", "WalletTransaction")
        or _get_model("organizationApp", "WalletTransaction")
        or _get_model("organizationApp", "WalletLedger")
        or _get_model("erpSchools", "FeeLedger")
    )

    transactions = []
    if TxModel:
        kw = _org_filter_kwargs(TxModel, school)
        qs = TxModel.objects.filter(**kw).order_by("-id")[:200]
        for row in qs:
            amount = _parse_decimal(getattr(row, "amount", getattr(row, "credit", 0) or getattr(row, "debit", 0)))
            tx_type = getattr(row, "type", "") or getattr(row, "transaction_type", "")
            if not tx_type:
                credit = _parse_decimal(getattr(row, "credit", 0))
                debit = _parse_decimal(getattr(row, "debit", 0))
                tx_type = "income" if credit >= debit else "expense"
            description = getattr(row, "description", "") or getattr(row, "reason", "") or getattr(row, "title", "") or "Transaction"
            dt = getattr(row, "date", None) or getattr(row, "transaction_date", None) or getattr(row, "created_at", None)
            date_str = dt.strftime("%d %b %Y") if hasattr(dt, "strftime") else str(dt or "")
            category = getattr(row, "category", "") or "General"
            tx_id = str(row.pk)
            transactions.append({
                "id": tx_id,
                "description": description,
                "amount": str(amount),
                "date": date_str,
                "category": category,
                "type": tx_type,
            })

    return JsonResponse({"success": True, "transactions": transactions})


@never_cache
@org_login_required
@require_POST
def api_subscribe_plan(request):
    """Activate a subscription plan for the active school."""
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    import json
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (json.JSONDecodeError, ValueError):
        body = {}

    plan_code = (body.get("plan_code") or request.POST.get("plan_code") or "").strip()
    billing_cycle = (body.get("billing_cycle") or request.POST.get("billing_cycle") or "yearly").strip()
    amount = _parse_decimal(body.get("amount") or request.POST.get("amount"), Decimal("0"))
    max_students = body.get("max_students") or request.POST.get("max_students")
    razorpay_plan_id = body.get("razorpay_plan_id") or request.POST.get("razorpay_plan_id") or ""

    if not plan_code or amount <= 0:
        return JsonResponse({"success": False, "message": "Plan code और valid amount ज़रूरी हैं।"}, status=400)

    WalletModel = None
    for app_label, model_name in (
        ("erpSchools", "SchoolWallet"),
        ("organizationApp", "OrganizationWallet"),
        ("organizationApp", "Wallet"),
    ):
        try:
            WalletModel = apps.get_model(app_label, model_name)
            if WalletModel is not None:
                break
        except LookupError:
            continue

    if not WalletModel:
        return JsonResponse({"success": False, "message": "Wallet model not found."}, status=400)

    kw = _org_filter_kwargs(WalletModel, school)
    wallet = WalletModel.objects.filter(**kw).first()
    if not wallet:
        wallet = WalletModel(**kw)

    _set_if_field(wallet, "plan_code", plan_code)
    _set_if_field(wallet, "billing_cycle", billing_cycle)
    _set_if_field(wallet, "plan_type_code", plan_code)
    if amount:
        _set_if_field(wallet, "amount", amount)
    if max_students:
        _set_if_field(wallet, "max_students", max_students)
    if razorpay_plan_id:
        _set_if_field(wallet, "razorpay_plan_id", razorpay_plan_id)
    _set_if_field(wallet, "is_active", True)
    _set_if_field(wallet, "updated_at", timezone.now())

    wallet.save()
    return JsonResponse({"success": True, "message": f"Plan {plan_code} activated successfully."})


@never_cache
@org_login_required
@require_POST
def api_delete_wallet_transaction(request):
    """Delete a wallet transaction by ID."""
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    import json
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (json.JSONDecodeError, ValueError):
        body = {}

    tx_id = (body.get("transaction_id") or request.POST.get("transaction_id") or "").strip()
    if not tx_id:
        return JsonResponse({"success": False, "message": "transaction_id ज़रूरी है।"}, status=400)

    TxModel = (
        _get_model("erpSchools", "WalletTransaction")
        or _get_model("organizationApp", "WalletTransaction")
        or _get_model("organizationApp", "WalletLedger")
    )

    if not TxModel:
        return JsonResponse({"success": False, "message": "Wallet transaction model not found."}, status=400)

    kw = _org_filter_kwargs(TxModel, school)
    tx = TxModel.objects.filter(pk=tx_id, **kw).first()
    if not tx:
        return JsonResponse({"success": False, "message": "Transaction not found."}, status=404)

    tx.delete()
    return JsonResponse({"success": True, "message": "Transaction deleted successfully."})
