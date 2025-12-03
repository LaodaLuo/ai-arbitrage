"""
Lighter WebSocket 管理器

简化的 WebSocket 实现，用于接收订单簿更新
"""
import asyncio
import json
from typing import Any, Callable, Dict, Optional

import websockets

from src.exchanges.base.websocket import BaseWebSocket
from src.utils.logger import get_logger

logger = get_logger(__name__)


class LighterWebSocketManager(BaseWebSocket):
    """
    Lighter WebSocket 管理器

    处理 Lighter 的 WebSocket 连接和消息
    """

    def __init__(
        self,
        url: str,
        on_orderbook_update: Optional[Callable] = None,
    ):
        """
        初始化 Lighter WebSocket 管理器

        Args:
            url: WebSocket URL
            on_orderbook_update: 订单簿更新回调
        """
        super().__init__(
            name="lighter_ws",
            url=url,
            heartbeat_interval=30.0,  # 30秒心跳
        )

        self._on_orderbook_update = on_orderbook_update
        self._subscribed_markets = set()

        # Lighter 的序列号管理
        self._last_sequence = {}

    async def _establish_connection(self) -> None:
        """建立 WebSocket 连接"""
        try:
            self._ws = await websockets.connect(self.url)
            logger.info("Lighter WebSocket 连接已建立", url=self.url)
        except Exception as e:
            logger.error("建立 Lighter WebSocket 连接失败", error=str(e))
            raise

    async def _close_connection(self) -> None:
        """关闭 WebSocket 连接"""
        if self._ws:
            await self._ws.close()
            self._ws = None
            logger.info("Lighter WebSocket 连接已关闭")

    async def _send_message(self, message: Any) -> None:
        """
        发送消息

        Args:
            message: 要发送的消息（字典或字符串）
        """
        if not self._ws:
            raise ConnectionError("WebSocket 未连接")

        if isinstance(message, dict):
            message = json.dumps(message)

        await self._ws.send(message)
        logger.debug("发送 Lighter WebSocket 消息", message=message)

    async def _receive_message(self) -> Any:
        """
        接收消息

        Returns:
            接收到的消息（解析后的字典）
        """
        if not self._ws:
            raise ConnectionError("WebSocket 未连接")

        message = await self._ws.recv()

        # 解析 JSON
        if isinstance(message, str):
            try:
                return json.loads(message)
            except json.JSONDecodeError:
                logger.warning("无法解析 WebSocket 消息", message=message)
                return None

        return message

    async def _handle_message(self, message: Any) -> None:
        """
        处理接收到的消息

        Args:
            message: 接收到的消息
        """
        if not message:
            return

        try:
            msg_type = message.get("type")

            if msg_type == "snapshot":
                # 订单簿快照
                await self._handle_snapshot(message)
            elif msg_type == "update":
                # 订单簿更新
                await self._handle_update(message)
            elif msg_type == "pong":
                # 心跳响应
                logger.debug("收到 Lighter 心跳响应")
            else:
                logger.debug("收到未知消息类型", msg_type=msg_type)

        except Exception as e:
            logger.error("处理 Lighter WebSocket 消息失败", error=str(e), exc_info=e)

    async def _handle_snapshot(self, message: Dict[str, Any]) -> None:
        """
        处理订单簿快照

        Args:
            message: 快照消息
        """
        data = message.get("data", {})
        market_id = data.get("market_id")

        # 保存序列号
        if market_id:
            self._last_sequence[market_id] = data.get("sequence", 0)

        logger.info(
            "收到 Lighter 订单簿快照",
            market_id=market_id,
            sequence=self._last_sequence.get(market_id),
        )

        # 调用回调
        if self._on_orderbook_update:
            self._on_orderbook_update(data)

    async def _handle_update(self, message: Dict[str, Any]) -> None:
        """
        处理订单簿更新

        Args:
            message: 更新消息
        """
        data = message.get("data", {})
        market_id = data.get("market_id")
        sequence = data.get("sequence", 0)

        # 验证序列号
        if market_id in self._last_sequence:
            expected_seq = self._last_sequence[market_id] + 1

            if sequence != expected_seq:
                logger.warning(
                    "Lighter 订单簿序列号不连续",
                    market_id=market_id,
                    expected=expected_seq,
                    received=sequence,
                )

                # 请求新快照
                await self._request_snapshot(market_id)
                return

        # 更新序列号
        if market_id:
            self._last_sequence[market_id] = sequence

        # 调用回调
        if self._on_orderbook_update:
            self._on_orderbook_update(data)

    async def _send_heartbeat(self) -> None:
        """发送心跳消息"""
        try:
            await self.send({"type": "ping"})
        except Exception as e:
            logger.warning("发送 Lighter 心跳失败", error=str(e))

    async def subscribe_orderbook(self, market_id: int) -> None:
        """
        订阅订单簿

        Args:
            market_id: 市场 ID
        """
        if market_id in self._subscribed_markets:
            logger.warning("已订阅市场", market_id=market_id)
            return

        try:
            # 发送订阅消息
            await self.send({
                "type": "subscribe",
                "channel": "orderbook",
                "market_id": market_id,
            })

            self._subscribed_markets.add(market_id)
            logger.info("订阅 Lighter 订单簿", market_id=market_id)

        except Exception as e:
            logger.error("订阅 Lighter 订单簿失败", market_id=market_id, error=str(e))
            raise

    async def unsubscribe_orderbook(self, market_id: int) -> None:
        """
        取消订阅订单簿

        Args:
            market_id: 市场 ID
        """
        if market_id not in self._subscribed_markets:
            logger.warning("未订阅市场", market_id=market_id)
            return

        try:
            # 发送取消订阅消息
            await self.send({
                "type": "unsubscribe",
                "channel": "orderbook",
                "market_id": market_id,
            })

            self._subscribed_markets.remove(market_id)
            logger.info("取消订阅 Lighter 订单簿", market_id=market_id)

        except Exception as e:
            logger.error("取消订阅 Lighter 订单簿失败", market_id=market_id, error=str(e))

    async def _request_snapshot(self, market_id: int) -> None:
        """
        请求订单簿快照

        Args:
            market_id: 市场 ID
        """
        try:
            await self.send({
                "type": "request_snapshot",
                "market_id": market_id,
            })

            logger.info("请求 Lighter 订单簿快照", market_id=market_id)

        except Exception as e:
            logger.error("请求 Lighter 订单簿快照失败", market_id=market_id, error=str(e))

    async def _on_connected(self) -> None:
        """连接后的初始化"""
        logger.info("Lighter WebSocket 已连接，重新订阅市场")

        # 重新订阅所有市场
        markets_to_subscribe = list(self._subscribed_markets)
        self._subscribed_markets.clear()

        for market_id in markets_to_subscribe:
            try:
                await self.subscribe_orderbook(market_id)
            except Exception as e:
                logger.error("重新订阅市场失败", market_id=market_id, error=str(e))
