from django.urls import path

from . import views as v

urlpatterns = [
    path("products/", v.ProductListCreateView.as_view()),
    path("products/<uuid:pk>/", v.ProductDetailView.as_view()),
    path("products/<uuid:pk>/evidence/", v.EvidenceView.as_view()),
    path("products/<uuid:pk>/evidence/<uuid:evidence_id>/file/", v.EvidenceFileView.as_view()),
    path("passport/<str:hakio_id>/", v.PassportView.as_view()),
    path("passport/<str:hakio_id>/qr.svg", v.PassportQRView.as_view()),
    path("staff/products/lookup/", v.StaffProductLookupView.as_view()),
    path("staff/products/<str:hakio_id>/identity/", v.StaffIdentityView.as_view()),
    path("staff/products/<str:hakio_id>/authenticity/", v.StaffAuthenticityView.as_view()),
    path("staff/products/<str:hakio_id>/ownership/", v.StaffOwnershipVerifyView.as_view()),
    path("staff/evidence/", v.StaffEvidenceView.as_view()),
    path("staff/evidence/<uuid:evidence_id>/review/", v.StaffEvidenceView.as_view()),
]
