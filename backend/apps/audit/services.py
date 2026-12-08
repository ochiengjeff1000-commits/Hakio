from apps.common.utils import get_client_ip, get_user_agent

from .models import AuditLog, SecurityEvent


def audit(actor, action, target=None, request=None, **metadata):
    target_type = target_id = ""
    if target is not None:
        target_type = target.__class__.__name__
        target_id = str(getattr(target, "pk", target))
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        action=action,
        target_type=target_type,
        target_id=target_id,
        metadata=metadata,
        ip_address=get_client_ip(request) if request is not None else None,
    )


def security_event(user, event_type, request=None, **metadata):
    return SecurityEvent.objects.create(
        user=user,
        event_type=event_type,
        ip_address=get_client_ip(request) if request is not None else None,
        user_agent=get_user_agent(request) if request is not None else "",
        metadata=metadata,
    )
