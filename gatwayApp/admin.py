from django.contrib import admin
from .models import PaymentOrder


@admin.register(PaymentOrder)
class PaymentOrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_number",
        "order_name",
        "customer_name",
        "mobile_number",
        "email",
        "amount",
        "status",
        "razorpay_payment_id",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "order_number",
        "order_name",
        "customer_name",
        "mobile_number",
        "email",
        "razorpay_order_id",
        "razorpay_payment_id",
    )
    readonly_fields = (
        "id",
        "razorpay_order_id",
        "razorpay_payment_id",
        "razorpay_signature",
        "created_at",
        "updated_at",
    )
