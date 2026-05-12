"""
WebSocket 端点 — 实时状态推送
"""
import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query

from app.services.ws_manager import get_ws_manager

router = APIRouter()
logger = logging.getLogger(__name__)


async def _heartbeat(websocket: WebSocket, artifact_id: str, interval: int = 30):
    """心跳检测，保持连接活跃"""
    while True:
        try:
            await asyncio.sleep(interval)
            await websocket.send_json({
                "type": "heartbeat",
                "artifact_id": artifact_id,
            })
        except asyncio.CancelledError:
            break
        except Exception:
            break


@router.websocket("/ws/{artifact_id}")
async def websocket_artifact(
    websocket: WebSocket,
    artifact_id: str,
):
    """
    订阅文物的实时更新

    连接后接收的消息类型:
    - progress: 任务进度更新
    - completed: 任务完成
    - failed: 任务失败
    - heartbeat: 心跳检测
    """
    manager = get_ws_manager()

    try:
        await manager.connect(websocket, artifact_id)

        # 启动心跳
        heartbeat_task = asyncio.create_task(_heartbeat(websocket, artifact_id))

        try:
            # 等待客户端消息（用于未来扩展：取消订阅、切换频道等）
            while True:
                data = await websocket.receive_text()
                # 处理客户端指令
                try:
                    msg = json.loads(data)
                    if msg.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                except json.JSONDecodeError:
                    pass
        except WebSocketDisconnect:
            logger.info("WebSocket client disconnected: artifact=%s", artifact_id)
        except Exception as e:
            logger.warning("WebSocket error for artifact=%s: %s", artifact_id, e)
        finally:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass

    finally:
        await manager.disconnect(websocket, artifact_id)


@router.websocket("/ws")
async def websocket_global(
    websocket: WebSocket,
):
    """
    全局监听 — 接收所有文物更新通知
    用于管理后台实时看板
    """
    manager = get_ws_manager()
    channel = "__global__"

    try:
        await manager.connect(websocket, channel)
        heartbeat_task = asyncio.create_task(_heartbeat(websocket, channel))

        try:
            while True:
                data = await websocket.receive_text()
                try:
                    msg = json.loads(data)
                    if msg.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                except json.JSONDecodeError:
                    pass
        except WebSocketDisconnect:
            logger.info("WebSocket global client disconnected")
        finally:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass

    finally:
        await manager.disconnect(websocket, channel)


@router.get("/ws/stats")
async def get_websocket_stats():
    """获取 WebSocket 连接统计"""
    manager = get_ws_manager()
    return manager.get_stats()
