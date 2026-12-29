from django.shortcuts import render


def home(request):
    return render(request, "coreApp/base.html")


def about(request):
    return render(request, "coreApp/about.html")


def products(request):
    return render(request, "coreApp/products.html")


def teams(request):
    return render(request, "coreApp/teams.html")


def contact(request):
    return render(request, "coreApp/contact.html")


def services(request):
    return render(request, "coreApp/services.html")


def terms(request):
    return render(request, "coreApp/terms.html")


def privacy(request):
    return render(request, "coreApp/privacy.html")


def refund_policy_view(request):
    return render(request, "coreApp/refund_policy.html")


def shipping_policy_view(request):
    return render(request, "coreApp/shipping_policy.html")


def organization_registration(request):
    return render(request, "coreApp/organization_registration.html")


def start(request):
    """ERP landing page. When `?service=<key>` is given, the matching
    module card is highlighted and scrolled into view via server-rendered
    HTML, not inline JS, so the page works without JavaScript.
    """
    service = (request.GET.get("service") or "").strip().lower()
    context = {
        "service": service,
        "highlighted_module": {
            "web": "web-development",
            "school": "school-management",
            "hospital": "hospital-management",
            "hotel": "hotel-management",
            "hostel": "hostel-management",
        }.get(service, ""),
        "preselect_service": service
        if service in {"web", "mobile", "desktop", "subscription", "design3d", "graphic", "erp"}
        else "",
    }
    return render(request, "coreApp/start.html", context)
