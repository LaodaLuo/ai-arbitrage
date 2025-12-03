"""
交易所数据模型

定义统一的数据结构，用于所有交易所
"""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import List, Optional


@dataclass
class OrderBookLevel:
    """
    订单簿价格档位

    Attributes:
        price: 价格
        size: 数量
    """
    price: Decimal
    size: Decimal

    def __post_init__(self):
        """确保使用 Decimal 类型"""
        if not isinstance(self.price, Decimal):
            self.price = Decimal(str(self.price))
        if not isinstance(self.size, Decimal):
            self.size = Decimal(str(self.size))


@dataclass
class OrderBook:
    """
    订单簿快照

    Attributes:
        exchange: 交易所名称
        symbol: 交易对符号
        bids: 买单列表（价格降序）
        asks: 卖单列表（价格升序）
        timestamp: 时间戳（Unix 时间，秒）
        sequence: 序列号（用于验证消息顺序，可选）
    """
    exchange: str
    symbol: str
    bids: List[OrderBookLevel] = field(default_factory=list)
    asks: List[OrderBookLevel] = field(default_factory=list)
    timestamp: float = 0.0
    sequence: Optional[int] = None

    @property
    def best_bid(self) -> Optional[Decimal]:
        """
        最佳买价（买一价）

        Returns:
            最佳买价，如果没有买单则返回 None
        """
        return self.bids[0].price if self.bids else None

    @property
    def best_ask(self) -> Optional[Decimal]:
        """
        最佳卖价（卖一价）

        Returns:
            最佳卖价，如果没有卖单则返回 None
        """
        return self.asks[0].price if self.asks else None

    @property
    def spread(self) -> Optional[Decimal]:
        """
        买卖价差

        Returns:
            价差（卖一价 - 买一价），如果数据不完整则返回 None
        """
        if self.best_bid and self.best_ask:
            return self.best_ask - self.best_bid
        return None

    @property
    def mid_price(self) -> Optional[Decimal]:
        """
        中间价（买一价和卖一价的平均值）

        Returns:
            中间价，如果数据不完整则返回 None
        """
        if self.best_bid and self.best_ask:
            return (self.best_bid + self.best_ask) / Decimal('2')
        return None

    @property
    def spread_pct(self) -> Optional[Decimal]:
        """
        价差百分比（相对于中间价）

        Returns:
            价差百分比，如果数据不完整则返回 None
        """
        if self.spread and self.mid_price and self.mid_price > 0:
            return (self.spread / self.mid_price) * Decimal('100')
        return None

    def is_valid(self) -> bool:
        """
        检查订单簿是否有效

        Returns:
            订单簿是否包含有效的买卖价
        """
        return self.best_bid is not None and self.best_ask is not None

    def get_total_bid_size(self, max_levels: int = 10) -> Decimal:
        """
        获取买单总量（前 N 档）

        Args:
            max_levels: 最多统计多少档

        Returns:
            买单总量
        """
        return sum(
            level.size for level in self.bids[:max_levels]
        )

    def get_total_ask_size(self, max_levels: int = 10) -> Decimal:
        """
        获取卖单总量（前 N 档）

        Args:
            max_levels: 最多统计多少档

        Returns:
            卖单总量
        """
        return sum(
            level.size for level in self.asks[:max_levels]
        )


@dataclass
class TickerInfo:
    """
    交易对信息

    Attributes:
        exchange: 交易所名称
        symbol: 交易对符号
        contract_id: 合约 ID（如果适用）
        tick_size: 最小价格变动单位
        min_size: 最小交易量
        max_size: 最大交易量（可选）
        base_currency: 基础货币（如 BTC）
        quote_currency: 计价货币（如 USD）
    """
    exchange: str
    symbol: str
    contract_id: Optional[str] = None
    tick_size: Decimal = Decimal('0.01')
    min_size: Decimal = Decimal('0.001')
    max_size: Optional[Decimal] = None
    base_currency: str = ""
    quote_currency: str = ""

    def __post_init__(self):
        """确保使用 Decimal 类型"""
        if not isinstance(self.tick_size, Decimal):
            self.tick_size = Decimal(str(self.tick_size))
        if not isinstance(self.min_size, Decimal):
            self.min_size = Decimal(str(self.min_size))
        if self.max_size and not isinstance(self.max_size, Decimal):
            self.max_size = Decimal(str(self.max_size))

    def round_price(self, price: Decimal) -> Decimal:
        """
        将价格舍入到 tick_size

        Args:
            price: 原始价格

        Returns:
            舍入后的价格
        """
        if not isinstance(price, Decimal):
            price = Decimal(str(price))

        # 舍入到最近的 tick_size
        return (price / self.tick_size).quantize(Decimal('1')) * self.tick_size

    def validate_size(self, size: Decimal) -> bool:
        """
        验证交易量是否有效

        Args:
            size: 交易量

        Returns:
            交易量是否在允许范围内
        """
        if not isinstance(size, Decimal):
            size = Decimal(str(size))

        if size < self.min_size:
            return False

        if self.max_size and size > self.max_size:
            return False

        return True


@dataclass
class Trade:
    """
    成交记录

    Attributes:
        exchange: 交易所名称
        symbol: 交易对符号
        trade_id: 成交 ID
        price: 成交价格
        size: 成交数量
        side: 方向（buy/sell）
        timestamp: 时间戳
    """
    exchange: str
    symbol: str
    trade_id: str
    price: Decimal
    size: Decimal
    side: str  # "buy" or "sell"
    timestamp: float

    def __post_init__(self):
        """确保使用 Decimal 类型"""
        if not isinstance(self.price, Decimal):
            self.price = Decimal(str(self.price))
        if not isinstance(self.size, Decimal):
            self.size = Decimal(str(self.size))
