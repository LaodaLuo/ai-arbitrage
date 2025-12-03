"""
WebSocket 抽象基类

提供自动重连、心跳保持等功能的 WebSocket 基类
"""
import asyncio
from abc import ABC, abstractmethod
from typing import Any, Callable, Optional

from src.config.constants import WSConnectionState, ReconnectStrategy
from src.utils.logger import get_logger
from src.utils.websocket_reconnect import ReconnectManager

logger = get_logger(__name__)


class BaseWebSocket(ABC):
    """
    WebSocket 抽象基类

    提供以下功能：
    - 自动重连（多种策略）
    - 心跳保持
    - 连接状态管理
    - 消息处理
    """

    def __init__(
        self,
        name: str,
        url: str,
        reconnect_strategy: ReconnectStrategy = ReconnectStrategy.EXPONENTIAL_BACKOFF,
        initial_delay: float = 1.0,
        max_delay: float = 60.0,
        max_attempts: int = 10,
        heartbeat_interval: float = 30.0,
    ):
        """
        初始化 WebSocket 客户端

        Args:
            name: WebSocket 名称（用于日志）
            url: WebSocket URL
            reconnect_strategy: 重连策略
            initial_delay: 初始重连延迟（秒）
            max_delay: 最大重连延迟（秒）
            max_attempts: 最大重连次数
            heartbeat_interval: 心跳间隔（秒），0 表示禁用
        """
        self.name = name
        self.url = url
        self.heartbeat_interval = heartbeat_interval

        # 连接状态
        self.state = WSConnectionState.DISCONNECTED
        self._ws = None
        self._reconnecting = False

        # 重连管理器
        self._reconnect_manager = ReconnectManager(
            strategy=reconnect_strategy,
            initial_delay=initial_delay,
            max_delay=max_delay,
            max_attempts=max_attempts,
            on_reconnect=self._on_reconnect_success,
            on_max_attempts_reached=self._on_max_attempts_reached,
        )

        # 异步任务
        self._receive_task: Optional[asyncio.Task] = None
        self._heartbeat_task: Optional[asyncio.Task] = None

        # 回调函数
        self._on_message_callback: Optional[Callable] = None
        self._on_error_callback: Optional[Callable] = None

        logger.info(f"初始化 WebSocket 客户端", name=name, url=url)

    # ========== 连接管理 ==========

    async def connect(self) -> None:
        """连接到 WebSocket 服务器"""
        if self.state == WSConnectionState.CONNECTED:
            logger.warning("WebSocket 已连接", name=self.name)
            return

        try:
            self.state = WSConnectionState.CONNECTING
            logger.info("连接 WebSocket", name=self.name, url=self.url)

            # 建立连接（由子类实现）
            await self._establish_connection()

            self.state = WSConnectionState.CONNECTED
            logger.info("WebSocket 连接成功", name=self.name)

            # 启动接收和心跳任务
            self._receive_task = asyncio.create_task(self._receive_loop())

            if self.heartbeat_interval > 0:
                self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

            # 执行连接后的初始化（由子类实现）
            await self._on_connected()

        except Exception as e:
            self.state = WSConnectionState.FAILED
            logger.error("WebSocket 连接失败", name=self.name, error=str(e), exc_info=e)
            raise

    async def disconnect(self) -> None:
        """断开 WebSocket 连接"""
        if self.state == WSConnectionState.DISCONNECTED:
            logger.warning("WebSocket 已断开", name=self.name)
            return

        try:
            logger.info("断开 WebSocket", name=self.name)

            # 取消任务
            if self._receive_task:
                self._receive_task.cancel()
                try:
                    await self._receive_task
                except asyncio.CancelledError:
                    pass

            if self._heartbeat_task:
                self._heartbeat_task.cancel()
                try:
                    await self._heartbeat_task
                except asyncio.CancelledError:
                    pass

            # 关闭连接（由子类实现）
            await self._close_connection()

            self.state = WSConnectionState.DISCONNECTED
            logger.info("WebSocket 已断开", name=self.name)

        except Exception as e:
            logger.error("断开 WebSocket 失败", name=self.name, error=str(e), exc_info=e)
            self.state = WSConnectionState.DISCONNECTED

    async def reconnect(self) -> None:
        """重新连接"""
        if self._reconnecting:
            logger.warning("正在重连中", name=self.name)
            return

        self._reconnecting = True
        self.state = WSConnectionState.RECONNECTING

        logger.info("开始重连", name=self.name)

        try:
            # 先断开
            await self.disconnect()

            # 使用重连管理器重连
            success = await self._reconnect_manager.reconnect(self.connect)

            if not success:
                logger.error("重连失败，达到最大尝试次数", name=self.name)
                self.state = WSConnectionState.FAILED
            else:
                logger.info("重连成功", name=self.name)
                self.state = WSConnectionState.CONNECTED

        finally:
            self._reconnecting = False

    # ========== 消息处理 ==========

    async def send(self, message: Any) -> None:
        """
        发送消息

        Args:
            message: 要发送的消息（由子类决定格式）
        """
        if self.state != WSConnectionState.CONNECTED:
            raise ConnectionError(f"WebSocket 未连接: {self.state.value}")

        try:
            await self._send_message(message)
        except Exception as e:
            logger.error("发送消息失败", name=self.name, error=str(e), exc_info=e)
            raise

    async def _receive_loop(self) -> None:
        """接收消息循环"""
        logger.info("启动接收循环", name=self.name)

        try:
            while self.state == WSConnectionState.CONNECTED:
                try:
                    message = await self._receive_message()

                    if message:
                        # 处理消息（由子类实现）
                        await self._handle_message(message)

                        # 调用回调
                        if self._on_message_callback:
                            try:
                                await self._on_message_callback(message)
                            except Exception as e:
                                logger.error(
                                    "消息回调执行失败",
                                    name=self.name,
                                    error=str(e),
                                    exc_info=e,
                                )

                except asyncio.CancelledError:
                    logger.info("接收循环被取消", name=self.name)
                    break
                except Exception as e:
                    logger.error("接收消息失败", name=self.name, error=str(e), exc_info=e)

                    # 触发错误回调
                    if self._on_error_callback:
                        try:
                            await self._on_error_callback(e)
                        except Exception:
                            pass

                    # 尝试重连
                    await self.reconnect()
                    break

        except asyncio.CancelledError:
            logger.info("接收循环已取消", name=self.name)

    async def _heartbeat_loop(self) -> None:
        """心跳循环"""
        logger.info("启动心跳循环", name=self.name, interval=self.heartbeat_interval)

        try:
            while self.state == WSConnectionState.CONNECTED:
                await asyncio.sleep(self.heartbeat_interval)

                try:
                    # 发送心跳（由子类实现）
                    await self._send_heartbeat()
                    logger.debug("发送心跳", name=self.name)
                except Exception as e:
                    logger.warning("发送心跳失败", name=self.name, error=str(e))

        except asyncio.CancelledError:
            logger.info("心跳循环已取消", name=self.name)

    # ========== 回调管理 ==========

    def set_on_message(self, callback: Callable) -> None:
        """
        设置消息回调

        Args:
            callback: 回调函数（接收消息作为参数）
        """
        self._on_message_callback = callback

    def set_on_error(self, callback: Callable) -> None:
        """
        设置错误回调

        Args:
            callback: 回调函数（接收异常作为参数）
        """
        self._on_error_callback = callback

    # ========== 状态查询 ==========

    def is_connected(self) -> bool:
        """是否已连接"""
        return self.state == WSConnectionState.CONNECTED

    def get_state(self) -> WSConnectionState:
        """获取当前状态"""
        return self.state

    # ========== 重连回调 ==========

    async def _on_reconnect_success(self) -> None:
        """重连成功回调"""
        logger.info("重连成功回调", name=self.name)

    async def _on_max_attempts_reached(self) -> None:
        """达到最大重连次数回调"""
        logger.error("达到最大重连次数", name=self.name)
        self.state = WSConnectionState.FAILED

    # ========== 抽象方法（由子类实现）==========

    @abstractmethod
    async def _establish_connection(self) -> None:
        """
        建立 WebSocket 连接

        由子类实现具体的连接逻辑
        """
        pass

    @abstractmethod
    async def _close_connection(self) -> None:
        """
        关闭 WebSocket 连接

        由子类实现具体的关闭逻辑
        """
        pass

    @abstractmethod
    async def _send_message(self, message: Any) -> None:
        """
        发送消息

        Args:
            message: 要发送的消息
        """
        pass

    @abstractmethod
    async def _receive_message(self) -> Any:
        """
        接收消息

        Returns:
            接收到的消息
        """
        pass

    @abstractmethod
    async def _handle_message(self, message: Any) -> None:
        """
        处理接收到的消息

        Args:
            message: 接收到的消息
        """
        pass

    @abstractmethod
    async def _send_heartbeat(self) -> None:
        """
        发送心跳消息

        由子类实现具体的心跳逻辑
        """
        pass

    async def _on_connected(self) -> None:
        """
        连接后的初始化（可选）

        由子类覆盖以执行连接后的初始化操作（如订阅频道）
        """
        pass

    def __repr__(self) -> str:
        """字符串表示"""
        return f"<{self.__class__.__name__}(name='{self.name}', state='{self.state.value}')>"
