from rest_framework import serializers


class WalletTransactionWriteSerializer(serializers.Serializer):
    type = serializers.ChoiceField(
        choices=("income", "expense", "credit", "debit", "Credit", "Debit")
    )
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value="0.01")
    description = serializers.CharField(max_length=255)
    category = serializers.CharField(required=False, allow_blank=True, default="General")
    date = serializers.DateField(required=False)


class WalletDeleteTransactionSerializer(serializers.Serializer):
    transaction_id = serializers.CharField()


class SubscribePlanSerializer(serializers.Serializer):
    plan_code = serializers.CharField(max_length=32)
    billing_cycle = serializers.ChoiceField(choices=("monthly", "yearly"), default="yearly")
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value="0.00")
    max_students = serializers.CharField(required=False, allow_blank=True, default="")
    razorpay_plan_id = serializers.CharField(required=False, allow_blank=True, default="")
