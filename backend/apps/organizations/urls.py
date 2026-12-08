from django.urls import path

from . import views

urlpatterns = [
    path("organizations/", views.OrganizationListView.as_view()),
    path("organizations/invitations/", views.MyInvitationsView.as_view()),
    path("organizations/invitations/<uuid:member_id>/respond/", views.InvitationRespondView.as_view()),
    path("organizations/<uuid:org_id>/", views.OrganizationDetailView.as_view()),
    path("organizations/<uuid:org_id>/members/", views.MemberListView.as_view()),
    path("organizations/<uuid:org_id>/members/<uuid:member_id>/", views.MemberDetailView.as_view()),
    path("organizations/<uuid:org_id>/verification/", views.OrganizationVerificationView.as_view()),
    path("admin/organizations/", views.AdminOrganizationListView.as_view()),
    path("admin/organizations/<uuid:org_id>/verification/", views.AdminOrganizationReviewView.as_view()),
]
