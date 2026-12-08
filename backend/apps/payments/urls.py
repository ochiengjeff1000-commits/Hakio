from django.conf import settings
from django.urls import path

from . import views as v

urlpatterns = [
    path("payments/providers/", v.ProvidersView.as_view()),
    path("payments/plans/", v.PlansView.as_view()),
    path("payments/subscriptions/", v.SubscriptionsView.as_view()),
    path("payments/orders/<uuid:pk>/pay/", v.OrderPayView.as_view()),
    path("payments/", v.MyPaymentsView.as_view()),
    path("payments/<uuid:pk>/", v.PaymentDetailView.as_view()),
    path("payments/<uuid:pk>/refund/", v.RefundRequestView.as_view()),
    path("payments/callbacks/mpesa/<str:token>/", v.MpesaCallbackView.as_view()),
    path("payments/webhooks/stripe/", v.StripeWebhookView.as_view()),
    path("staff/payments/", v.StaffPaymentsView.as_view()),
    path("staff/refunds/<uuid:pk>/decide/", v.StaffPaymentsView.as_view()),
]
if getattr(settings, "ENABLE_TEST_PAYMENT_WEBHOOK", False):  # only ever True in config/settings_test.py
    urlpatterns.append(path("payments/test-webhook/", v.TestWebhookView.as_view()))
