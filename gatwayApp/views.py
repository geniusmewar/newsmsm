import json
from django.shortcuts import render, redirect
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET, require_POST
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout, get_user_model
from django.contrib import messages
from django.conf import settings
from organizationApp.models import Organization, OrganizationMembership
from .models import PaymentOrder
from decimal import Decimal, InvalidOperation

import json
import uuid
import razorpay




def school_login(request):
    schools = Organization.objects.filter(is_active=True).order_by('name')

    if request.method == 'POST':
        email_or_username = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        school_id = request.POST.get('school_id', '')
        next_url = request.POST.get('next', '')

        if not email_or_username or not password or not school_id:
            messages.error(request, 'Please enter email/username, password and select a school.')
            return render(request, 'gatwayApp/school_login.html', {
                'schools': schools,
                'next': next_url,
            })

        user = None
        User = get_user_model()
        if '@' in email_or_username:
            user_obj = User.objects.filter(email=email_or_username).first()
            if user_obj:
                user = authenticate(request, username=user_obj.username, password=password)
        if user is None:
            user = authenticate(request, username=email_or_username, password=password)

        if user is None:
            messages.error(request, 'Invalid email/username or password.')
            return render(request, 'gatwayApp/school_login.html', {
                'schools': schools,
                'next': next_url,
            })

        if not user.is_active:
            messages.error(request, 'Your account is inactive.')
            return render(request, 'gatwayApp/school_login.html', {
                'schools': schools,
                'next': next_url,
            })

        # Allow active members/staff/admins/owners of the selected school
        allowed_roles = [
            OrganizationMembership.Role.OWNER,
            OrganizationMembership.Role.ADMIN,
            OrganizationMembership.Role.MANAGER,
            OrganizationMembership.Role.MEMBER,
        ]
        membership = OrganizationMembership.objects.filter(
            user=user,
            organization_id=school_id,
            role__in=allowed_roles,
            is_active=True,
            organization__is_active=True,
        ).first()

        if not membership:
            messages.error(request, 'You do not have access to this school.')
            return render(request, 'gatwayApp/school_login.html', {
                'schools': schools,
                'next': next_url,
            })

        auth_login(request, user)
        request.session['school_id'] = str(membership.organization_id)

        if next_url:
            return redirect(next_url)
        return redirect('erpSchools:school_dashboard')

    return render(request, 'gatwayApp/school_login.html', {'schools': schools})


def getway_dashboard(request):
    return render(request, 'gatwayApp/getway_dashboard.html')


def get_razorpay_client():
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


@require_POST
def create_razorpay_order(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    customer_name = (data.get("customer_name") or "").strip()
    email = (data.get("email") or "").strip()
    mobile_number = (data.get("mobile_number") or "").strip()
    order_name = (data.get("order_name") or "").strip()
    order_number = (data.get("order_number") or "").strip() or f"ORD-{uuid.uuid4().hex[:8].upper()}"

    try:
        amount = Decimal(str(data.get("amount", "0")))
    except (InvalidOperation, ValueError):
        return JsonResponse({"error": "Invalid amount."}, status=400)

    if not all([customer_name, email, mobile_number, order_name]) or amount <= 0:
        return JsonResponse({"error": "All fields and a valid amount are required."}, status=400)

    amount_paise = int(amount * 100)
    client = get_razorpay_client()

    try:
        rzp_order = client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": order_number[:40],
                "notes": {
                    "order_name": order_name,
                    "customer_name": customer_name,
                    "mobile_number": mobile_number,
                    "email": email,
                },
            }
        )
    except Exception as exc:
        return JsonResponse({"error": f"Razorpay order creation failed: {exc}"}, status=502)

    payment_order = PaymentOrder.objects.create(
        order_number=order_number,
        order_name=order_name,
        customer_name=customer_name,
        email=email,
        mobile_number=mobile_number,
        amount=amount,
        currency="INR",
        razorpay_order_id=rzp_order["id"],
        status=PaymentOrder.Status.CREATED,
    )

    return JsonResponse(
        {
            "razorpay_key_id": settings.RAZORPAY_KEY_ID,
            "razorpay_order_id": payment_order.razorpay_order_id,
            "amount_paise": amount_paise,
            "currency": payment_order.currency,
            "order_number": payment_order.order_number,
            "order_name": payment_order.order_name,
            "customer_name": payment_order.customer_name,
            "email": payment_order.email,
            "mobile_number": payment_order.mobile_number,
        }
    )

def getway_checkout(request):
    context = {
        "razorpay_key_id": settings.RAZORPAY_KEY_ID,
        "default_order_number": f"ORD-{uuid.uuid4().hex[:8].upper()}",
    }
    return render(request, "gatwayApp/getway_checkout.html", context)

@require_POST
def verify_razorpay_payment(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    rzp_order_id = data.get("razorpay_order_id", "")
    rzp_payment_id = data.get("razorpay_payment_id", "")
    rzp_signature = data.get("razorpay_signature", "")

    payment_order = PaymentOrder.objects.filter(razorpay_order_id=rzp_order_id).first()
    if not payment_order:
        return JsonResponse({"error": "Order not found."}, status=404)

    client = get_razorpay_client()
    try:
        client.utility.verify_payment_signature(
            {
                "razorpay_order_id": rzp_order_id,
                "razorpay_payment_id": rzp_payment_id,
                "razorpay_signature": rzp_signature,
            }
        )
        payment_order.razorpay_payment_id = rzp_payment_id
        payment_order.razorpay_signature = rzp_signature
        payment_order.status = PaymentOrder.Status.PAID
        payment_order.save(update_fields=["razorpay_payment_id", "razorpay_signature", "status", "updated_at"])
        return JsonResponse(
            {
                "status": "success",
                "message": "Payment verified successfully.",
                "order_number": payment_order.order_number,
                "payment_id": rzp_payment_id,
            }
        )
    except razorpay.errors.SignatureVerificationError:
        payment_order.status = PaymentOrder.Status.FAILED
        payment_order.save(update_fields=["status", "updated_at"])
        return JsonResponse({"status": "failed", "error": "Signature verification failed."}, status=400)

