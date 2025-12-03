"""
交易所抽象基类

定义统一的交易所接口，所有交易所实现必须继承此类
"""
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, Optional

from src.config.constants import ExchangeState
from src.exchanges.base.models import OrderBook, TickerInfo
from src.utils.logger import get_logger

logger = get_logger(__name__)


class BaseExchange(ABC):
    """
    交易所抽象基类

    所有交易所实现必须继承此类并实现抽象方法
    """

    def __init__(self, name: str, config: Dict[str, Any]):
        """
        初始化交易所客户端

        Args:
            name: 交易所名称
            config: 交易所配置
        """
        self.name = name
        self.config = config
        self.state = ExchangeState.DISCONNECTED
        self._callbacks: Dict[str, list[Callable]] = {}
        self._current_orderbook: Optional[OrderBook] = None
        self._ticker_info: Optional[TickerInfo] = None

        logger.info(f"初始化交易所客户端", exchange=name)

    # ========== 连接管理 ==========

    @abstractmethod
    async def connect(self) -> None:
        """
        连接到交易所

        建立 REST API 和 WebSocket 连接
        """
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """
        断开与交易所的连接

        优雅地关闭所有连接
        """
        pass

    def is_connected(self) -> bool:
        """
        检查是否已连接

        Returns:
            是否已连接到交易所
        """
        return self.state in [
            ExchangeState.CONNECTED,
            ExchangeState.SUBSCRIBING,
            ExchangeState.READY,
        ]

    # ========== 订单簿管理 ==========

    @abstractmethod
    async def subscribe_orderbook(self, symbol: str) -> None:
        """
        订阅订单簿

        Args:
            symbol: 交易对符号（如 "BTC"）
        """
        pass

    @abstractmethod
    async def unsubscribe_orderbook(self, symbol: str) -> None:
        """
        取消订阅订单簿

        Args:
            symbol: 交易对符号
        """
        pass

    def get_current_orderbook(self) -> Optional[OrderBook]:
        """
        获取当前缓存的订单簿

        Returns:
            当前订单簿快照，如果没有则返回 None
        """
        return self._current_orderbook

    def get_orderbook(self, symbol: str) -> Optional[OrderBook]:
        """
        获取指定交易对的订单簿

        Args:
            symbol: 交易对符号

        Returns:
            订单簿快照，如果没有或符号不匹配则返回 None
        """
        if self._current_orderbook and self._current_orderbook.symbol == symbol:
            return self._current_orderbook
        return None

    def update_orderbook(self, orderbook: OrderBook) -> None:
        """
        更新当前订单簿

        Args:
            orderbook: 新的订单簿快照
        """
        self._current_orderbook = orderbook

        # 触发订单簿更新事件
        self._emit_event("orderbook_update", orderbook)

    # ========== 交易对信息 ==========

    @abstractmethod
    async def get_ticker_info(self, symbol: str) -> TickerInfo:
        """
        获取交易对信息

        Args:
            symbol: 交易对符号

        Returns:
            交易对信息
        """
        pass

    def get_cached_ticker_info(self) -> Optional[TickerInfo]:
        """
        获取缓存的交易对信息

        Returns:
            交易对信息，如果没有则返回 None
        """
        return self._ticker_info

    def cache_ticker_info(self, ticker_info: TickerInfo) -> None:
        """
        缓存交易对信息

        Args:
            ticker_info: 交易对信息
        """
        self._ticker_info = ticker_info

    # ========== 状态管理 ==========

    def get_state(self) -> ExchangeState:
        """
        获取当前状态

        Returns:
            当前交易所状态
        """
        return self.state

    def set_state(self, state: ExchangeState, reason: Optional[str] = None) -> None:
        """
        设置状态

        Args:
            state: 新状态
            reason: 状态变化原因
        """
        old_state = self.state
        self.state = state

        logger.info(
            "交易所状态变化",
            exchange=self.name,
            old_state=old_state.value,
            new_state=state.value,
            reason=reason,
        )

        # 触发状态变化事件
        self._emit_event("state_changed", {
            "old_state": old_state,
            "new_state": state,
            "reason": reason,
        })

    # ========== 事件系统 ==========

    def register_callback(self, event: str, callback: Callable) -> None:
        """
        注册事件回调

        Args:
            event: 事件名称（如 "orderbook_update", "state_changed", "error"）
            callback: 回调函数
        """
        if event not in self._callbacks:
            self._callbacks[event] = []

        self._callbacks[event].append(callback)

        logger.debug(
            "注册事件回调",
            exchange=self.name,
            event_name=event,
            callback=callback.__name__,
        )

    def unregister_callback(self, event: str, callback: Callable) -> None:
        """
        取消注册事件回调

        Args:
            event: 事件名称
            callback: 回调函数
        """
        if event in self._callbacks:
            try:
                self._callbacks[event].remove(callback)
                logger.debug(
                    "取消注册事件回调",
                    exchange=self.name,
                    event_name=event,
                    callback=callback.__name__,
                )
            except ValueError:
                pass

    def _emit_event(self, event: str, data: Any) -> None:
        """
        触发事件

        Args:
            event: 事件名称
            data: 事件数据
        """
        if event in self._callbacks:
            for callback in self._callbacks[event]:
                try:
                    callback(data)
                except Exception as e:
                    logger.error(
                        "事件回调执行失败",
                        exchange=self.name,
                        event_name=event,
                        error=str(e),
                        exc_info=e,
                    )

    # ========== 工具方法 ==========

    def round_price_to_tick(self, price: float, tick_size: float) -> float:
        """
        将价格舍入到 tick_size

        Args:
            price: 原始价格
            tick_size: 最小价格变动单位

        Returns:
            舍入后的价格
        """
        from decimal import Decimal, ROUND_HALF_UP

        price_dec = Decimal(str(price))
        tick_dec = Decimal(str(tick_size))

        # 舍入到最近的 tick_size
        return float(
            (price_dec / tick_dec).quantize(Decimal('1'), rounding=ROUND_HALF_UP) * tick_dec
        )

    def __repr__(self) -> str:
        """字符串表示"""
        return f"<{self.__class__.__name__}(name='{self.name}', state='{self.state.value}')>"
