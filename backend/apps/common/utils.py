from django.conf import settings


def get_client_ip(request) -> str | None:
    """Client IP honouring NUM_PROXIES (number of trusted reverse proxies in front of Django)."""
    remote = request.META.get("REMOTE_ADDR")
    num = getattr(settings, "NUM_PROXIES", 0) or 0
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if num and xff:
        parts = [p.strip() for p in xff.split(",") if p.strip()]
        if len(parts) >= num:
            return parts[-num]
    return remote


def get_user_agent(request) -> str:
    return (request.META.get("HTTP_USER_AGENT") or "")[:400]


def describe_device(user_agent: str) -> str:
    ua = user_agent.lower()
    os_name = next(
        (n for k, n in [("windows", "Windows"), ("android", "Android"), ("iphone", "iPhone"), ("ipad", "iPad"),
                        ("mac os", "macOS"), ("linux", "Linux")] if k in ua), "Unknown device")
    browser = next(
        (n for k, n in [("edg/", "Edge"), ("opr/", "Opera"), ("firefox", "Firefox"), ("chrome", "Chrome"),
                        ("safari", "Safari")] if k in ua), "Browser")
    return f"{browser} on {os_name}"
