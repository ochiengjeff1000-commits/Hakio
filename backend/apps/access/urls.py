from django.urls import path

from . import views

urlpatterns = [
    path("staff/overview/", views.StaffOverviewView.as_view()),
    path("access/roles/", views.RoleCatalogView.as_view()),
    path("access/my-roles/", views.MyRolesView.as_view()),
    path("access/role-requests/", views.RoleRequestListCreateView.as_view()),
    path("access/role-requests/<uuid:request_id>/review/", views.RoleRequestReviewView.as_view()),
    path("access/users/<uuid:user_id>/roles/", views.UserRoleAssignView.as_view()),
    path("access/users/<uuid:user_id>/roles/<slug:role_slug>/", views.UserRoleRevokeView.as_view()),
]
