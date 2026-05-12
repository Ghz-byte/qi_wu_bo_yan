"""
后端新增功能测试脚本
跳过需要外部服务（PostgreSQL/Neo4j/Milvus/Redis）的集成测试，
只验证纯逻辑模块的正确性。
"""
import sys, os, json, tempfile, uuid, logging

backend_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, backend_dir)

passed = 0
failed = 0


def check(name, fn):
    global passed, failed
    try:
        fn()
        passed += 1
        print(f"  PASS  {name}")
    except Exception as e:
        failed += 1
        print(f"  FAIL  {name}: {e}")


# ===== 1. Config =====
print("\n[1] Config 模块")

def t1():
    from app.core.config import settings
    assert settings.app_name == "启物博言智慧博物馆系统"
    assert settings.rate_limit_default == 60
    assert settings.cache_ttl_long == 3600
check("Settings 加载默认值", t1)

def t2():
    from app.core.config import settings
    assert "127.0.0.1" in settings.rate_limit_whitelist
check("限流白名单配置", t2)


# ===== 2. Schema =====
print("\n[2] Schema 模块")

def t3():
    from app.models.schemas import ReconstructionStatus
    assert ReconstructionStatus.CANCELLED.value == "cancelled"
check("ReconstructionStatus 含 CANCELLED", t3)

def t4():
    from app.models.schemas import ArtifactCreate
    obj = ArtifactCreate(name="测试", dynasty="商")
    assert obj.name == "测试"
check("ArtifactCreate 验证", t4)

def t5():
    from app.models.schemas import PaginationParams
    p = PaginationParams()
    assert p.page == 1 and p.page_size == 20
check("PaginationParams 默认值", t5)


# ===== 3. Metrics =====
print("\n[3] Metrics 模块")

def t6():
    from app.core.metrics import record_request, get_metrics
    record_request("GET", "/api/v1/artifacts", 200, 12.5)
    record_request("GET", "/api/v1/artifacts", 200, 8.3)
    m = get_metrics()
    assert m["http_request_total_count"] >= 2
check("record_request 记录", t6)

def t7():
    from app.core.metrics import record_error, get_metrics
    record_error("http_500")
    m = get_metrics()
    assert m["errors_total"]["http_500"] >= 1
check("record_error 记录", t7)

def t8():
    from app.core.metrics import get_prometheus_format
    result = get_prometheus_format()
    assert "http_requests_total" in result
    assert "active_reconstruction_tasks" in result
check("Prometheus 格式生成", t8)

def t9():
    from app.core.metrics import set_active_tasks, get_metrics
    set_active_tasks(reconstruction=3, story=2)
    m = get_metrics()
    assert m["active_tasks"]["reconstruction"] == 3
check("set_active_tasks", t9)


# ===== 4. Task Registry =====
print("\n[4] Task Registry 模块")

def t10():
    from app.services.task_registry import get_task_registry
    r = get_task_registry()
    tid = uuid.uuid4()
    r.register(tid)
    assert not r.is_cancelled(tid)
    assert r.cancel(tid)
    assert r.is_cancelled(tid)
    r.unregister(tid)
check("注册+取消任务", t10)

def t11():
    from app.services.task_registry import get_task_registry
    r = get_task_registry()
    assert not r.cancel(uuid.uuid4())
check("取消不存在任务返回 False", t11)

def t12():
    from app.services.task_registry import get_task_registry
    r = get_task_registry()
    tid = uuid.uuid4()
    r.register(tid)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".tmp")
    tmp.write(b"data")
    tmp.close()
    r.add_temp_file(tid, tmp.name)
    count = r.cleanup_temp_files(tid)
    assert count == 1
    assert not os.path.exists(tmp.name)
    r.unregister(tid)
check("临时文件追踪+清理", t12)

def t13():
    from app.services.task_registry import get_task_registry
    r = get_task_registry()
    tid = uuid.uuid4()
    r.register(tid)
    stats = r.get_stats()
    assert stats["active_tasks"] >= 1
    r.unregister(tid)
check("get_stats 返回活跃任务", t13)


# ===== 5. Rate Limiter =====
print("\n[5] Rate Limiter 模块")

def t14():
    from app.core.rate_limiter import is_whitelisted
    assert is_whitelisted("127.0.0.1")
    assert not is_whitelisted("192.168.1.1")
check("白名单判断", t14)

def t15():
    from app.core.rate_limiter import STRICT_PATHS
    assert "/reconstruct" in STRICT_PATHS
    assert "/stories/generate" in STRICT_PATHS
check("STRICT_PATHS 正确", t15)


# ===== 6. Logging =====
print("\n[6] Logging 模块")

def t16():
    from app.core.logging_config import JSONFormatter
    fmt = JSONFormatter()
    record = logging.LogRecord(
        name="test", level=logging.INFO, pathname="x", lineno=1,
        msg="hello world", args=(), exc_info=None
    )
    record.request_id = "abc"
    data = json.loads(fmt.format(record))
    assert data["level"] == "INFO"
    assert data["message"] == "hello world"
    assert data["request_id"] == "abc"
check("JSONFormatter 格式", t16)

def t17():
    from app.core.logging_config import setup_logging
    setup_logging(log_level="WARNING", log_dir=None)
check("setup_logging 无目录不报错", t17)

def t18():
    from app.core.logging_config import RequestIDFilter
    RequestIDFilter.set_request_id("req-001")
    f = RequestIDFilter()
    record = logging.LogRecord("t", logging.INFO, "x", 1, "msg", (), None)
    assert f.filter(record)
    assert record.request_id == "req-001"
check("RequestIDFilter 注入", t18)


# ===== 7. WebSocket Manager =====
print("\n[7] WebSocket Manager 模块")

def t19():
    from app.services.ws_manager import get_ws_manager
    m1 = get_ws_manager()
    m2 = get_ws_manager()
    assert m1 is m2
check("单例模式", t19)

def t20():
    from app.services.ws_manager import get_ws_manager
    stats = get_ws_manager().get_stats()
    assert stats["total_connections"] == 0
check("get_stats 初始状态", t20)


# ===== Result =====
print(f"\n{'='*40}")
print(f"Result: {passed} passed, {failed} failed, {passed+failed} total")
if failed:
    print("SOME TESTS FAILED!")
    sys.exit(1)
else:
    print("ALL TESTS PASSED")
