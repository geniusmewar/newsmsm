from datetime import date, datetime, timedelta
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

PLAN_TYPE_DISPLAY = {
    "student": "Student",
    "teacher": "Teacher / Staff",
    "guest": "Guest",
    "custom": "Custom",
}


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


def _parse_date(value: str):
    if not value:
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_decimal(value, default=Decimal("0")):
    if value is None or str(value).strip() == "":
        return default
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return default


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


def _student_display_name(student) -> str:
    for attr in ("full_name", "name"):
        val = getattr(student, attr, None)
        if val:
            return str(val)
    parts = [getattr(student, "first_name", "") or "", getattr(student, "last_name", "") or ""]
    joined = " ".join(p.strip() for p in parts if p).strip()
    return joined or f"Student #{student.pk}"


def _book_card_dict(book, open_issue_count: int = 0, overdue_count: int = 0) -> dict:
    total = int(getattr(book, "copies_total", None) or getattr(book, "total_copies", 1) or 1)
    available = getattr(book, "copies_available", None)
    if available is None:
        available = getattr(book, "available_copies", None)
    if available is None:
        available = max(0, total - open_issue_count)
    available = max(0, int(available))

    if overdue_count > 0:
        status = "overdue"
    elif available <= 0:
        status = "issued"
    elif getattr(book, "is_active", True) is False:
        status = "inactive"
    else:
        status = "available"

    return {
        "id": str(book.pk),
        "book_id": getattr(book, "book_id", "") or getattr(book, "code", "") or "",
        "title": getattr(book, "title", "") or "",
        "author": getattr(book, "author", "") or "",
        "isbn": getattr(book, "isbn", "") or "",
        "category": getattr(book, "category", "") or "",
        "publisher": getattr(book, "publisher", "") or "",
        "edition": getattr(book, "edition", "") or "",
        "shelf": getattr(book, "shelf", "") or getattr(book, "rack", "") or "",
        "copies_total": total,
        "copies_available": available,
        "description": getattr(book, "description", "") or "",
        "is_active": bool(getattr(book, "is_active", True)),
        "status": status,
    }


def _plan_card_dict(plan) -> dict:
    plan_type = str(getattr(plan, "plan_type", "student") or "student").lower()
    display = (
        plan.get_plan_type_display()
        if hasattr(plan, "get_plan_type_display")
        else PLAN_TYPE_DISPLAY.get(plan_type, plan_type.title())
    )
    return {
        "id": str(plan.pk),
        "name": getattr(plan, "name", "") or "",
        "plan_type": plan_type,
        "get_plan_type_display": display,
        "plan_type_display": display,
        "max_books": int(getattr(plan, "max_books", 2) or 2),
        "max_days": int(getattr(plan, "max_days", 14) or 14),
        "fine_per_day": str(getattr(plan, "fine_per_day", 0) or 0),
        "description": getattr(plan, "description", "") or "",
        "is_active": bool(getattr(plan, "is_active", True)),
    }


@never_cache
@org_login_required
def school_library(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    BookModel = _get_model("erpSchools", "LibraryBook") or _get_model("erpSchools", "Book")
    IssueModel = _get_model("erpSchools", "LibraryBookIssue") or _get_model("erpSchools", "BookIssue")
    PlanModel = _get_model("erpSchools", "LibraryMembershipPlan") or _get_model("erpSchools", "LibraryPlan")

    today = timezone.localdate()
    open_by_book = {}
    overdue_by_book = {}
    books_issued_count = 0
    overdue_count = 0

    if IssueModel:
        issues_qs = IssueModel.objects.filter(**_org_filter_kwargs(IssueModel, school))
        if _has_field(IssueModel, "returned_at"):
            open_issues = issues_qs.filter(returned_at__isnull=True)
        elif _has_field(IssueModel, "status"):
            open_issues = issues_qs.exclude(status="returned")
        else:
            open_issues = issues_qs

        for issue in open_issues:
            bid = str(getattr(issue, "book_id", "") or "")
            if bid:
                open_by_book[bid] = open_by_book.get(bid, 0) + 1
            books_issued_count += 1
            due_date = getattr(issue, "due_date", None)
            if due_date and due_date < today:
                overdue_count += 1
                if bid:
                    overdue_by_book[bid] = overdue_by_book.get(bid, 0) + 1

    books = []
    total_books = 0
    if BookModel:
        books_qs = BookModel.objects.filter(**_org_filter_kwargs(BookModel, school)).order_by("-id")
        for b in books_qs:
            bid = str(b.pk)
            card = _book_card_dict(
                b,
                open_issue_count=open_by_book.get(bid, 0),
                overdue_count=overdue_by_book.get(bid, 0),
            )
            books.append(card)
            total_books += card["copies_total"]

    plans = []
    if PlanModel:
        plans_qs = PlanModel.objects.filter(**_org_filter_kwargs(PlanModel, school)).order_by("name")
        plans = [_plan_card_dict(p) for p in plans_qs]

    context = {
        "school": school,
        "books": books,
        "plans": plans,
        "total_books": total_books,
        "books_issued": books_issued_count,
        "overdue": overdue_count,
    }
    return render(request, "erpSchoolMobile/school_library.html", context)


@never_cache
@org_login_required
@require_GET
def api_get_book(request, book_id):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    BookModel = _get_model("erpSchools", "LibraryBook") or _get_model("erpSchools", "Book")
    book = BookModel.objects.filter(pk=book_id, **_org_filter_kwargs(BookModel, school)).first() if BookModel else None
    if not book:
        return JsonResponse({"success": False, "message": "Book not found."}, status=404)
    return JsonResponse({"success": True, "book": _book_card_dict(book)})


@never_cache
@org_login_required
@require_POST
def api_save_book(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    BookModel = _get_model("erpSchools", "LibraryBook") or _get_model("erpSchools", "Book")
    if not BookModel:
        return JsonResponse({"success": False, "message": "LibraryBook model not found."}, status=400)

    pk = (request.POST.get("id") or "").strip()
    title = (request.POST.get("title") or "").strip()
    if not title:
        return JsonResponse({"success": False, "message": "Book title ज़रूरी है।"}, status=400)

    if pk:
        book = BookModel.objects.filter(pk=pk, **_org_filter_kwargs(BookModel, school)).first()
        if not book:
            return JsonResponse({"success": False, "message": "Book not found."}, status=404)
        is_create = False
    else:
        book = BookModel(**_org_filter_kwargs(BookModel, school))
        is_create = True

    copies_total = max(1, int(_parse_decimal(request.POST.get("copies_total"), Decimal("1"))))
    _set_if_field(book, "book_id", (request.POST.get("book_id") or "").strip())
    _set_if_field(book, "title", title)
    _set_if_field(book, "author", (request.POST.get("author") or "").strip())
    _set_if_field(book, "isbn", (request.POST.get("isbn") or "").strip())
    _set_if_field(book, "category", (request.POST.get("category") or "").strip())
    _set_if_field(book, "publisher", (request.POST.get("publisher") or "").strip())
    _set_if_field(book, "edition", (request.POST.get("edition") or "").strip())
    _set_if_field(book, "shelf", (request.POST.get("shelf") or "").strip())
    _set_if_field(book, "copies_total", copies_total)
    if is_create:
        _set_if_field(book, "copies_available", copies_total)
    _set_if_field(book, "description", (request.POST.get("description") or "").strip())
    if "is_active" in request.POST or is_create:
        active = request.POST.get("is_active") in {"on", "true", "1", "yes"} if "is_active" in request.POST else True
        _set_if_field(book, "is_active", active)

    book.save()
    return JsonResponse({"success": True, "id": str(book.pk), "message": "Book saved successfully."})


@never_cache
@org_login_required
@require_POST
def api_delete_book(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    BookModel = _get_model("erpSchools", "LibraryBook") or _get_model("erpSchools", "Book")
    pk = (request.POST.get("id") or "").strip()
    book = BookModel.objects.filter(pk=pk, **_org_filter_kwargs(BookModel, school)).first() if BookModel and pk else None
    if not book:
        return JsonResponse({"success": False, "message": "Book not found."}, status=404)
    book.delete()
    return JsonResponse({"success": True, "message": "Book deleted."})


@never_cache
@org_login_required
@require_GET
def api_get_students_for_library(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "students": []}, status=401)
    StudentModel = _get_model("erpSchools", "Student")
    if not StudentModel:
        return JsonResponse({"success": True, "students": []})
    qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
    if _has_field(StudentModel, "is_active"):
        qs = qs.filter(is_active=True)
    students = [{"id": str(s.pk), "name": _student_display_name(s)} for s in qs[:300]]
    return JsonResponse({"success": True, "students": students})


@never_cache
@org_login_required
@require_GET
def api_list_library_plans(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "plans": []}, status=401)
    PlanModel = _get_model("erpSchools", "LibraryMembershipPlan") or _get_model("erpSchools", "LibraryPlan")
    plans = [_plan_card_dict(p) for p in PlanModel.objects.filter(**_org_filter_kwargs(PlanModel, school))] if PlanModel else []
    return JsonResponse({"success": True, "plans": plans})


@never_cache
@org_login_required
@require_GET
def api_get_library_plan(request, plan_id):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Plan not found."}, status=404)
    PlanModel = _get_model("erpSchools", "LibraryMembershipPlan") or _get_model("erpSchools", "LibraryPlan")
    plan = PlanModel.objects.filter(pk=plan_id, **_org_filter_kwargs(PlanModel, school)).first() if PlanModel else None
    if not plan:
        return JsonResponse({"success": False, "message": "Plan not found."}, status=404)
    return JsonResponse({"success": True, "plan": _plan_card_dict(plan)})


@never_cache
@org_login_required
@require_POST
def api_save_library_plan(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    PlanModel = _get_model("erpSchools", "LibraryMembershipPlan") or _get_model("erpSchools", "LibraryPlan")
    if not PlanModel:
        return JsonResponse({"success": False, "message": "LibraryMembershipPlan model not found."}, status=400)

    pk = (request.POST.get("id") or "").strip()
    name = (request.POST.get("name") or "").strip()
    if not name:
        return JsonResponse({"success": False, "message": "Plan name ज़रूरी है।"}, status=400)

    if pk:
        plan = PlanModel.objects.filter(pk=pk, **_org_filter_kwargs(PlanModel, school)).first()
        if not plan:
            return JsonResponse({"success": False, "message": "Plan not found."}, status=404)
    else:
        plan = PlanModel(**_org_filter_kwargs(PlanModel, school))

    _set_if_field(plan, "name", name)
    _set_if_field(plan, "plan_type", (request.POST.get("plan_type") or "student").strip().lower())
    _set_if_field(plan, "max_books", max(1, int(_parse_decimal(request.POST.get("max_books"), Decimal("2")))))
    _set_if_field(plan, "max_days", max(1, int(_parse_decimal(request.POST.get("max_days"), Decimal("14")))))
    _set_if_field(plan, "fine_per_day", _parse_decimal(request.POST.get("fine_per_day"), Decimal("0")))
    _set_if_field(plan, "description", (request.POST.get("description") or "").strip())
    if "is_active" in request.POST or not pk:
        active = request.POST.get("is_active") in {"on", "true", "1", "yes"} if "is_active" in request.POST else True
        _set_if_field(plan, "is_active", active)

    plan.save()
    return JsonResponse({"success": True, "id": str(plan.pk), "message": "Plan saved successfully."})


@never_cache
@org_login_required
@require_POST
def api_delete_library_plan(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    PlanModel = _get_model("erpSchools", "LibraryMembershipPlan") or _get_model("erpSchools", "LibraryPlan")
    pk = (request.POST.get("id") or "").strip()
    plan = PlanModel.objects.filter(pk=pk, **_org_filter_kwargs(PlanModel, school)).first() if PlanModel and pk else None
    if not plan:
        return JsonResponse({"success": False, "message": "Plan not found."}, status=404)
    plan.delete()
    return JsonResponse({"success": True, "message": "Plan deleted."})


@never_cache
@org_login_required
@require_POST
def api_issue_book(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    BookModel = _get_model("erpSchools", "LibraryBook") or _get_model("erpSchools", "Book")
    IssueModel = _get_model("erpSchools", "LibraryBookIssue") or _get_model("erpSchools", "BookIssue")
    if not BookModel or not IssueModel:
        return JsonResponse({"success": False, "message": "Library models not found."}, status=400)

    book_id = (request.POST.get("book_id") or "").strip()
    student_id = (request.POST.get("student_id") or "").strip()
    borrower_name = (request.POST.get("borrower_name") or "").strip()
    plan_id = (request.POST.get("plan_id") or "").strip()
    remarks = (request.POST.get("remarks") or "").strip()
    due_date = _parse_date(request.POST.get("due_date", "")) or (date.today() + timedelta(days=14))

    with transaction.atomic():
        book = BookModel.objects.select_for_update().filter(
            pk=book_id, **_org_filter_kwargs(BookModel, school)
        ).first()
        if not book:
            return JsonResponse({"success": False, "message": "Book not found."}, status=404)

        avail = getattr(book, "copies_available", None)
        if avail is not None and int(avail) <= 0:
            return JsonResponse({"success": False, "message": "No copies available."}, status=400)

        issue = IssueModel(**_org_filter_kwargs(IssueModel, school))
        _set_if_field(issue, "book", book)
        if student_id:
            _set_if_field(issue, "student_id", student_id)
        if borrower_name:
            _set_if_field(issue, "borrower_name", borrower_name)
        if plan_id:
            _set_if_field(issue, "plan_id", plan_id)
        _set_if_field(issue, "issue_date", date.today())
        _set_if_field(issue, "due_date", due_date)
        _set_if_field(issue, "status", "issued")
        _set_if_field(issue, "remarks", remarks)
        issue.save()

        if avail is not None:
            book.copies_available = max(0, int(avail) - 1)
            book.save(update_fields=["copies_available"])

    return JsonResponse({"success": True, "id": str(issue.pk), "message": "Book issued successfully."})


@never_cache
@org_login_required
@require_GET
def api_get_book_issues(request, book_id):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "issues": []}, status=401)
    BookModel = _get_model("erpSchools", "LibraryBook") or _get_model("erpSchools", "Book")
    IssueModel = _get_model("erpSchools", "LibraryBookIssue") or _get_model("erpSchools", "BookIssue")
    book = BookModel.objects.filter(pk=book_id, **_org_filter_kwargs(BookModel, school)).first() if BookModel else None
    if not book or not IssueModel:
        return JsonResponse({"success": False, "issues": []})

    today = timezone.localdate()
    issues_payload = []
    for i in IssueModel.objects.filter(book=book).order_by("-id")[:50]:
        student = getattr(i, "student", None)
        borrower = _student_display_name(student) if student else (getattr(i, "borrower_name", "") or "Borrower")
        returned_at = getattr(i, "returned_at", None)
        due_date = getattr(i, "due_date", None)
        status = "returned" if returned_at else ("overdue" if (due_date and due_date < today) else (getattr(i, "status", "issued") or "issued"))
        issue_date = getattr(i, "issue_date", None)
        issues_payload.append({
            "id": str(i.pk),
            "borrower": borrower,
            "issue_date": issue_date.isoformat() if issue_date else "—",
            "due_date": due_date.isoformat() if due_date else "—",
            "status": status,
        })
    return JsonResponse({"success": True, "title": getattr(book, "title", "Book"), "issues": issues_payload})


@never_cache
@org_login_required
@require_POST
def api_return_book(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)
    IssueModel = _get_model("erpSchools", "LibraryBookIssue") or _get_model("erpSchools", "BookIssue")
    if not IssueModel:
        return JsonResponse({"success": False, "message": "LibraryBookIssue model not found."}, status=400)

    issue_id = (request.POST.get("issue_id") or "").strip()
    with transaction.atomic():
        issue = IssueModel.objects.select_for_update().filter(
            pk=issue_id, **_org_filter_kwargs(IssueModel, school)
        ).first()
        if not issue:
            return JsonResponse({"success": False, "message": "Issue record not found."}, status=404)

        _set_if_field(issue, "returned_at", timezone.now())
        _set_if_field(issue, "status", "returned")
        issue.save()

        book = getattr(issue, "book", None)
        if book is not None and hasattr(book, "copies_available"):
            total = int(getattr(book, "copies_total", None) or getattr(book, "total_copies", 999999) or 999999)
            book.copies_available = min(total, int(book.copies_available or 0) + 1)
            book.save(update_fields=["copies_available"])

    return JsonResponse({"success": True, "message": "Book returned successfully."})
