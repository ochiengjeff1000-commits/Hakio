from django.urls import path

from . import views as v

urlpatterns = [
    path("products/<uuid:pk>/events/", v.ProductEventsView.as_view()),
    path("products/<uuid:pk>/transfers/", v.ProductTransferView.as_view()),
    path("transfers/", v.TransferListView.as_view()),
    path("transfers/<uuid:pk>/<str:action>/", v.TransferActionView.as_view()),
    path("organizations/<uuid:org_id>/lifecycle-events/", v.OrgEventView.as_view()),
]
