from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler


class ApiError(APIException):
    """Business-rule error with a stable machine-readable code."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, code: str, message: str, http_status: int | None = None, extra: dict | None = None):
        if http_status:
            self.status_code = http_status
        self.code = code
        self.message = message
        self.extra = extra or {}
        super().__init__(detail=message, code=code)


def api_exception_handler(exc, context):
    """All errors share one shape: {"error": {"code", "message", "details"}}."""
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ApiError):
        body = {"code": exc.code, "message": exc.message, "details": exc.extra}
    elif isinstance(exc, ValidationError):
        body = {"code": "validation_error", "message": "Please correct the highlighted fields.",
                "details": response.data}
    else:
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        code = getattr(getattr(exc, "detail", None), "code", None) or "error"
        body = {"code": str(code), "message": str(detail or "Request failed."), "details": {}}
        if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            body["code"] = "rate_limited"
            body["message"] = "Too many requests. Please wait a moment and try again."
            wait = getattr(exc, "wait", None)
            body["details"] = {"retry_after": int(wait) if wait else None}
    headers = {k: v for k, v in response.items() if k.lower() == "retry-after"}
    return Response({"error": body}, status=response.status_code, headers=headers)
