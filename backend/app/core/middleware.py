"""
FastAPI 中间件：限流、访问日志、请求追踪
"""
import logging
import time
import uuid

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.rate_limiter import check_rate_limit, get_client_ip
from app.core.config import settings
from app.core.logging_config import RequestIDFilter

logger = logging.getLogger(__name__)
access_logger = logging.getLogger("access")


class RequestIDMiddleware(BaseHTTPMiddleware):
    """为每个请求注入追踪 ID"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4())[:8])
        RequestIDFilter.set_request_id(request_id)
        request.state.request_id = request_id

        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


class AccessLogMiddleware(BaseHTTPMiddleware):
    """记录所有 API 访问日志"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.perf_counter()
        method = request.method
        path = request.url.path
        ip = get_client_ip(request)
        user_agent = request.headers.get("User-Agent", "-")

        response: Response = await call_next(request)

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        status = response.status_code

        # 记录访问日志
        log_msg = f"{method} {path} {status} {duration_ms}ms"
        extra = {
            "method": method,
            "path": path,
            "status_code": status,
            "duration_ms": duration_ms,
            "ip": ip,
            "user_agent": user_agent,
        }

        if status >= 500:
            access_logger.error(log_msg, extra=extra)
        elif status >= 400:
            access_logger.warning(log_msg, extra=extra)
        else:
            access_logger.info(log_msg, extra=extra)

        # 更新指标
        try:
            from app.core.metrics import record_request, record_error
            record_request(method, path, status, duration_ms)
            if status >= 500:
                record_error(f"http_{status}")
        except Exception:
            pass

        response.headers["X-Response-Time-Ms"] = str(duration_ms)
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """基于 Redis 滑动窗口的限流中间件"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        ip = get_client_ip(request)
        path = request.url.path

        allowed, remaining, retry_after = await check_rate_limit(ip, path)

        if not allowed:
            logger.warning("Rate limit exceeded: ip=%s path=%s retry_after=%ds", ip, path, retry_after)
            return Response(
                content=f'{{"detail":"请求过于频繁，请 {retry_after} 秒后重试"}}',
                status_code=429,
                media_type="application/json",
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(settings.rate_limit_default),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response: Response = await call_next(request)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Limit"] = str(settings.rate_limit_default)
        return response
