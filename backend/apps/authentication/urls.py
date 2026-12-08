from django.urls import path

from . import views

urlpatterns = [
    path("auth/register/individual/", views.RegisterIndividualView.as_view()),
    path("auth/register/business/", views.RegisterBusinessView.as_view()),
    path("auth/verify-email/", views.VerifyEmailView.as_view()),
    path("auth/resend-otp/", views.ResendOTPView.as_view()),
    path("auth/login/", views.LoginView.as_view()),
    path("auth/logout/", views.LogoutView.as_view()),
    path("auth/refresh/", views.RefreshView.as_view()),
    path("auth/password-reset/request/", views.PasswordResetRequestView.as_view()),
    path("auth/password-reset/verify/", views.PasswordResetVerifyView.as_view()),
    path("auth/password-reset/confirm/", views.PasswordResetConfirmView.as_view()),
    path("auth/recover/request/", views.RecoverRequestView.as_view()),
    path("auth/recover/confirm/", views.RecoverConfirmView.as_view()),
    path("auth/sessions/", views.SessionListView.as_view()),
    path("auth/sessions/revoke-others/", views.SessionRevokeOthersView.as_view()),
    path("auth/sessions/<uuid:session_id>/", views.SessionRevokeView.as_view()),
]
