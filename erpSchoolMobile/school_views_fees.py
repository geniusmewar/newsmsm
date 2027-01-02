from decimal import Decimal, InvalidOperation

from django.apps import apps
from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from organizationApp.models import Organization
from .school_views_login import org_login_required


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
        .first()
    )


def _parse_decimal(value, default=Decimal("0")) -> Decimal:
    if value is None or str(value).strip() == "":
        return default
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return default


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


def _student_name(student) -> str:
    if not student:
        return "Student"
    for attr in ("full_name", "name"):
        val = getattr(student, attr, None)
        if val:
            return str(val)
    parts = [getattr(student, "first_name", "") or "", getattr(student, "last_name", "") or ""]
    joined = " ".join(p.strip() for p in parts if p).strip()
    return joined or f"Student #{student.pk}"


@never_cache
@org_login_required
def school_fees(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    StudentModel = _get_model("erpSchools", "Student")
    PaymentModel = _get_model("erpSchools", "FeePayment") or _get_model("erpSchools", "StudentFeePayment")
    InvoiceModel = _get_model("erpSchools", "FeeInvoice") or _get_model("erpSchools", "StudentFeeInvoice")
    LedgerModel = _get_model("erpSchools", "FeeLedger") or _get_model("erpSchools", "StudentFeeLedger")

    students = []
    if StudentModel:
        stu_qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
        if _has_field(StudentModel, "is_active"):
            stu_qs = stu_qs.filter(is_active=True)
        for s in stu_qs[:300]:
            full_name = _student_name(s)
            parts = full_name.split(" ", 1)
            s.first_name = getattr(s, "first_name", None) or parts[0]
            s.last_name = getattr(s, "last_name", None) or (parts[1] if len(parts) > 1 else "")
            s.roll_no = getattr(s, "roll_no", None) or getattr(s, "sr_no", "") or ""
            students.append(s)

    fee_payments = []
    total_collected = Decimal("0")
    paid_student_ids = set()

    if PaymentModel:
        pay_qs = PaymentModel.objects.filter(**_org_filter_kwargs(PaymentModel, school)).order_by("-id")
        for p in pay_qs[:100]:
            amt = _parse_decimal(getattr(p, "amount", 0), Decimal("0"))
            status = str(getattr(p, "status", "paid") or "paid").lower()
            if status in {"paid", "completed", "success"}:
                total_collected += amt
                sid = getattr(p, "student_id", None)
                if sid:
                    paid_student_ids.add(str(sid))
            student = getattr(p, "student", None)
            if student and not getattr(student, "first_name", None):
                full_name = _student_name(student)
                parts = full_name.split(" ", 1)
                student.first_name = parts[0]
                student.last_name = parts[1] if len(parts) > 1 else ""
            fee_payments.append(p)

    total_due = Decimal("0")
    if InvoiceModel:
        inv_qs = InvoiceModel.objects.filter(**_org_filter_kwargs(InvoiceModel, school))
        for inv in inv_qs:
            total_due += _parse_decimal(getattr(inv, "amount", None) or getattr(inv, "total_amount", 0), Decimal("0"))
    elif LedgerModel:
        led_qs = LedgerModel.objects.filter(**_org_filter_kwargs(LedgerModel, school))
        for entry in led_qs:
            total_due += _parse_decimal(getattr(entry, "debit", 0), Decimal("0"))

    pending = max(Decimal("0"), total_due - total_collected)

    context = {
        "school": school,
        "students": students,
        "fee_payments": fee_payments,
        "total_collected": total_collected,
        "pending": pending,
        "paid_students": len(paid_student_ids),
    }
    return render(request, "erpSchoolMobile/school_fees.html", context)


def _student_ledger_summary(school: Organization, student_id: str):
    PaymentModel = _get_model("erpSchools", "FeePayment") or _get_model("erpSchools", "StudentFeePayment")
    InvoiceModel = _get_model("erpSchools", "FeeInvoice") or _get_model("erpSchools", "StudentFeeInvoice")
    LedgerModel = _get_model("erpSchools", "FeeLedger") or _get_model("erpSchools", "StudentFeeLedger")

    total_due = Decimal("0")
    total_paid = Decimal("0")
    entries = []

    if LedgerModel and _has_field(LedgerModel, "student"):
        led_qs = LedgerModel.objects.filter(
            student_id=student_id,
            **_org_filter_kwargs(LedgerModel, school),
        ).order_by("id")
        running = Decimal("0")
        for row in led_qs:
            debit = _parse_decimal(getattr(row, "debit", 0), Decimal("0"))
            credit = _parse_decimal(getattr(row, "credit", 0), Decimal("0"))
            running = running + debit - credit
            total_due += debit
            total_paid += credit
            dt = getattr(row, "date", None) or getattr(row, "created_at", None)
            entries.append({
                "description": getattr(row, "description", "") or getattr(row, "reason", "") or "Ledger Entry",
                "date": dt.strftime("%d %b %Y") if hasattr(dt, "strftime") else str(dt or "—"),
                "debit": str(debit),
                "credit": str(credit),
                "balance": str(running),
            })
        return total_due, total_paid, running, entries

    if InvoiceModel and _has_field(InvoiceModel, "student"):
        for inv in InvoiceModel.objects.filter(student_id=student_id, **_org_filter_kwargs(InvoiceModel, school)):
            amt = _parse_decimal(getattr(inv, "amount", None) or getattr(inv, "total_amount", 0), Decimal("0"))
            total_due += amt
            dt = getattr(inv, "created_at", None) or getattr(inv, "due_date", None)
            entries.append({
                "description": getattr(inv, "title", None) or "Fee Invoice",
                "date": dt.strftime("%d %b %Y") if hasattr(dt, "strftime") else "—",
                "debit": str(amt),
                "credit": "0",
                "balance": "0",
            })

    if PaymentModel and _has_field(PaymentModel, "student"):
        for pay in PaymentModel.objects.filter(student_id=student_id, **_org_filter_kwargs(PaymentModel, school)):
            amt = _parse_decimal(getattr(pay, "amount", 0), Decimal("0"))
            total_paid += amt
            dt = getattr(pay, "payment_date", None) or getattr(pay, "created_at", None)
            entries.append({
                "description": f"Fee Payment ({getattr(pay, 'method', 'cash') or 'cash'})",
                "date": dt.strftime("%d %b %Y") if hasattr(dt, "strftime") else "—",
                "debit": "0",
                "credit": str(amt),
                "balance": "0",
            })

    balance = total_due - total_paid
    running = Decimal("0")
    for e in entries:
        running = running + _parse_decimal(e["debit"]) - _parse_decimal(e["credit"])
        e["balance"] = str(running)
    return total_due, total_paid, balance, entries


@never_cache
@org_login_required
@require_GET
def api_fee_ledger_balance(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    student_id = (request.GET.get("student_id") or "").strip()
    if not student_id:
        return JsonResponse({"success": False, "message": "student_id required."}, status=400)
    total_due, total_paid, balance, _ = _student_ledger_summary(school, student_id)
    return JsonResponse({
        "success": True,
        "total_due": str(total_due),
        "total_paid": str(total_paid),
        "balance": str(balance),
    })


@never_cache
@org_login_required
@require_GET
def api_fee_ledger_history(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "data": []}, status=401)
    student_id = (request.GET.get("student_id") or "").strip()
    if not student_id:
        return JsonResponse({"success": False, "data": []}, status=400)
    _, _, _, entries = _student_ledger_summary(school, student_id)
    return JsonResponse({"success": True, "data": entries})


@never_cache
@org_login_required
@require_POST
def api_add_fee_payment(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    PaymentModel = _get_model("erpSchools", "FeePayment") or _get_model("erpSchools", "StudentFeePayment")
    if not PaymentModel:
        return JsonResponse({"success": False, "message": "FeePayment model not found."}, status=400)

    student_id = (request.POST.get("student") or "").strip()
    amount = _parse_decimal(request.POST.get("amount"), Decimal("0"))
    method = (request.POST.get("method") or "cash").strip().lower()
    if not student_id or amount <= 0:
        return JsonResponse({"success": False, "message": "Student और valid amount ज़रूरी हैं।"}, status=400)

    with transaction.atomic():
        payment = PaymentModel(**_org_filter_kwargs(PaymentModel, school))
        _set_if_field(payment, "student_id", student_id)
        _set_if_field(payment, "amount", amount)
        _set_if_field(payment, "method", method)
        _set_if_field(payment, "payment_method", method)
        _set_if_field(payment, "status", "paid")
        _set_if_field(payment, "payment_date", timezone.localdate())
        payment.save()

        LedgerModel = _get_model("erpSchools", "FeeLedger") or _get_model("erpSchools", "StudentFeeLedger")
        if LedgerModel and _has_field(LedgerModel, "student"):
            entry = LedgerModel(**_org_filter_kwargs(LedgerModel, school))
            _set_if_field(entry, "student_id", student_id)
            _set_if_field(entry, "description", f"Fee Payment ({method})")
            _set_if_field(entry, "debit", Decimal("0"))
            _set_if_field(entry, "credit", amount)
            _set_if_field(entry, "date", timezone.localdate())
            entry.save()

    return JsonResponse({"success": True, "id": str(payment.pk), "message": "Payment recorded successfully."})


@never_cache
@org_login_required
@require_POST
def api_generate_fee_invoices(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    StudentModel = _get_model("erpSchools", "Student")
    InvoiceModel = _get_model("erpSchools", "FeeInvoice") or _get_model("erpSchools", "StudentFeeInvoice")
    StructureModel = _get_model("erpSchools", "FeeStructure")

    structure_id = (request.POST.get("structure_id") or "").strip()
    structure = (
        StructureModel.objects.filter(pk=structure_id, **_org_filter_kwargs(StructureModel, school)).first()
        if StructureModel and structure_id
        else None
    )
    default_amount = _parse_decimal(
        getattr(structure, "amount", None) or getattr(structure, "total_amount", 0),
        Decimal("0"),
    )

    generated = 0
    if InvoiceModel and StudentModel:
        stu_qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
        if _has_field(StudentModel, "is_active"):
            stu_qs = stu_qs.filter(is_active=True)
        with transaction.atomic():
            for s in stu_qs[:500]:
                inv = InvoiceModel(**_org_filter_kwargs(InvoiceModel, school))
                _set_if_field(inv, "student", s)
                if structure:
                    _set_if_field(inv, "fee_structure", structure)
                    _set_if_field(inv, "structure", structure)
                _set_if_field(inv, "amount", default_amount)
                _set_if_field(inv, "total_amount", default_amount)
                _set_if_field(inv, "status", "pending")
                inv.save()
                generated += 1

    return JsonResponse({"success": True, "invoices_generated": generated})


@never_cache
@org_login_required
@require_POST
def api_fee_adjustment(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    LedgerModel = _get_model("erpSchools", "FeeLedger") or _get_model("erpSchools", "StudentFeeLedger")
    if not LedgerModel:
        return JsonResponse({"success": False, "message": "FeeLedger model not found."}, status=400)

    student_id = (request.POST.get("student_id") or "").strip()
    adj_type = (request.POST.get("adjustment_type") or "credit").strip().lower()
    amount = _parse_decimal(request.POST.get("amount"), Decimal("0"))
    reason = (request.POST.get("reason") or "Manual adjustment").strip()

    if not student_id or amount <= 0:
        return JsonResponse({"success": False, "message": "Student और valid amount ज़रूरी हैं।"}, status=400)

    entry = LedgerModel(**_org_filter_kwargs(LedgerModel, school))
    _set_if_field(entry, "student_id", student_id)
    _set_if_field(entry, "description", reason)
    _set_if_field(entry, "reason", reason)
    _set_if_field(entry, "debit", amount if adj_type == "debit" else Decimal("0"))
    _set_if_field(entry, "credit", amount if adj_type == "credit" else Decimal("0"))
    _set_if_field(entry, "date", timezone.localdate())
    entry.save()

    return JsonResponse({"success": True, "id": str(entry.pk), "message": "Adjustment applied successfully."})
