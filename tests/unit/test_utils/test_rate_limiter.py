"""
速率限制器单元测试
"""
import asyncio
import time

import pytest

from src.utils.rate_limiter import RateLimiter


class TestRateLimiter:
    """测试速率限制器"""

    @pytest.mark.asyncio
    async def test_acquire_single_token(self):
        """测试获取单个令牌"""
        limiter = RateLimiter(rate=10, burst=10)

        # 应该立即获得令牌
        start_time = time.time()
        await limiter.acquire(1)
        elapsed = time.time() - start_time

        assert elapsed < 0.1  # 应该几乎立即完成

    @pytest.mark.asyncio
    async def test_acquire_multiple_tokens(self):
        """测试获取多个令牌"""
        limiter = RateLimiter(rate=10, burst=10)

        # 获取 5 个令牌
        await limiter.acquire(5)

        # 剩余令牌应该约为 5
        assert abs(limiter.get_available_tokens() - 5.0) < 0.01

    @pytest.mark.asyncio
    async def test_acquire_exceeds_burst(self):
        """测试获取超过容量的令牌（会等待）"""
        limiter = RateLimiter(rate=10, burst=10)

        # 先消耗所有令牌
        await limiter.acquire(10)

        # 再获取 5 个令牌，需要等待
        start_time = time.time()
        await limiter.acquire(5)
        elapsed = time.time() - start_time

        # 应该等待约 0.5 秒（5个令牌 / 10令牌每秒）
        assert 0.4 < elapsed < 0.6

    @pytest.mark.asyncio
    async def test_try_acquire_success(self):
        """测试非阻塞获取成功"""
        limiter = RateLimiter(rate=10, burst=10)

        result = await limiter.try_acquire(5)

        assert result is True
        assert abs(limiter.get_available_tokens() - 5.0) < 0.01

    @pytest.mark.asyncio
    async def test_try_acquire_fail(self):
        """测试非阻塞获取失败"""
        limiter = RateLimiter(rate=10, burst=10)

        # 先消耗所有令牌
        await limiter.acquire(10)

        # 尝试获取更多令牌应该失败
        result = await limiter.try_acquire(1)

        assert result is False

    @pytest.mark.asyncio
    async def test_token_refill(self):
        """测试令牌补充"""
        limiter = RateLimiter(rate=10, burst=10)

        # 消耗所有令牌
        await limiter.acquire(10)
        assert abs(limiter.get_available_tokens() - 0.0) < 0.01

        # 等待 0.5 秒，应该补充 5 个令牌
        await asyncio.sleep(0.5)
        tokens = limiter.get_available_tokens()

        # 由于时间精度问题，允许一定误差
        assert 4.5 < tokens < 5.5

    @pytest.mark.asyncio
    async def test_get_wait_time(self):
        """测试获取等待时间"""
        limiter = RateLimiter(rate=10, burst=10)

        # 消耗所有令牌
        await limiter.acquire(10)

        # 获取需要 5 个令牌的等待时间
        wait_time = limiter.get_wait_time(5)

        # 应该是 0.5 秒
        assert 0.4 < wait_time < 0.6

    @pytest.mark.asyncio
    async def test_context_manager(self):
        """测试异步上下文管理器"""
        limiter = RateLimiter(rate=10, burst=10)

        async with limiter:
            # 应该成功进入上下文
            pass

        # 应该消耗 1 个令牌
        assert abs(limiter.get_available_tokens() - 9.0) < 0.01
