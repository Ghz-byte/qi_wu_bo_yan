from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from datetime import datetime
import logging
import os

from app.core.config import settings
from app.core.database import init_db
from app.api.v1 import artifacts, images, reconstruct, stories, kg, rag, ws

# Configure logging
from app.core.logging_config import setup_logging

log_dir = os.path.join(os.path.dirname(__file__), "..", "..", "logs")
setup_logging(
    log_level="DEBUG" if settings.debug else "INFO",
    log_dir=log_dir,
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # Startup
    logger.info(f"Starting {settings.app_name} v{settings.app_version}")

    # Initialize database
    try:
        await init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")

    # Initialize Redis (optional)
    try:
        from app.core.cache import get_redis
        await get_redis()
        logger.info("Redis initialized")
    except Exception as e:
        logger.warning(f"Redis initialization skipped: {e}")

    # Initialize services (optional, will connect if available)
    await init_optional_services()

    logger.info("All services started")

    yield

    # Shutdown
    logger.info(f"Shutting down {settings.app_name}")
    await shutdown_services()


async def init_optional_services():
    """初始化可选服务 (Neo4j, Milvus)"""
    # Neo4j
    try:
        from app.services.kg_service import get_kg_service
        kg_service = get_kg_service()
        if kg_service.connect():
            logger.info("Neo4j connected")
        else:
            logger.warning("Neo4j not available - knowledge graph features disabled")
    except Exception as e:
        logger.warning(f"Neo4j initialization skipped: {e}")

    # Milvus
    try:
        from app.services.rag_service import get_rag_service
        rag_service = get_rag_service()
        if rag_service.connect():
            logger.info("Milvus connected")
        else:
            logger.warning("Milvus not available - RAG features disabled")
    except Exception as e:
        logger.warning(f"Milvus initialization skipped: {e}")


async def shutdown_services():
    """关闭服务"""
    # Disconnect Redis
    try:
        from app.core.cache import close_redis
        await close_redis()
        logger.info("Redis disconnected")
    except Exception:
        pass

    # Disconnect Neo4j
    try:
        from app.services.kg_service import get_kg_service
        kg_service = get_kg_service()
        kg_service.disconnect()
        logger.info("Neo4j disconnected")
    except Exception:
        pass

    # Disconnect Milvus
    try:
        from app.services.rag_service import get_rag_service
        rag_service = get_rag_service()
        rag_service.disconnect()
        logger.info("Milvus disconnected")
    except Exception:
        pass

    # Unload AI models
    try:
        from app.services.gemma_service import unload_gemma_model
        unload_gemma_model()
        logger.info("Gemma model unloaded")
    except Exception:
        pass

    try:
        from app.services.hunyuan3d_service import unload_hunyuan3d_model
        unload_hunyuan3d_model()
        logger.info("Hunyuan3D model unloaded")
    except Exception:
        pass


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="启物博言智慧博物馆系统 - 让文物活起来",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    lifespan=lifespan,
)

# Middleware chain (order: RequestID → AccessLog → RateLimit → CORS)
from app.core.middleware import RequestIDMiddleware, AccessLogMiddleware, RateLimitMiddleware

app.add_middleware(RequestIDMiddleware)
app.add_middleware(AccessLogMiddleware)
app.add_middleware(RateLimitMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files for uploads
uploads_dir = os.path.join(os.path.dirname(__file__), "..", "..", "dataset", "raw", "artifacts")
os.makedirs(uploads_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")

# Include API routers
app.include_router(artifacts.router, prefix=settings.api_prefix, tags=["artifacts"])
app.include_router(images.router, prefix=settings.api_prefix, tags=["images"])
app.include_router(reconstruct.router, prefix=settings.api_prefix, tags=["reconstruct"])
app.include_router(stories.router, prefix=settings.api_prefix, tags=["stories"])
app.include_router(kg.router, prefix=settings.api_prefix, tags=["knowledge-graph"])
app.include_router(rag.router, prefix=settings.api_prefix, tags=["rag"])
app.include_router(ws.router, prefix=settings.api_prefix, tags=["websocket"])


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs" if settings.debug else "disabled",
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": settings.app_version,
    }


@app.get("/health/db")
async def db_pool_stats():
    """数据库连接池状态"""
    from app.core.database import _get_engine
    engine = _get_engine()
    pool = engine.pool
    return {
        "pool_size": pool.size(),
        "checked_out": pool.checkedout(),
        "overflow": pool.overflow(),
        "total": pool.size() + pool.overflow(),
        "available": pool.size() - pool.checkedout(),
        "max_overflow": engine.pool._max_overflow if hasattr(engine.pool, '_max_overflow') else "N/A",
    }


@app.get("/health/rate-limits")
async def rate_limit_stats(request: Request):
    """当前 IP 的限流状态"""
    from app.core.rate_limiter import get_client_ip, get_ip_stats
    ip = get_client_ip(request)
    stats = await get_ip_stats(ip)
    return {
        "ip": ip,
        "whitelisted": ip in settings.rate_limit_whitelist,
        "default_limit": settings.rate_limit_default,
        "strict_limit": settings.rate_limit_strict,
        "current_usage": stats or {},
    }


@app.get("/health/cache")
async def cache_stats():
    """Redis 缓存统计"""
    from app.core.cache import cache_stats as _cache_stats
    return await _cache_stats()


@app.get("/metrics")
async def metrics():
    """Prometheus 格式指标"""
    from app.core.metrics import get_prometheus_format
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(content=get_prometheus_format(), media_type="text/plain")


@app.get("/health/metrics")
async def metrics_json():
    """JSON 格式指标（便于调试）"""
    from app.core.metrics import get_metrics
    return get_metrics()


@app.get("/health/logs")
async def logs_info():
    """日志配置信息"""
    import glob as _glob
    log_dir_path = os.path.join(os.path.dirname(__file__), "..", "..", "logs")
    files = []
    if os.path.isdir(log_dir_path):
        for f in sorted(_glob.glob(os.path.join(log_dir_path, "*.log"))):
            stat = os.stat(f)
            files.append({
                "name": os.path.basename(f),
                "size_mb": round(stat.st_size / (1024 * 1024), 2),
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            })
    return {
        "log_dir": log_dir_path,
        "files": files,
    }


@app.get("/health/detailed")
async def detailed_health_check():
    """详细健康检查，包含各服务状态"""
    health = {
        "status": "healthy",
        "version": settings.app_version,
        "services": {},
    }

    # Check Neo4j
    try:
        from app.services.kg_service import get_kg_service
        kg_service = get_kg_service()
        if kg_service._connected:
            health["services"]["neo4j"] = {"status": "connected"}
        else:
            if kg_service.connect():
                health["services"]["neo4j"] = {"status": "connected"}
            else:
                health["services"]["neo4j"] = {"status": "disconnected"}
    except Exception as e:
        health["services"]["neo4j"] = {"status": "error", "message": str(e)}

    # Check Milvus
    try:
        from app.services.rag_service import get_rag_service
        rag_service = get_rag_service()
        if rag_service._connected:
            health["services"]["milvus"] = {"status": "connected"}
        else:
            if rag_service.connect():
                health["services"]["milvus"] = {"status": "connected"}
            else:
                health["services"]["milvus"] = {"status": "disconnected"}
    except Exception as e:
        health["services"]["milvus"] = {"status": "error", "message": str(e)}

    # Check Gemma
    try:
        from app.services.gemma_service import get_gemma_service
        gemma_service = get_gemma_service()
        health["services"]["gemma"] = {
            "status": "loaded" if gemma_service._loaded else "not_loaded",
            "model": settings.gemma_model_name,
        }
    except Exception as e:
        health["services"]["gemma"] = {"status": "error", "message": str(e)}

    # Check Hunyuan3D
    try:
        from app.services.hunyuan3d_service import get_hunyuan3d_service
        hunyuan_service = get_hunyuan3d_service()
        health["services"]["hunyuan3d"] = {
            "status": "loaded" if hunyuan_service._loaded else "not_loaded",
            "model": settings.hunyuan3d_repo_id,
        }
    except Exception as e:
        health["services"]["hunyuan3d"] = {"status": "error", "message": str(e)}

    return health


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
