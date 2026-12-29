import uuid
from django.db import models


class PaymentOrder(models.Model):
    class Status(models.TextChoices):
        CREATED = "created", "Created"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_number = models.CharField(max_length=50, unique=True, db_index=True)
    order_name = models.CharField(max_length=200)
    customer_name = models.CharField(max_length=150)
    email = models.EmailField(max_length=254)
    mobile_number = models.CharField(max_length=15)

    amount = models.DecimalField(max_digits=10, decimal_places=2)  # INR में
    currency = models.CharField(max_length=10, default="INR")

    razorpay_order_id = models.CharField(max_length=100, unique=True, blank=True, null=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_signature = models.CharField(max_length=255, blank=True, null=True)

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.CREATED, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "gatway_payment_orders"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.order_number} - {self.customer_name} (₹{self.amount}) [{self.status}]"
