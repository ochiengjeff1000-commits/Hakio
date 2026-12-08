from django.urls import path

from . import views

urlpatterns = [
    path("meta/options/", views.MetaOptionsView.as_view()),
    path("account/me/", views.MeView.as_view()),
    path("account/profile/", views.ProfileView.as_view()),
    path("account/password/change/", views.PasswordChangeView.as_view()),
    path("account/email-change/", views.EmailChangeRequestView.as_view()),
    path("account/email-change/confirm/", views.EmailChangeConfirmView.as_view()),
    path("account/deactivate/", views.DeactivateView.as_view()),
    path("account/security-activity/", views.SecurityActivityView.as_view()),
    path("account/notification-preferences/", views.NotificationPreferenceView.as_view()),
    path("account/consents/", views.ConsentListView.as_view()),
    path("account/privacy-requests/", views.PrivacyRequestView.as_view()),
    path("admin/users/", views.AdminUserListView.as_view()),
    path("admin/users/<uuid:user_id>/status/", views.AdminUserStatusView.as_view()),
]
