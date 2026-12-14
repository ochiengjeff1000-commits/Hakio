from django.urls import path

from . import views as v

urlpatterns = [
    path("ai/status/", v.StatusView.as_view()),
    path("ai/listing-draft/", v.ListingDraftView.as_view()),
    path("ai/spec-suggestions/", v.SpecSuggestionsView.as_view()),
    path("ai/account-summary/", v.AccountSummaryView.as_view()),
    path("ai/search-parse/", v.SearchParseView.as_view()),
    path("ai/passport-explain/", v.PassportExplainView.as_view()),
    path("ai/support/", v.SupportView.as_view()),
    path("ai/staff/case-summary/", v.StaffCaseSummaryView.as_view()),
    path("ai/staff/evidence-check/", v.StaffEvidenceCheckView.as_view()),
    path("i18n/languages/", v.LanguagesView.as_view()),
    path("i18n/<str:lang>/", v.BundleView.as_view()),
]
