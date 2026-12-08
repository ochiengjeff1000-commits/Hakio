from django.contrib import admin

from .models import AuditLog, SecurityEvent


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


admin.site.register(AuditLog, ReadOnly)
admin.site.register(SecurityEvent, ReadOnly)
