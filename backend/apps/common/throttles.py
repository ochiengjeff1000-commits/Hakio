from rest_framework.throttling import ScopedRateThrottle


class EmailBodyThrottle(ScopedRateThrottle):
    """Per-target throttle keyed on the `email`/`identifier` in the request body (plus scope)."""

    def get_cache_key(self, request, view):
        target = ""
        if hasattr(request, "data") and isinstance(request.data, dict):
            target = str(request.data.get("email") or request.data.get("identifier") or "").strip().lower()
        if not target:
            return None
        return self.cache_format % {"scope": f"{self.scope}:body", "ident": target[:254]}
