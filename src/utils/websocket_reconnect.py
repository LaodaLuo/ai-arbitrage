"""
WebSocket 重连管理器

实现多种重连策略，支持指数退避、固定延迟和斐波那契延迟
"""
import asyncio
from typing import Callable, Optional

from src.config.constants import (
    DEFAULT_MAX_RECONNECT_ATTEMPTS,
    DEFAULT_MAX_RECONNECT_DELAY,
    DEFAULT_RECONNECT_DELAY,
    ReconnectStrategy,
)
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ReconnectManager:
    """WebSocket 重连管理器"""

    def __init__(
        self,
        strategy: ReconnectStrategy = ReconnectStrategy.EXPONENTIAL_BACKOFF,
        initial_delay: float = DEFAULT_RECONNECT_DELAY,
        max_delay: float = DEFAULT_MAX_RECONNECT_DELAY,
        max_attempts: int = DEFAULT_MAX_RECONNECT_ATTEMPTS,
        on_reconnect: Optional[Callable] = None,
        on_max_attempts_reached: Optional[Callable] = None,
    ):
        """
        初始化重连管理器

        Args:
            strategy: 重连策略
            initial_delay: 初始延迟（秒）
            max_delay: 最大延迟（秒）
            max_attempts: 最大尝试次数
            on_reconnect: 重连成功时的回调
            on_max_attempts_reached: 达到最大尝试次数时的回调
        """
        self.strategy = strategy
        self.initial_delay = initial_delay
        self.max_delay = max_delay
        self.max_attempts = max_attempts
        self.on_reconnect = on_reconnect
        self.on_max_attempts_reached = on_max_attempts_reached

        self.current_attempt = 0
        self.current_delay = initial_delay

        # 用于斐波那契策略
        self._fib_a = 1
        self._fib_b = 1

    def reset(self) -> None:
        """重置重连状态"""
        self.current_attempt = 0
        self.current_delay = self.initial_delay
        self._fib_a = 1
        self._fib_b = 1

    def get_next_delay(self) -> float:
        """
        获取下一次重连延迟

        Returns:
            延迟时间（秒）
        """
        if self.strategy == ReconnectStrategy.EXPONENTIAL_BACKOFF:
            delay = self._calculate_exponential_backoff()
        elif self.strategy == ReconnectStrategy.FIXED_DELAY:
            delay = self.initial_delay
        elif self.strategy == ReconnectStrategy.FIBONACCI:
            delay = self._calculate_fibonacci()
        else:
            delay = self.initial_delay

        # 确保不超过最大延迟
        return min(delay, self.max_delay)

    def _calculate_exponential_backoff(self) -> float:
        """
        计算指数退避延迟

        延迟序列: 1, 2, 4, 8, 16, 32, 60 (max)

        Returns:
            延迟时间（秒）
        """
        delay = self.current_delay
        self.current_delay = min(self.current_delay * 2, self.max_delay)
        return delay

    def _calculate_fibonacci(self) -> float:
        """
        计算斐波那契延迟

        延迟序列: 1, 1, 2, 3, 5, 8, 13, 21, ...

        Returns:
            延迟时间（秒）
        """
        delay = float(self._fib_a)
        self._fib_a, self._fib_b = self._fib_b, self._fib_a + self._fib_b
        return delay

    async def reconnect(self, connect_fn: Callable) -> bool:
        """
        执行重连

        Args:
            connect_fn: 连接函数（异步）

        Returns:
            是否重连成功
        """
        self.current_attempt = 0

        while self.current_attempt < self.max_attempts:
            self.current_attempt += 1
            delay = self.get_next_delay()

            logger.info(
                "尝试重连",
                attempt=self.current_attempt,
                max_attempts=self.max_attempts,
                delay=delay,
                strategy=self.strategy.value,
            )

            await asyncio.sleep(delay)

            try:
                await connect_fn()
                logger.info(
                    "重连成功",
                    attempt=self.current_attempt,
                )

                # 重连成功，重置状态
                self.reset()

                # 调用回调
                if self.on_reconnect:
                    if asyncio.iscoroutinefunction(self.on_reconnect):
                        await self.on_reconnect()
                    else:
                        self.on_reconnect()

                return True

            except Exception as e:
                logger.warning(
                    "重连失败",
                    attempt=self.current_attempt,
                    max_attempts=self.max_attempts,
                    error=str(e),
                )

                if self.current_attempt >= self.max_attempts:
                    logger.error(
                        "达到最大重连次数",
                        max_attempts=self.max_attempts,
                    )

                    # 调用回调
                    if self.on_max_attempts_reached:
                        if asyncio.iscoroutinefunction(self.on_max_attempts_reached):
                            await self.on_max_attempts_reached()
                        else:
                            self.on_max_attempts_reached()

                    return False

        return False

    def should_reconnect(self) -> bool:
        """
        判断是否应该继续重连

        Returns:
            是否应该继续重连
        """
        return self.current_attempt < self.max_attempts
