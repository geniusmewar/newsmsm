from django.shortcuts import render, redirect
from django.views.decorators.csrf import csrf_exempt

def home(request):
    return render(request, 'base.html')

def about(request):
    return render(request, 'about.html')

def products(request):
    return render(request, 'products.html')

def teams(request):
    return render(request, 'teams.html')

def contact(request):
    return render(request, 'contact.html')

def services(request):
    return render(request, 'services.html')

def terms(request):
    return render(request, 'terms.html')

def privacy(request):
    return render(request, 'privacy.html')

def refund_policy_view(request):
    return render(request, 'refund_policy.html')

def shipping_policy_view(request):
    return render(request, 'shipping_policy.html')

def organization_registration(request):
    return render(request, 'organization_registration.html')

def start(request):
    """ERP landing page. When `?service=<key>` is given, the matching
    module card is highlighted and scrolled into view via server-rendered
    HTML, not inline JS, so the page works without JavaScript.
    """
    service = (request.GET.get('service') or '').strip().lower()
    context = {
        'service': service,
        # Map known service keys to the module slugs the template uses, so
        # adding a new service is a one-line change in the view.
        'highlighted_module': {
            'web':    'web-development',
            'school': 'school-management',
            'hospital': 'hospital-management',
            'hotel': 'hotel-management',
            'hostel':  'hostel-management',
        }.get(service, ''),
        # Preselect the right option in the Get Started modal.
        'preselect_service': service if service in {'web', 'mobile', 'desktop', 'subscription', 'design3d', 'graphic', 'erp'} else '',
    }
    return render(request, 'start.html', context)


