from decimal import Decimal, InvalidOperation

from django.apps import apps
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsOrgMember, IsOrgStaffOrAdmin
from .serializers import (
    SubscribePlanSerializer,
    WalletDeleteTransactionSerializer,
    WalletTransactionWriteSerializer,
)


def _get_model(app_label: str, model_name: str):
    try:
        return apps.get_model(app_label, model_name)
    except LookupError:
        return None


def _has_field(model, field_name: str) -> bool:
    if model is None:
        return False
    return any(getattr(f, "name", None) == field_name for f in model._meta.get_fields())


def _org_filter(model, school) -> dict:
    if model is None or school is None:
        return {}
    if _has_field(model, "organization"):
        return {"organization": school}
    if _has_field(model, "school"):
        return {"school": school}
    return {}


def _parse_decimal(value, default=Decimal("0.00")) -> Decimal:
    if value is None or str(value).strip() == "":
        return default
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return default


def _set_if_field(obj, field_name: str, value):
    if _has_field(type(obj), field_name):
        setattr(obj, field_name, value)


def _resolve_wallet_models():
    WalletModel = (
        _get_model("erpSchools", "SchoolWallet")
        or _get_model("organizationApp", "OrganizationWallet")
        or _get_model("organizationApp", "Wallet")
    )
    TxnModel = (
        _get_model("erpSchools", "WalletTransaction")
        or _get_model("organizationApp", "WalletTransaction")
    )
    SubModel = (
        _get_model("erpSchools", "SchoolSubscription")
        or _get_model("organizationApp", "OrganizationSubscription")
        or _get_model("organizationApp", "Subscription")
    )
    return WalletModel, TxnModel, SubModel


def _normalize_txn_type(raw_type: str) -> str:
    val = (raw_type or "").strip().lower()
    if val in {"income", "credit", "cr"}:
        return "income"
    return "expense"


class WalletSummaryAPIView(APIView):
    permission_classes = [IsOrgMember]

    def get(self, request):
        school = request.organization
        WalletModel, TxnModel, _ = _resolve_wallet_models()

        total_income = Decimal("0.00")
        total_expense = Decimal("0.00")
        wallet_balance = None

        if WalletModel:
            wallet = WalletModel.objects.filter(**_org_filter(WalletModel, school)).first()
            if wallet is not None:
                for field in ("balance", "current_balance", "available_balance"):
                    if _has_field(WalletModel, field):
                        wallet_balance = _parse_decimal(getattr(wallet, field, 0))
                        break

        if TxnModel:
            qs = TxnModel.objects.filter(**_org_filter(TxnModel, school))
            for row in qs:
                amt = _parse_decimal(getattr(row, "amount", 0))
                t_type = _normalize_txn_type(
                    getattr(row, "type", "") or getattr(row, "txn_type", "")
                )
                if t_type == "income":
                    total_income += amt
                else:
                    total_expense += amt

        balance = wallet_balance if wallet_balance is not None else (total_income - total_expense)
        return Response(
            {
                "success": True,
                "organization_id": str(school.id),
                "total_balance": f"{balance:.2f}",
                "total_income": f"{total_income:.2f}",
                "total_expense": f"{total_expense:.2f}",
            }
        )


class WalletTransactionListCreateAPIView(APIView):
    permission_classes = [IsOrgStaffOrAdmin]

    def get(self, request):
        school = request.organization
        _, TxnModel, _ = _resolve_wallet_models()
        if not TxnModel:
            return Response({"success": True, "transactions": []})

        qs = TxnModel.objects.filter(**_org_filter(TxnModel, school)).order_by("-id")[:200]
        rows = []
        for row in qs:
            txn_date = getattr(row, "date", None) or getattr(row, "created_at", None)
            if hasattr(txn_date, "date"):
                txn_date = txn_date.date()
            rows.append(
                {
                    "id": str(row.pk),
                    "date": str(txn_date or ""),
                    "description": getattr(row, "description", "") or getattr(row, "remarks", "") or "",
                    "category": getattr(row, "category", "") or "General",
                    "type": _normalize_txn_type(
                        getattr(row, "type", "") or getattr(row, "txn_type", "")
                    ),
                    "amount": f"{_parse_decimal(getattr(row, 'amount', 0)):.2f}",
                }
            )
        return Response({"success": True, "transactions": rows})

    def post(self, request):
        serializer = WalletTransactionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        school = request.organization

        WalletModel, TxnModel, _ = _resolve_wallet_models()
        if not TxnModel:
            return Response(
                {"success": False, "message": "WalletTransaction model not found."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = serializer.validated_data
        txn_type = _normalize_txn_type(data["type"])
        amount = data["amount"]
        txn_date = data.get("date") or timezone.localdate()

        with transaction.atomic():
            txn = TxnModel(**_org_filter(TxnModel, school))
            _set_if_field(txn, "type", txn_type)
            _set_if_field(txn, "txn_type", txn_type)
            _set_if_field(txn, "amount", amount)
            _set_if_field(txn, "description", data["description"])
            _set_if_field(txn, "category", data.get("category") or "General")
            _set_if_field(txn, "date", txn_date)
            if _has_field(TxnModel, "created_by"):
                txn.created_by = request.user
            txn.save()

            if WalletModel:
                wallet = WalletModel.objects.filter(**_org_filter(WalletModel, school)).first()
                if wallet:
                    delta = amount if txn_type == "income" else -amount
                    for field in ("balance", "current_balance", "available_balance"):
                        if _has_field(WalletModel, field):
                            current = _parse_decimal(getattr(wallet, field, 0))
                            setattr(wallet, field, current + delta)
                            wallet.save(update_fields=[field])
                            break

        return Response({"success": True, "id": str(txn.pk)}, status=status.HTTP_201_CREATED)


class WalletTransactionDeleteAPIView(APIView):
    permission_classes = [IsOrgStaffOrAdmin]

    def post(self, request):
        serializer = WalletDeleteTransactionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        school = request.organization

        WalletModel, TxnModel, _ = _resolve_wallet_models()
        if not TxnModel:
            return Response(
                {"success": False, "message": "WalletTransaction model not found."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            txn = TxnModel.objects.filter(
                pk=serializer.validated_data["transaction_id"],
                **_org_filter(TxnModel, school),
            ).first()
            if not txn:
                return Response(
                    {"success": False, "message": "Transaction not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            amount = _parse_decimal(getattr(txn, "amount", 0))
            txn_type = _normalize_txn_type(
                getattr(txn, "type", "") or getattr(txn, "txn_type", "")
            )
            txn.delete()

            if WalletModel:
                wallet = WalletModel.objects.filter(**_org_filter(WalletModel, school)).first()
                if wallet:
                    revert_delta = -amount if txn_type == "income" else amount
                    for field in ("balance", "current_balance", "available_balance"):
                        if _has_field(WalletModel, field):
                            current = _parse_decimal(getattr(wallet, field, 0))
                            setattr(wallet, field, current + revert_delta)
                            wallet.save(update_fields=[field])
                            break

        return Response({"success": True, "message": "Transaction deleted."})


class WalletSubscribePlanAPIView(APIView):
    permission_classes = [IsOrgStaffOrAdmin]

    def post(self, request):
        serializer = SubscribePlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        school = request.organization
        data = serializer.validated_data

        _, _, SubModel = _resolve_wallet_models()
        plan_code = data["plan_code"].strip().upper()
        billing_cycle = data["billing_cycle"]
        amount = data["amount"]

        record_id = None
        if SubModel:
            with transaction.atomic():
                sub = (
                    SubModel.objects.filter(**_org_filter(SubModel, school))
                    .order_by("-id")
                    .first()
                )
                if not sub:
                    sub = SubModel(**_org_filter(SubModel, school))
                _set_if_field(sub, "plan_type_code", plan_code)
                _set_if_field(sub, "plan_code", plan_code)
                _set_if_field(sub, "name", plan_code)
                _set_if_field(sub, "billing_cycle", billing_cycle)
                _set_if_field(sub, "amount", amount)
                _set_if_field(sub, "status", "active")
                _set_if_field(sub, "is_active", True)
                _set_if_field(sub, "razorpay_plan_id", data.get("razorpay_plan_id", ""))
                sub.save()
                record_id = str(sub.pk)

        request.session["active_plan_code"] = plan_code
        return Response(
            {
                "success": True,
                "id": record_id,
                "plan_code": plan_code,
                "billing_cycle": billing_cycle,
                "amount": f"{amount:.2f}",
                "message": f"{plan_code} plan activated.",
            }
        )
