"""
Redis 滑动窗口限流器
使用 Lua 脚本保证原子性，支持分接口级别限流和 IP 白名单。
"""
import time
import logging
from typing import Optional

from app.core.config import settings
from app.core.cache import get_redis

logger = logging.getLogger(__name__)

# Lua script: atomic sliding window rate limit check
SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])

-- Remove expired entries
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)

-- Count remaining
local count = redis.call('ZCARD', key)

if count < limit then
    redis.call('ZADD', key, now, now .. '-' .. count)
    redis.call('EXPIRE', key, window + 1)
    return {1, limit - count - 1}
else
    -- Get TTL of oldest entry for retry-after hint
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_after = window
    if #oldest > 1 then
        retry_after = tonumber(oldest[2]) + window - now
        if retry_after < 1 then retry_after = 1 end
    end
    return {0, retry_after}
end
"""

# Strict endpoints (reconstruction, story generation)
STRICT_PATHS = {
    "/reconstruct",
    "/api/v1/reconstruct",
    "/stories/generate",
    "/api/v1/stories/generate",
}


def get_client_ip(request) -> str:
    """从请求中提取客户端 IP"""
    # Check X-Forwarded-For header
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    # Check X-Real-IP
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip.strip()
    # Fallback to direct client
    client = getattr(request, "client", None)
    if client:
        return client.host
    return "unknown"


def is_whitelisted(ip: str) -> bool:
    """检查 IP 是否在白名单中"""
    return ip in settings.rate_limit_whitelist


async def check_rate_limit(ip: str, path: str) -> tuple[bool, int, int]:
    """
    检查限流

    Returns:
        (allowed, remaining, retry_after_seconds)
    """
    if not settings.rate_limit_enabled or is_whitelisted(ip):
        return True, settings.rate_limit_default, 0

    redis = await get_redis()
    if redis is None:
        # Redis unavailable, allow by default
        return True, 1, 0

    # Determine limit for this path
    is_strict = any(path.startswith(p) for p in STRICT_PATHS)
    limit = settings.rate_limit_strict if is_strict else settings.rate_limit_default

    key = f"ratelimit:{ip}:{path}"
    now = time.time()

    try:
        lua_func = redis.register_script(SLIDING_WINDOW_LUA)
        result = await lua_func(
            keys=[key],
            args=[str(now), str(settings.rate_limit_window), str(limit)],
        )
        allowed = int(result[0]) == 1
        remaining = max(0, int(result[1]))
        retry_after = 0 if allowed else int(result[1])
        return allowed, remaining, retry_after
    except Exception as e:
        logger.error("Rate limit check failed: %s", e)
        return True, 1, 0


async def get_ip_stats(ip: str) -> Optional[dict]:
    """获取某 IP 的限流状态"""
    redis = await get_redis()
    if redis is None:
        return None

    pattern = f"ratelimit:{ip}:*"
    stats = {}
    try:
        async for key in redis.scan_iter(match=pattern):
            path = key.decode("utf-8").split(":", 2)[-1] if isinstance(key, bytes) else key.split(":", 2)[-1]
            count = await redis.zcard(key)
            stats[path] = count
        return stats
    except Exception:
        return None
