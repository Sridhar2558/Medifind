import structlog
from rest_framework.views import exception_handler

logger = structlog.get_logger(__name__)


def custom_exception_handler(exc, context):
    """Return consistent JSON errors while keeping DRF status codes intact."""
    response = exception_handler(exc, context)
    if response is not None:
        detail = response.data
        message = detail.get("detail") if isinstance(detail, dict) and "detail" in detail else "Request failed."
        response.data = {
            "success": False,
            "error": {
                "code": response.status_code,
                "message": str(message),
                "details": detail,
            },
        }
    else:
        view = context.get("view")
        logger.exception("unhandled_api_exception", view=str(view))
    return response
