"""
速率限制器

使用令牌桶算法实现 API 速率限制
"""
import asyncio
import time
from typing import Optional

from src.config.constants import DEFAULT_RATE_BURST, DEFAULT_RATE_LIMIT
from src.utils.logger import get_logger

logger = get_logger(__name__)


class RateLimiter:
    """
    速率限制器（令牌桶算法）

    令牌桶算法：
    - 以固定速率向桶中添加令牌
    - 请求需要消耗令牌
    - 桶有最大容量（burst）
    - 如果桶满了，新令牌会溢出
    """

    def __init__(
        self,
        rate: int = DEFAULT_RATE_LIMIT,
        burst: int = DEFAULT_RATE_BURST,
    ):
        """
        初始化速率限制器

        Args:
            rate: 每秒令牌数（每秒允许的请求数）
            burst: 桶容量（突发请求容量）
        """
        self.rate = rate
        self.burst = burst
        self.tokens = float(burst)  # 初始时桶是满的
        self.last_update = time.time()
        self.lock = asyncio.Lock()

    def _refill(self) -> None:
        """
        补充令牌

        根据经过的时间补充令牌
        """
        now = time.time()
        elapsed = now - self.last_update

        # 计算应该补充的令牌数
        new_tokens = elapsed * self.rate

        # 更新令牌数（不超过容量）
        self.tokens = min(self.tokens + new_tokens, float(self.burst))
        self.last_update = now

    async def acquire(self, tokens: int = 1) -> None:
        """
        获取令牌（阻塞）

        如果令牌不足，会等待直到有足够的令牌

        Args:
            tokens: 需要的令牌数
        """
        async with self.lock:
            while True:
                self._refill()

                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return

                # 计算需要等待的时间
                needed_tokens = tokens - self.tokens
                wait_time = needed_tokens / self.rate

                # 释放锁，等待一段时间
                await asyncio.sleep(wait_time)

    async def try_acquire(self, tokens: int = 1) -> bool:
        """
        尝试获取令牌（非阻塞）

        Args:
            tokens: 需要的令牌数

        Returns:
            是否成功获取令牌
        """
        async with self.lock:
            self._refill()

            if self.tokens >= tokens:
                self.tokens -= tokens
                return True

            return False

    def get_available_tokens(self) -> float:
        """
        获取当前可用令牌数

        Returns:
            可用令牌数
        """
        self._refill()
        return self.tokens

    def get_wait_time(self, tokens: int = 1) -> float:
        """
        获取需要等待的时间

        Args:
            tokens: 需要的令牌数

        Returns:
            需要等待的时间（秒），如果已有足够令牌则返回 0
        """
        self._refill()

        if self.tokens >= tokens:
            return 0.0

        needed_tokens = tokens - self.tokens
        return needed_tokens / self.rate

    async def __aenter__(self):
        """支持异步上下文管理器"""
        await self.acquire()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器退出"""
        pass


class MultiRateLimiter:
    """
    多速率限制器

    管理多个不同的速率限制器（例如不同的 API 端点）
    """

    def __init__(self):
        self.limiters = {}

    def add_limiter(
        self,
        name: str,
        rate: int = DEFAULT_RATE_LIMIT,
        burst: int = DEFAULT_RATE_BURST,
    ) -> None:
        """
        添加速率限制器

        Args:
            name: 限制器名称
            rate: 每秒令牌数
            burst: 桶容量
        """
        self.limiters[name] = RateLimiter(rate=rate, burst=burst)

    def get_limiter(self, name: str) -> Optional[RateLimiter]:
        """
        获取速率限制器

        Args:
            name: 限制器名称

        Returns:
            速率限制器实例，如果不存在则返回 None
        """
        return self.limiters.get(name)

    async def acquire(self, name: str, tokens: int = 1) -> None:
        """
        从指定限制器获取令牌

        Args:
            name: 限制器名称
            tokens: 需要的令牌数
        """
        limiter = self.get_limiter(name)
        if limiter:
            await limiter.acquire(tokens)
        else:
            logger.warning(f"速率限制器 '{name}' 不存在")

    async def try_acquire(self, name: str, tokens: int = 1) -> bool:
        """
        尝试从指定限制器获取令牌

        Args:
            name: 限制器名称
            tokens: 需要的令牌数

        Returns:
            是否成功获取令牌
        """
        limiter = self.get_limiter(name)
        if limiter:
            return await limiter.try_acquire(tokens)
        else:
            logger.warning(f"速率限制器 '{name}' 不存在")
            return True  # 如果限制器不存在，默认允许请求
