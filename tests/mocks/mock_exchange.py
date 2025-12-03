"""
Mock 交易所实现

用于测试的模拟交易所
"""
import asyncio
import time
from decimal import Decimal
from typing import Any, Dict, Optional

from src.config.constants import ExchangeState
from src.exchanges.base.exchange import BaseExchange
from src.exchanges.base.models import OrderBook, OrderBookLevel, TickerInfo


class MockExchange(BaseExchange):
    """
    Mock 交易所

    用于测试的模拟交易所实现
    """

    def __init__(self, name: str = "mock", config: Optional[Dict[str, Any]] = None):
        """
        初始化 Mock 交易所

        Args:
            name: 交易所名称
            config: 配置（可选）
        """
        super().__init__(name, config or {})

        # 模拟状态
        self._connected = False
        self._subscribed_symbols = set()

        # 模拟订单簿数据
        self._mock_orderbook: Optional[OrderBook] = None

        # 模拟交易对信息
        self._mock_ticker_info: Optional[TickerInfo] = None

        # 延迟模拟（毫秒）
        self.connection_delay = 0.1
        self.api_delay = 0.05

    async def connect(self) -> None:
        """连接到 Mock 交易所"""
        if self._connected:
            return

        self.set_state(ExchangeState.CONNECTING, "开始连接")

        # 模拟连接延迟
        await asyncio.sleep(self.connection_delay)

        self._connected = True
        self.set_state(ExchangeState.CONNECTED, "连接成功")

    async def disconnect(self) -> None:
        """断开连接"""
        self._connected = False
        self._subscribed_symbols.clear()
        self.set_state(ExchangeState.DISCONNECTED, "已断开")

    async def subscribe_orderbook(self, symbol: str) -> None:
        """
        订阅订单簿

        Args:
            symbol: 交易对符号
        """
        if not self._connected:
            raise ConnectionError("Mock 交易所未连接")

        # 模拟 API 延迟
        await asyncio.sleep(self.api_delay)

        self._subscribed_symbols.add(symbol)
        self.set_state(ExchangeState.READY, f"已订阅 {symbol}")

        # 如果已经有模拟数据，立即触发更新
        if self._mock_orderbook:
            self.update_orderbook(self._mock_orderbook)

    async def unsubscribe_orderbook(self, symbol: str) -> None:
        """取消订阅订单簿"""
        self._subscribed_symbols.discard(symbol)

    async def get_ticker_info(self, symbol: str) -> TickerInfo:
        """
        获取交易对信息

        Args:
            symbol: 交易对符号

        Returns:
            交易对信息
        """
        if not self._connected:
            raise ConnectionError("Mock 交易所未连接")

        # 模拟 API 延迟
        await asyncio.sleep(self.api_delay)

        # 返回模拟数据或创建默认数据
        if self._mock_ticker_info:
            return self._mock_ticker_info

        ticker_info = TickerInfo(
            exchange=self.name,
            symbol=symbol,
            contract_id=f"{symbol}_PERP",
            tick_size=Decimal("0.5"),
            min_size=Decimal("0.001"),
            base_currency=symbol,
            quote_currency="USD",
        )

        self.cache_ticker_info(ticker_info)
        return ticker_info

    # ========== 测试辅助方法 ==========

    def inject_orderbook(self, orderbook: OrderBook) -> None:
        """
        注入订单簿数据

        Args:
            orderbook: 要注入的订单簿
        """
        self._mock_orderbook = orderbook

        # 如果已经订阅，立即触发更新
        if orderbook.symbol in self._subscribed_symbols:
            self.update_orderbook(orderbook)

    def inject_ticker_info(self, ticker_info: TickerInfo) -> None:
        """
        注入交易对信息

        Args:
            ticker_info: 要注入的交易对信息
        """
        self._mock_ticker_info = ticker_info

    def create_sample_orderbook(
        self,
        symbol: str,
        best_bid: float = 95000.0,
        best_ask: float = 95010.0,
        depth: int = 5,
    ) -> OrderBook:
        """
        创建样本订单簿

        Args:
            symbol: 交易对符号
            best_bid: 最佳买价
            best_ask: 最佳卖价
            depth: 深度（档位数）

        Returns:
            样本订单簿
        """
        bid_levels = []
        for i in range(depth):
            price = Decimal(str(best_bid - i * 0.5))
            size = Decimal(str(0.1 * (i + 1)))
            bid_levels.append(OrderBookLevel(price=price, size=size))

        ask_levels = []
        for i in range(depth):
            price = Decimal(str(best_ask + i * 0.5))
            size = Decimal(str(0.1 * (i + 1)))
            ask_levels.append(OrderBookLevel(price=price, size=size))

        orderbook = OrderBook(
            exchange=self.name,
            symbol=symbol,
            bids=bid_levels,
            asks=ask_levels,
            timestamp=time.time(),
        )

        return orderbook

    def set_connection_delay(self, delay: float) -> None:
        """
        设置连接延迟

        Args:
            delay: 延迟时间（秒）
        """
        self.connection_delay = delay

    def set_api_delay(self, delay: float) -> None:
        """
        设置 API 延迟

        Args:
            delay: 延迟时间（秒）
        """
        self.api_delay = delay

    def simulate_disconnect(self) -> None:
        """模拟断开连接"""
        self._connected = False
        self.set_state(ExchangeState.ERROR, "模拟断开")

    def simulate_reconnect(self) -> None:
        """模拟重新连接"""
        self._connected = True
        self.set_state(ExchangeState.CONNECTED, "模拟重连成功")

    def is_subscribed(self, symbol: str) -> bool:
        """
        检查是否已订阅符号

        Args:
            symbol: 交易对符号

        Returns:
            是否已订阅
        """
        return symbol in self._subscribed_symbols

    def get_subscribed_symbols(self) -> set:
        """
        获取已订阅的符号列表

        Returns:
            已订阅的符号集合
        """
        return self._subscribed_symbols.copy()
