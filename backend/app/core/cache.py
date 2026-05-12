"""
Redis 缓存服务
提供异步缓存读写、模式匹配失效、连接管理。
"""
import json
import logging
from typing import Optional, Any

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)

_redis: Optional[aioredis.Redis] = None


async def get_redis() -> Optional[aioredis.Redis]:
    """获取 Redis 客户端（惰性初始化）"""
    global _redis
    if _redis is not None:
        return _redis
    try:
        _redis = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
        )
        await _redis.ping()
        logger.info("Redis connected: %s", settings.redis_url)
        return _redis
    except Exception as e:
        logger.warning("Redis unavailable, caching disabled: %s", e)
        _redis = None
        return None


async def close_redis() -> None:
    """关闭 Redis 连接"""
    global _redis
    if _redis is not None:
        await _redis.close()
        _redis = None
        logger.info("Redis disconnected")


async def cache_get(key: str) -> Optional[Any]:
    """从缓存读取 JSON 值"""
    r = await get_redis()
    if r is None:
        return None
    try:
        value = await r.get(key)
        return json.loads(value) if value else None
    except Exception:
        return None


async def cache_set(key: str, value: Any, ttl: Optional[int] = None) -> bool:
    """写入缓存，可选 TTL"""
    r = await get_redis()
    if r is None:
        return False
    if ttl is None:
        ttl = settings.cache_ttl_default
    try:
        await r.setex(key, ttl, json.dumps(value, ensure_ascii=False, default=str))
        return True
    except Exception:
        return False


async def cache_delete(key: str) -> None:
    """删除单个缓存键"""
    r = await get_redis()
    if r is None:
        return
    try:
        await r.delete(key)
    except Exception:
        pass


async def cache_invalidate_pattern(pattern: str) -> int:
    """按模式批量失效缓存，返回删除的键数量"""
    r = await get_redis()
    if r is None:
        return 0
    try:
        keys = []
        async for k in r.scan_iter(match=pattern):
            keys.append(k)
        if keys:
            return await r.delete(*keys)
        return 0
    except Exception:
        return 0


async def cache_exists(key: str) -> bool:
    """检查键是否存在"""
    r = await get_redis()
    if r is None:
        return False
    try:
        return await r.exists(key) > 0
    except Exception:
        return False


async def cache_stats() -> dict:
    """获取缓存统计"""
    r = await get_redis()
    if r is None:
        return {"status": "disconnected"}
    try:
        info = await r.info("stats")
        return {
            "status": "connected",
            "keys_total": info.get("total_commands_processed", 0),
            "hits": info.get("keyspace_hits", 0),
            "misses": info.get("keyspace_misses", 0),
            "evictions": info.get("evicted_keys", 0),
            "used_memory_human": info.get("used_memory_human", "0"),
        }
    except Exception:
        return {"status": "error"}
