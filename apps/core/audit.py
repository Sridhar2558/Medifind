from apps.core.models import AuditLog


def get_client_ip(request):
    if not request:
        return None
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit(actor, action: str, target=None, description: str = "", metadata=None, request=None):
    """Create an immutable AuditLog entry."""
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        target_model=target.__class__.__name__ if target is not None else "",
        target_id=str(getattr(target, "pk", "")) if target is not None else "",
        description=description,
        metadata=metadata or {},
        ip_address=get_client_ip(request),
    )
