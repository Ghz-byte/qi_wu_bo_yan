"""
WebSocket 连接管理器
管理按 artifact_id 分组的 WebSocket 连接，支持实时状态推送。
"""
import asyncio
import json
import logging
from typing import Optional, Dict, Any
from datetime import datetime

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


class ConnectionManager:
    """WebSocket 连接管理器"""

    def __init__(self):
        # artifact_id -> set of WebSocket connections
        self._connections: Dict[str, set[WebSocket]] = {}
        self._heartbeat_interval = 30  # seconds

    async def connect(self, websocket: WebSocket, artifact_id: str) -> None:
        """接受 WebSocket 连接并注册到指定 artifact 频道"""
        await websocket.accept()
        if artifact_id not in self._connections:
            self._connections[artifact_id] = set()
        self._connections[artifact_id].add(websocket)
        logger.info(
            "WebSocket connected: artifact=%s total_connections=%d",
            artifact_id,
            len(self._connections[artifact_id]),
        )
        # 发送连接确认
        await self._send(websocket, {
            "type": "connected",
            "artifact_id": artifact_id,
            "timestamp": datetime.utcnow().isoformat(),
        })

    async def disconnect(self, websocket: WebSocket, artifact_id: str) -> None:
        """移除 WebSocket 连接"""
        if artifact_id in self._connections:
            self._connections[artifact_id].discard(websocket)
            if not self._connections[artifact_id]:
                del self._connections[artifact_id]
            logger.info(
                "WebSocket disconnected: artifact=%s remaining=%d",
                artifact_id,
                len(self._connections.get(artifact_id, set())),
            )

    async def send_to_artifact(self, artifact_id: str, data: Dict[str, Any]) -> None:
        """向订阅某 artifact 的所有客户端推送消息"""
        if artifact_id not in self._connections:
            return
        dead = set()
        message = json.dumps(data, ensure_ascii=False)
        for ws in self._connections[artifact_id]:
            try:
                await ws.send_text(message)
            except Exception:
                dead.add(ws)
        # 清理断开的连接
        for ws in dead:
            await self.disconnect(ws, artifact_id)

    async def broadcast(self, data: Dict[str, Any]) -> None:
        """向所有连接的客户端广播消息"""
        message = json.dumps(data, ensure_ascii=False)
        dead: list[tuple[WebSocket, str]] = []
        for artifact_id, connections in self._connections.items():
            for ws in connections:
                try:
                    await ws.send_text(message)
                except Exception:
                    dead.append((ws, artifact_id))
        for ws, aid in dead:
            await self.disconnect(ws, aid)

    async def send_progress(self, artifact_id: str, task_type: str, progress: int, status: str) -> None:
        """推送任务进度更新"""
        await self.send_to_artifact(artifact_id, {
            "type": "progress",
            "task_type": task_type,  # "reconstruction" | "story"
            "artifact_id": artifact_id,
            "progress": progress,
            "status": status,
            "timestamp": datetime.utcnow().isoformat(),
        })

    async def send_completed(self, artifact_id: str, task_type: str, result: Optional[Dict] = None) -> None:
        """推送任务完成"""
        await self.send_to_artifact(artifact_id, {
            "type": "completed",
            "task_type": task_type,
            "artifact_id": artifact_id,
            "result": result or {},
            "timestamp": datetime.utcnow().isoformat(),
        })

    async def send_failed(self, artifact_id: str, task_type: str, error: str) -> None:
        """推送任务失败"""
        await self.send_to_artifact(artifact_id, {
            "type": "failed",
            "task_type": task_type,
            "artifact_id": artifact_id,
            "error": error,
            "timestamp": datetime.utcnow().isoformat(),
        })

    async def _send(self, websocket: WebSocket, data: Dict[str, Any]) -> None:
        """向单个连接发送消息"""
        try:
            await websocket.send_text(json.dumps(data, ensure_ascii=False))
        except Exception:
            pass

    def get_stats(self) -> Dict[str, Any]:
        """获取连接统计"""
        total = sum(len(v) for v in self._connections.values())
        return {
            "total_connections": total,
            "channels": len(self._connections),
            "details": {
                aid: len(conns) for aid, conns in self._connections.items()
            },
        }


# 全局单例
_manager: Optional[ConnectionManager] = None


def get_ws_manager() -> ConnectionManager:
    """获取 WebSocket 管理器单例"""
    global _manager
    if _manager is None:
        _manager = ConnectionManager()
    return _manager
