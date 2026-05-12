"""
任务注册表
追踪活跃后台任务，支持取消操作和临时文件清理。
"""
import asyncio
import logging
import os
from typing import Dict, Set, Optional
from uuid import UUID

logger = logging.getLogger(__name__)


class TaskRegistry:
    """后台任务注册表 — 追踪活跃任务并支持取消"""

    def __init__(self):
        # task_id -> cancel event
        self._cancel_events: Dict[str, asyncio.Event] = {}
        # task_id -> list of temp file paths to clean up
        self._temp_files: Dict[str, Set[str]] = {}

    def register(self, task_id: UUID) -> asyncio.Event:
        """注册新任务，返回取消事件"""
        tid = str(task_id)
        event = asyncio.Event()
        self._cancel_events[tid] = event
        return event

    def unregister(self, task_id: UUID) -> None:
        """注销任务"""
        tid = str(task_id)
        self._cancel_events.pop(tid, None)
        # Don't clear temp files — they're cleaned up explicitly

    def cancel(self, task_id: UUID) -> bool:
        """取消任务，返回是否成功"""
        tid = str(task_id)
        event = self._cancel_events.get(tid)
        if event is None:
            return False
        event.set()
        logger.info("Task cancellation requested: %s", tid)
        return True

    def is_cancelled(self, task_id: UUID) -> bool:
        """检查任务是否已被取消"""
        tid = str(task_id)
        event = self._cancel_events.get(tid)
        if event is None:
            return True  # Not registered = treat as cancelled
        return event.is_set()

    def add_temp_file(self, task_id: UUID, file_path: str) -> None:
        """追踪临时文件"""
        tid = str(task_id)
        if tid not in self._temp_files:
            self._temp_files[tid] = set()
        self._temp_files[tid].add(file_path)

    def cleanup_temp_files(self, task_id: UUID) -> int:
        """清理任务关联的临时文件，返回清理数量"""
        tid = str(task_id)
        files = self._temp_files.pop(tid, set())
        count = 0
        for f in files:
            try:
                if os.path.exists(f):
                    os.remove(f)
                    count += 1
                    logger.info("Cleaned temp file: %s", f)
            except Exception as e:
                logger.warning("Failed to clean temp file %s: %s", f, e)
        return count

    def get_active_tasks(self) -> list[str]:
        """获取所有活跃任务 ID"""
        return list(self._cancel_events.keys())

    def get_stats(self) -> dict:
        """获取任务统计"""
        active = len(self._cancel_events)
        cancelled = sum(1 for e in self._cancel_events.values() if e.is_set())
        return {
            "active_tasks": active,
            "cancelled_tasks": cancelled,
            "task_ids": list(self._cancel_events.keys()),
        }


# 全局单例
_registry: Optional[TaskRegistry] = None


def get_task_registry() -> TaskRegistry:
    global _registry
    if _registry is None:
        _registry = TaskRegistry()
    return _registry
