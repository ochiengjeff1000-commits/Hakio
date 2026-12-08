from django.urls import path

from . import views as v

urlpatterns = [
    path("products/<uuid:pk>/reports/", v.ProductReportsView.as_view()),
    path("reports/", v.MyReportsView.as_view()),
    path("reports/<uuid:pk>/evidence/", v.ReportEvidenceView.as_view()),
    path("reports/<uuid:pk>/evidence/<uuid:evidence_id>/file/", v.ReportEvidenceFileView.as_view()),
    path("reports/<uuid:pk>/<str:action>/", v.ReportActionView.as_view()),
    path("passport/<str:hakio_id>/flag/", v.FlagView.as_view()),
    path("conflicts/", v.MyConflictsView.as_view()),
    path("conflicts/<uuid:pk>/evidence/", v.ConflictEvidenceView.as_view()),
    path("staff/reports/", v.StaffReportsView.as_view()),
    path("staff/reports/<uuid:pk>/review/", v.StaffReportReviewView.as_view()),
    path("staff/appeals/", v.StaffAppealsView.as_view()),
    path("staff/appeals/<uuid:pk>/review/", v.StaffAppealsView.as_view()),
    path("staff/conflicts/", v.StaffConflictsView.as_view()),
    path("staff/conflicts/<uuid:pk>/resolve/", v.StaffConflictsView.as_view()),
    path("staff/cases/", v.StaffCasesView.as_view()),
    path("staff/products/<str:hakio_id>/cases/", v.StaffCasesView.as_view()),
    path("staff/cases/<uuid:pk>/close/", v.StaffCaseCloseView.as_view()),
    path("staff/flags/<uuid:pk>/dismiss/", v.StaffFlagDismissView.as_view()),
]
