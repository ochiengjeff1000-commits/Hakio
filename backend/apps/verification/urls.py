from django.urls import path

from . import views

urlpatterns = [path("verification/status/", views.VerificationStatusView.as_view())]
