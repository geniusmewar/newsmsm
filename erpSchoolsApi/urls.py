from django.urls import path

from .views import (
    WalletSubscribePlanAPIView,
    WalletSummaryAPIView,
    WalletTransactionDeleteAPIView,
    WalletTransactionListCreateAPIView,
)

app_name = "erpSchoolsApi"

urlpatterns = [
    path("wallet/", WalletSummaryAPIView.as_view(), name="wallet-summary"),
    path("wallet/transactions/", WalletTransactionListCreateAPIView.as_view(), name="wallet-transactions"),
    path("wallet/transactions/delete/", WalletTransactionDeleteAPIView.as_view(), name="wallet-transaction-delete"),
    path("wallet/subscribe-plan/", WalletSubscribePlanAPIView.as_view(), name="wallet-subscribe-plan"),
]
