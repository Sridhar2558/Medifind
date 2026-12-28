import time
import structlog

logger = structlog.get_logger("medifind.request")


class RequestLoggingMiddleware:
    """Lightweight structured HTTP request logger."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        if request.path.startswith("/api/"):
            logger.info(
                "http_request",
                method=request.method,
                path=request.path,
                status=response.status_code,
                duration_ms=duration_ms,
                user_id=getattr(getattr(request, "user", None), "id", None),
            )
        return response
