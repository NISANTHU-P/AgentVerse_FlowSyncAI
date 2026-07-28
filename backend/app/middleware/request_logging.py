import time
import uuid
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.logging import get_logger

logger = get_logger(__name__)

# Paths excluded from access logging (reduces noise)
_SKIP_PATHS = {"/health", "/favicon.ico"}


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Assigns a unique request ID to every request, measures execution time,
    and logs method, path, status code, and duration.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        start_time = time.perf_counter()
        response: Response | None = None

        try:
            response = await call_next(request)
            return response
        except Exception as exc:
            logger.error(
                "Unhandled error | request_id=%s | %s %s | error=%s",
                request_id,
                request.method,
                request.url.path,
                exc,
                exc_info=True,
            )
            raise
        finally:
            duration_ms = (time.perf_counter() - start_time) * 1000
            status_code = response.status_code if response else 500

            if request.url.path not in _SKIP_PATHS:
                logger.info(
                    "request_id=%s | %s %s | status=%d | %.2fms",
                    request_id,
                    request.method,
                    request.url.path,
                    status_code,
                    duration_ms,
                )

            if response:
                response.headers["X-Request-ID"] = request_id
                response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
