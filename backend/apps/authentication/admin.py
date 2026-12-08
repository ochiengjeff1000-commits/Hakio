from django.contrib import admin

from .models import EmailOTP, UserSession

admin.site.register([UserSession])


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    exclude = ["code_hash", "salt"]
    readonly_fields = ["user", "email", "purpose", "status", "attempts", "created_at", "expires_at", "used_at", "resend_count"]
