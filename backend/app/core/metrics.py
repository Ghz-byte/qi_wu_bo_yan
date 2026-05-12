"""
Prometheus 指标追踪
请求计数、延迟直方图、活跃任务数、错误计数。
"""
import logging
from typing import Optional

from app.core.cache import get_redis

logger = logging.getLogger(__name__)

# 内存指标存储（避免引入 prometheus_client 依赖）
# 生产环境建议替换为 prometheus_client 库
_metrics: dict = {
    "http_requests_total": {},        # {method_path_status: count}
    "http_request_duration_seconds": [],  # list of (method, path, status, duration)
    "active_reconstruction_tasks": 0,
    "active_story_generations": 0,
    "errors_total": {},               # {error_type: count}
}


def record_request(method: str, path: str, status: int, duration_ms: float) -> None:
    """记录 HTTP 请求指标"""
    key = f"{method} {path} {status}"
    _metrics["http_requests_total"][key] = _metrics["http_requests_total"].get(key, 0) + 1
    _metrics["http_request_duration_seconds"].append({
        "method": method,
        "path": path,
        "status": status,
        "duration_ms": round(duration_ms, 2),
    })
    # 只保留最近 1000 条
    if len(_metrics["http_request_duration_seconds"]) > 1000:
        _metrics["http_request_duration_seconds"] = _metrics["http_request_duration_seconds"][-1000:]


def record_error(error_type: str) -> None:
    """记录错误"""
    _metrics["errors_total"][error_type] = _metrics["errors_total"].get(error_type, 0) + 1


def set_active_tasks(reconstruction: int = 0, story: int = 0) -> None:
    """更新活跃任务数"""
    _metrics["active_reconstruction_tasks"] = reconstruction
    _metrics["active_story_generations"] = story


def get_metrics() -> dict:
    """获取当前指标快照"""
    duration_samples = _metrics["http_request_duration_seconds"]
    recent = duration_samples[-50:] if duration_samples else []

    # 计算 p50, p95, p99
    if recent:
        sorted_dur = sorted(d["duration_ms"] for d in recent)
        n = len(sorted_dur)
        p50 = sorted_dur[int(n * 0.50)] if n > 1 else sorted_dur[0]
        p95 = sorted_dur[int(n * 0.95)] if n > 1 else sorted_dur[0]
        p99 = sorted_dur[int(n * 0.99)] if n > 1 else sorted_dur[0]
    else:
        p50 = p95 = p99 = 0

    return {
        "http_requests_total": dict(_metrics["http_requests_total"]),
        "http_request_total_count": sum(_metrics["http_requests_total"].values()),
        "http_request_duration": {
            "p50_ms": p50,
            "p95_ms": p95,
            "p99_ms": p99,
            "sample_count": len(recent),
        },
        "active_tasks": {
            "reconstruction": _metrics["active_reconstruction_tasks"],
            "story_generation": _metrics["active_story_generations"],
        },
        "errors_total": dict(_metrics["errors_total"]),
    }


def get_prometheus_format() -> str:
    """生成 Prometheus 文本格式"""
    lines = []

    # HTTP request counter
    for key, count in _metrics["http_requests_total"].items():
        parts = key.rsplit(" ", 1)
        labels = parts[0] if len(parts) > 1 else key
        status = parts[1] if len(parts) > 1 else ""
        method, _, path = labels.partition(" ")
        lines.append(
            f'http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
        )

    # Active tasks gauge
    lines.append(f"active_reconstruction_tasks {_metrics['active_reconstruction_tasks']}")
    lines.append(f"active_story_generations {_metrics['active_story_generations']}")

    # Error counter
    for error_type, count in _metrics["errors_total"].items():
        lines.append(f'errors_total{{type="{error_type}"}} {count}')

    # Total request count
    lines.append(f"http_requests_count_total {sum(_metrics['http_requests_total'].values())}")

    return "\n".join(lines) + "\n"
