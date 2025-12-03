"""
订单簿管理器

负责管理多个交易所的订单簿数据
"""
import time
from typing import Dict, Optional

from src.exchanges.base.exchange import BaseExchange
from src.exchanges.base.models import OrderBook
from src.utils.logger import get_logger

logger = get_logger(__name__)


class OrderBookManager:
    """
    订单簿管理器

    负责管理和同步多个交易所的订单簿数据
    """

    def __init__(self, max_age: float = 5.0):
        """
        初始化订单簿管理器

        Args:
            max_age: 订单簿最大年龄（秒），超过此时间认为数据过期
        """
        self.max_age = max_age

        # 订单簿缓存：{exchange_name: {symbol: OrderBook}}
        self._orderbooks: Dict[str, Dict[str, OrderBook]] = {}

        # 交易所实例：{exchange_name: BaseExchange}
        self._exchanges: Dict[str, BaseExchange] = {}

        logger.info("初始化订单簿管理器", max_age=max_age)

    def register_exchange(self, exchange: BaseExchange) -> None:
        """
        注册交易所

        Args:
            exchange: 交易所实例
        """
        exchange_name = exchange.name

        if exchange_name in self._exchanges:
            logger.warning("交易所已注册", exchange=exchange_name)
            return

        # 保存交易所实例
        self._exchanges[exchange_name] = exchange
        self._orderbooks[exchange_name] = {}

        # 注册订单簿更新回调
        exchange.register_callback("orderbook_update", self._on_orderbook_update)

        logger.info("注册交易所", exchange=exchange_name)

    def unregister_exchange(self, exchange_name: str) -> None:
        """
        取消注册交易所

        Args:
            exchange_name: 交易所名称
        """
        if exchange_name not in self._exchanges:
            logger.warning("交易所未注册", exchange=exchange_name)
            return

        # 移除交易所
        del self._exchanges[exchange_name]
        del self._orderbooks[exchange_name]

        logger.info("取消注册交易所", exchange=exchange_name)

    def _on_orderbook_update(self, orderbook: OrderBook) -> None:
        """
        订单簿更新回调

        Args:
            orderbook: 新的订单簿数据
        """
        exchange_name = orderbook.exchange
        symbol = orderbook.symbol

        # 更新缓存
        if exchange_name not in self._orderbooks:
            self._orderbooks[exchange_name] = {}

        self._orderbooks[exchange_name][symbol] = orderbook

        logger.debug(
            "订单簿更新",
            exchange=exchange_name,
            symbol=symbol,
            best_bid=float(orderbook.best_bid) if orderbook.best_bid else None,
            best_ask=float(orderbook.best_ask) if orderbook.best_ask else None,
        )

    def get_orderbook(
        self, exchange_name: str, symbol: str
    ) -> Optional[OrderBook]:
        """
        获取订单簿

        Args:
            exchange_name: 交易所名称
            symbol: 交易对符号

        Returns:
            订单簿数据，如果不存在或过期则返回 None
        """
        if exchange_name not in self._orderbooks:
            logger.debug("交易所未注册", exchange=exchange_name)
            return None

        if symbol not in self._orderbooks[exchange_name]:
            logger.debug(
                "交易对订单簿不存在",
                exchange=exchange_name,
                symbol=symbol,
            )
            return None

        orderbook = self._orderbooks[exchange_name][symbol]

        # 检查数据是否过期
        if self._is_orderbook_stale(orderbook):
            logger.warning(
                "订单簿数据过期",
                exchange=exchange_name,
                symbol=symbol,
                age=time.time() - orderbook.timestamp,
            )
            return None

        return orderbook

    def get_all_orderbooks(self, symbol: str) -> Dict[str, OrderBook]:
        """
        获取所有交易所的订单簿

        Args:
            symbol: 交易对符号

        Returns:
            字典 {exchange_name: OrderBook}
        """
        orderbooks = {}

        for exchange_name in self._orderbooks:
            orderbook = self.get_orderbook(exchange_name, symbol)
            if orderbook:
                orderbooks[exchange_name] = orderbook

        return orderbooks

    def _is_orderbook_stale(self, orderbook: OrderBook) -> bool:
        """
        检查订单簿是否过期

        Args:
            orderbook: 订单簿数据

        Returns:
            是否过期
        """
        age = time.time() - orderbook.timestamp
        return age > self.max_age

    def is_ready(self, exchange_name: str, symbol: str) -> bool:
        """
        检查指定交易所的订单簿是否就绪

        Args:
            exchange_name: 交易所名称
            symbol: 交易对符号

        Returns:
            是否就绪
        """
        orderbook = self.get_orderbook(exchange_name, symbol)
        return orderbook is not None

    def are_all_ready(self, symbol: str) -> bool:
        """
        检查所有注册交易所的订单簿是否都就绪

        Args:
            symbol: 交易对符号

        Returns:
            是否都就绪
        """
        for exchange_name in self._exchanges:
            if not self.is_ready(exchange_name, symbol):
                return False
        return True

    def get_registered_exchanges(self) -> list:
        """
        获取已注册的交易所列表

        Returns:
            交易所名称列表
        """
        return list(self._exchanges.keys())

    def clear_cache(self, exchange_name: Optional[str] = None) -> None:
        """
        清除订单簿缓存

        Args:
            exchange_name: 交易所名称（可选），如果不指定则清除所有
        """
        if exchange_name:
            if exchange_name in self._orderbooks:
                self._orderbooks[exchange_name].clear()
                logger.info("清除订单簿缓存", exchange=exchange_name)
        else:
            for name in self._orderbooks:
                self._orderbooks[name].clear()
            logger.info("清除所有订单簿缓存")

    def get_sync_status(self, symbol: str) -> Dict[str, bool]:
        """
        获取所有交易所的同步状态

        Args:
            symbol: 交易对符号

        Returns:
            字典 {exchange_name: is_ready}
        """
        status = {}
        for exchange_name in self._exchanges:
            status[exchange_name] = self.is_ready(exchange_name, symbol)
        return status

    def get_orderbook_ages(self, symbol: str) -> Dict[str, float]:
        """
        获取所有订单簿的年龄

        Args:
            symbol: 交易对符号

        Returns:
            字典 {exchange_name: age_seconds}
        """
        ages = {}
        for exchange_name in self._exchanges:
            orderbook = self.get_orderbook(exchange_name, symbol)
            if orderbook:
                ages[exchange_name] = time.time() - orderbook.timestamp
            else:
                ages[exchange_name] = -1.0  # -1 表示不存在
        return ages
