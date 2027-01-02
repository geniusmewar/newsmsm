from datetime import datetime

from django.apps import apps
from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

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


def _parse_time(value: str):
    if not value:
        return None
    raw = value.strip()
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p"):
        try:
            return datetime.strptime(raw, fmt).time()
        except ValueError:
            continue
    return None


def _parse_int(value, default: int = 0) -> int:
    if value is None or str(value).strip() == "":
        return default
    try:
        return int(str(value).strip())
    except ValueError:
        return default


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


def _student_name(student) -> str:
    for attr in ("full_name", "name"):
        val = getattr(student, attr, None)
        if val:
            return str(val)
    parts = [getattr(student, "first_name", "") or "", getattr(student, "last_name", "") or ""]
    joined = " ".join(p.strip() for p in parts if p).strip()
    return joined or f"Student #{student.pk}"


@never_cache
@org_login_required
def school_transportation(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    AreaModel = _get_model("erpSchools", "TransportArea") or _get_model("erpSchools", "TransportZone")
    TransportModel = _get_model("erpSchools", "Transport") or _get_model("erpSchools", "VehicleTransport")
    AssignmentModel = _get_model("erpSchools", "TransportAssignment") or _get_model("erpSchools", "StudentTransport")
    StudentModel = _get_model("erpSchools", "Student")

    areas = (
        list(AreaModel.objects.filter(**_org_filter_kwargs(AreaModel, school)).order_by("name"))
        if AreaModel
        else []
    )

    transports_qs = (
        TransportModel.objects.filter(**_org_filter_kwargs(TransportModel, school)).order_by("route_name", "id")
        if TransportModel
        else []
    )
    transports = list(transports_qs)

    assignment_counts = {}
    students_availing = 0
    if AssignmentModel:
        assign_qs = AssignmentModel.objects.filter(**_org_filter_kwargs(AssignmentModel, school))
        if _has_field(AssignmentModel, "is_active"):
            assign_qs = assign_qs.filter(is_active=True)
        for row in assign_qs:
            tid = str(getattr(row, "transport_id", "") or "")
            if tid:
                assignment_counts[tid] = assignment_counts.get(tid, 0) + 1
            students_availing += 1

    active_routes = 0
    for t in transports:
        t.student_count = assignment_counts.get(str(t.pk), 0)
        if getattr(t, "is_active", True):
            active_routes += 1

    students = []
    if StudentModel:
        stu_qs = StudentModel.objects.filter(**_org_filter_kwargs(StudentModel, school))
        if _has_field(StudentModel, "is_active"):
            stu_qs = stu_qs.filter(is_active=True)
        for s in stu_qs[:300]:
            student_name = _student_name(s)
            students.append({
                "id": str(s.pk),
                "name": student_name,
                "full_name": student_name,
            })

    context = {
        "school": school,
        "total_buses": len(transports),
        "students_availing": students_availing,
        "active_routes": active_routes,
        "areas": areas,
        "transports": transports,
        "students": students,
    }
    return render(request, "erpSchoolMobile/school_transportations.html", context)


@never_cache
@org_login_required
def school_gps_tracking(request):
    school = _get_active_school(request)
    if not school:
        messages.warning(request, "कृपया पहले Organization / School Login करें।")
        return redirect("erpSchoolMobile:login")

    TransportModel = _get_model("erpSchools", "Transport") or _get_model("erpSchools", "VehicleTransport")
    transports = (
        list(TransportModel.objects.filter(**_org_filter_kwargs(TransportModel, school)).order_by("route_name"))
        if TransportModel
        else []
    )
    return render(
        request,
        "erpSchoolMobile/school_transportations.html",
        {
            "school": school,
            "transports": transports,
            "total_buses": len(transports),
            "active_routes": sum(1 for t in transports if getattr(t, "is_active", True)),
            "gps_mode": True,
        },
    )


@never_cache
@org_login_required
def school_add_transport_area(request):
    school = _get_active_school(request)
    if not school:
        return JsonResponse({"success": False, "message": "Organization session missing."}, status=401)

    if request.method != "POST":
        return JsonResponse({"success": False, "message": "POST method required."}, status=405)

    form_type = (request.POST.get("form_type") or "area").strip().lower()

    AreaModel = _get_model("erpSchools", "TransportArea") or _get_model("erpSchools", "TransportZone")
    TransportModel = _get_model("erpSchools", "Transport") or _get_model("erpSchools", "VehicleTransport")
    StopModel = _get_model("erpSchools", "TransportStop") or _get_model("erpSchools", "RouteStop")
    AssignmentModel = _get_model("erpSchools", "TransportAssignment") or _get_model("erpSchools", "StudentTransport")

    if form_type == "area":
        if not AreaModel:
            return JsonResponse({"success": False, "message": "TransportArea model not found."}, status=400)
        name = (request.POST.get("name") or "").strip()
        if not name:
            return JsonResponse({"success": False, "message": "Area name ज़रूरी है।"}, status=400)

        with transaction.atomic():
            area = AreaModel(**_org_filter_kwargs(AreaModel, school))
            _set_if_field(area, "name", name)
            _set_if_field(area, "description", (request.POST.get("description") or "").strip())
            is_active = request.POST.get("is_active") in {"on", "true", "1", "yes"}
            _set_if_field(area, "is_active", is_active)
            area.save()

            route_name = (request.POST.get("route_name") or "").strip()
            vehicle_number = (request.POST.get("vehicle_number") or "").strip()
            if route_name and route_name != "__new__" and vehicle_number and TransportModel:
                transport = TransportModel(**_org_filter_kwargs(TransportModel, school))
                _set_if_field(transport, "route_name", route_name)
                _set_if_field(transport, "area", area)
                _set_if_field(transport, "vehicle_number", vehicle_number)
                _set_if_field(transport, "driver_name", (request.POST.get("driver_name") or "TBD").strip())
                _set_if_field(transport, "driver_phone", (request.POST.get("driver_phone") or "").strip())
                _set_if_field(transport, "capacity", max(1, _parse_int(request.POST.get("capacity"), 40)))
                _set_if_field(transport, "is_active", is_active)
                transport.save()

                if StopModel:
                    stop = StopModel(**_org_filter_kwargs(StopModel, school))
                    _set_if_field(stop, "transport", transport)
                    _set_if_field(stop, "stop_name", name)
                    _set_if_field(stop, "stop_order", _parse_int(request.POST.get("stop_order"), 0))
                    pickup = _parse_time(request.POST.get("pickup_time", ""))
                    drop = _parse_time(request.POST.get("drop_time", ""))
                    if pickup:
                        _set_if_field(stop, "pickup_time", pickup)
                    if drop:
                        _set_if_field(stop, "drop_time", drop)
                    stop.save()

        return JsonResponse({"success": True, "id": str(area.pk), "message": "Area added successfully."})

    if form_type in {"add_vehicle", "edit_vehicle"}:
        if not TransportModel:
            return JsonResponse({"success": False, "message": "Transport model not found."}, status=400)

        route_name = (request.POST.get("route_name") or "").strip()
        vehicle_number = (request.POST.get("vehicle_number") or "").strip()
        driver_name = (request.POST.get("driver_name") or "").strip()
        if not route_name or not vehicle_number or not driver_name:
            return JsonResponse(
                {"success": False, "message": "Route name, vehicle number और driver name ज़रूरी हैं।"},
                status=400,
            )

        if form_type == "edit_vehicle":
            tid = (request.POST.get("transport_id") or "").strip()
            transport = TransportModel.objects.filter(
                pk=tid, **_org_filter_kwargs(TransportModel, school)
            ).first()
            if not transport:
                return JsonResponse({"success": False, "message": "Vehicle not found."}, status=404)
        else:
            transport = TransportModel(**_org_filter_kwargs(TransportModel, school))

        area_id = (request.POST.get("area") or "").strip()
        _set_if_field(transport, "route_name", route_name)
        _set_if_field(transport, "area_id", area_id or None)
        _set_if_field(transport, "vehicle_number", vehicle_number)
        _set_if_field(transport, "driver_name", driver_name)
        _set_if_field(transport, "driver_phone", (request.POST.get("driver_phone") or "").strip())
        _set_if_field(transport, "capacity", max(1, _parse_int(request.POST.get("capacity"), 40)))
        _set_if_field(transport, "is_active", request.POST.get("is_active") in {"on", "true", "1", "yes"})
        transport.save()

        return JsonResponse({"success": True, "id": str(transport.pk), "message": "Vehicle saved successfully."})

    if form_type == "delete_vehicle":
        if not TransportModel:
            return JsonResponse({"success": False, "message": "Transport model not found."}, status=400)
        tid = (request.POST.get("transport_id") or "").strip()
        transport = TransportModel.objects.filter(
            pk=tid, **_org_filter_kwargs(TransportModel, school)
        ).first()
        if not transport:
            return JsonResponse({"success": False, "message": "Vehicle not found."}, status=404)
        transport.delete()
        return JsonResponse({"success": True, "message": "Vehicle deleted successfully."})

    if form_type == "route_stop":
        if not StopModel or not TransportModel:
            return JsonResponse({"success": False, "message": "Stop/Transport model not found."}, status=400)
        tid = (request.POST.get("transport") or "").strip()
        stop_name = (request.POST.get("stop_name") or "").strip()
        transport = TransportModel.objects.filter(
            pk=tid, **_org_filter_kwargs(TransportModel, school)
        ).first()
        if not transport or not stop_name:
            return JsonResponse({"success": False, "message": "Vehicle और Stop name ज़रूरी हैं।"}, status=400)

        stop = StopModel(**_org_filter_kwargs(StopModel, school))
        _set_if_field(stop, "transport", transport)
        _set_if_field(stop, "stop_name", stop_name)
        _set_if_field(stop, "stop_order", _parse_int(request.POST.get("stop_order"), 0))
        pickup = _parse_time(request.POST.get("pickup_time", ""))
        drop = _parse_time(request.POST.get("drop_time", ""))
        if pickup:
            _set_if_field(stop, "pickup_time", pickup)
        if drop:
            _set_if_field(stop, "drop_time", drop)
        stop.save()
        return JsonResponse({"success": True, "id": str(stop.pk), "message": "Route stop added successfully."})

    if form_type == "assign_student":
        if not AssignmentModel or not TransportModel:
            return JsonResponse({"success": False, "message": "Assignment model not found."}, status=400)
        student_id = (request.POST.get("student") or "").strip()
        tid = (request.POST.get("transport") or "").strip()
        transport = TransportModel.objects.filter(
            pk=tid, **_org_filter_kwargs(TransportModel, school)
        ).first()
        if not student_id or not transport:
            return JsonResponse({"success": False, "message": "Student और Vehicle ज़रूरी हैं।"}, status=400)

        assign = AssignmentModel(**_org_filter_kwargs(AssignmentModel, school))
        _set_if_field(assign, "student_id", student_id)
        _set_if_field(assign, "transport", transport)
        _set_if_field(assign, "pickup_stop", (request.POST.get("pickup_stop") or "").strip())
        _set_if_field(assign, "drop_stop", (request.POST.get("drop_stop") or "").strip())
        _set_if_field(assign, "is_active", True)
        assign.save()
        return JsonResponse({"success": True, "id": str(assign.pk), "message": "Student assigned successfully."})

    return JsonResponse({"success": False, "message": f"Unsupported form_type: {form_type}"}, status=400)
