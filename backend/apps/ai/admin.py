from django.contrib import admin

from .models import AIInteraction, RiskSignal, TranslationBundle


@admin.register(TranslationBundle)
class TranslationBundleAdmin(admin.ModelAdmin):
    list_display = ["language", "reviewed", "updated_at"]
    list_filter = ["reviewed"]


admin.site.register([RiskSignal])
admin.site.register(AIInteraction, type("RO", (admin.ModelAdmin,), {"has_add_permission": lambda s, r: False, "has_change_permission": lambda s, r, o=None: False}))
