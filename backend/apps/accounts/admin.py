from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import LoginAttempt, PrivacyRequest, User, UserConsent, UserProfile


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ["-date_joined"]
    list_display = ["email", "username", "account_type", "status", "email_verified_at", "is_staff"]
    list_filter = ["status", "account_type", "is_staff"]
    search_fields = ["email", "username", "first_name", "last_name"]
    fieldsets = (
        (None, {"fields": ("email", "username", "password")}),
        ("Person", {"fields": ("first_name", "last_name", "account_type")}),
        ("Status", {"fields": ("status", "status_reason", "email_verified_at", "deactivated_by_self")}),
        ("Permissions", {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "username", "password1", "password2")}),)
    readonly_fields = ["email_verified_at"]
    actions = None  # status changes go through the audited API/service, not bulk admin actions


admin.site.register([UserProfile, UserConsent, LoginAttempt, PrivacyRequest])
