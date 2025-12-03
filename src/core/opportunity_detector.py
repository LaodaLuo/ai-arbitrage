"""
套利机会检测器

负责检测跨交易所的套利机会
"""
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from src.config.constants import OpportunityType
from src.exchanges.base.models import OrderBook
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ArbitrageOpportunity:
    """
    套利机会数据类
    """

    # 唯一标识
    opportunity_id: str

    # 时间戳
    timestamp: float

    # 机会类型
    opportunity_type: OpportunityType

    # 做市商交易所（提供流动性的一方）
    maker_exchange: str

    # 吃单交易所（获取流动性的一方）
    taker_exchange: str

    # 交易对符号
    symbol: str

    # 做市商价格（买入或卖出价）
    maker_price: Decimal

    # 吃单价格（卖出或买入价）
    taker_price: Decimal

    # 价差（绝对值）
    spread: Decimal

    # 价差百分比
    spread_pct: float

    # 做市商可用数量
    maker_size: Decimal

    # 吃单可用数量
    taker_size: Decimal

    # 可交易数量（两者较小值）
    tradable_size: Decimal

    # 预估利润（考虑手续费前）
    estimated_profit: Decimal

    # 预估利润率
    estimated_profit_pct: float

    # 做市商订单簿快照（可选，用于详细分析）
    maker_orderbook: Optional[OrderBook] = None

    # 吃单订单簿快照（可选）
    taker_orderbook: Optional[OrderBook] = None

    def __str__(self) -> str:
        """字符串表示"""
        return (
            f"[{self.opportunity_type.value}] "
            f"{self.symbol}: "
            f"{self.maker_exchange}@{self.maker_price} -> "
            f"{self.taker_exchange}@{self.taker_price}, "
            f"spread={self.spread_pct:.2f}%, "
            f"size={self.tradable_size}, "
            f"profit={self.estimated_profit}"
        )


class OpportunityDetector:
    """
    套利机会检测器

    负责分析两个交易所的订单簿，检测套利机会
    """

    def __init__(
        self,
        long_threshold: float = 10.0,
        short_threshold: float = 10.0,
        min_profit_pct: float = 0.1,
        min_size: float = 0.001,
        maker_fee: float = 0.0,
        taker_fee: float = 0.05,
    ):
        """
        初始化机会检测器

        Args:
            long_threshold: 做多阈值（价差，单位：美元）
            short_threshold: 做空阈值（价差，单位：美元）
            min_profit_pct: 最小利润率（百分比）
            min_size: 最小交易数量
            maker_fee: 做市商手续费率（百分比）
            taker_fee: 吃单手续费率（百分比）
        """
        self.long_threshold = Decimal(str(long_threshold))
        self.short_threshold = Decimal(str(short_threshold))
        self.min_profit_pct = min_profit_pct
        self.min_size = Decimal(str(min_size))
        self.maker_fee = Decimal(str(maker_fee)) / Decimal("100")
        self.taker_fee = Decimal(str(taker_fee)) / Decimal("100")

        logger.info(
            "初始化机会检测器",
            long_threshold=float(self.long_threshold),
            short_threshold=float(self.short_threshold),
            min_profit_pct=self.min_profit_pct,
            min_size=float(self.min_size),
            maker_fee=float(self.maker_fee * 100),
            taker_fee=float(self.taker_fee * 100),
        )

    def detect(
        self,
        exchange1_name: str,
        exchange1_orderbook: OrderBook,
        exchange2_name: str,
        exchange2_orderbook: OrderBook,
    ) -> Optional[ArbitrageOpportunity]:
        """
        检测套利机会

        Args:
            exchange1_name: 交易所1名称
            exchange1_orderbook: 交易所1订单簿
            exchange2_name: 交易所2名称
            exchange2_orderbook: 交易所2订单簿

        Returns:
            套利机会（如果存在），否则返回 None
        """
        # 数据有效性检查
        if not self._validate_orderbooks(exchange1_orderbook, exchange2_orderbook):
            return None

        # 检测做多机会（exchange1 做市，exchange2 吃单）
        long_opportunity = self._detect_long_opportunity(
            maker_exchange=exchange1_name,
            maker_orderbook=exchange1_orderbook,
            taker_exchange=exchange2_name,
            taker_orderbook=exchange2_orderbook,
        )

        # 检测做空机会（exchange2 做市，exchange1 吃单）
        short_opportunity = self._detect_short_opportunity(
            maker_exchange=exchange2_name,
            maker_orderbook=exchange2_orderbook,
            taker_exchange=exchange1_name,
            taker_orderbook=exchange1_orderbook,
        )

        # 返回最佳机会（如果存在）
        opportunities = [opp for opp in [long_opportunity, short_opportunity] if opp]

        if not opportunities:
            return None

        # 选择利润率最高的机会
        best_opportunity = max(opportunities, key=lambda opp: opp.estimated_profit_pct)

        logger.debug(
            "检测到套利机会",
            opportunity_id=best_opportunity.opportunity_id,
            opportunity_type=best_opportunity.opportunity_type.value,
            spread_pct=best_opportunity.spread_pct,
            profit_pct=best_opportunity.estimated_profit_pct,
        )

        return best_opportunity

    def _validate_orderbooks(
        self, orderbook1: OrderBook, orderbook2: OrderBook
    ) -> bool:
        """
        验证订单簿数据有效性

        Args:
            orderbook1: 订单簿1
            orderbook2: 订单簿2

        Returns:
            是否有效
        """
        # 检查订单簿是否为空
        if not orderbook1.bids or not orderbook1.asks:
            logger.warning("订单簿1为空", exchange=orderbook1.exchange)
            return False

        if not orderbook2.bids or not orderbook2.asks:
            logger.warning("订单簿2为空", exchange=orderbook2.exchange)
            return False

        # 检查最佳价格是否存在
        if orderbook1.best_bid is None or orderbook1.best_ask is None:
            logger.warning("订单簿1缺少最佳价格", exchange=orderbook1.exchange)
            return False

        if orderbook2.best_bid is None or orderbook2.best_ask is None:
            logger.warning("订单簿2缺少最佳价格", exchange=orderbook2.exchange)
            return False

        # 检查价差是否合理（买价应该小于卖价）
        if orderbook1.best_bid >= orderbook1.best_ask:
            logger.warning(
                "订单簿1价差异常",
                exchange=orderbook1.exchange,
                bid=float(orderbook1.best_bid),
                ask=float(orderbook1.best_ask),
            )
            return False

        if orderbook2.best_bid >= orderbook2.best_ask:
            logger.warning(
                "订单簿2价差异常",
                exchange=orderbook2.exchange,
                bid=float(orderbook2.best_bid),
                ask=float(orderbook2.best_ask),
            )
            return False

        return True

    def _detect_long_opportunity(
        self,
        maker_exchange: str,
        maker_orderbook: OrderBook,
        taker_exchange: str,
        taker_orderbook: OrderBook,
    ) -> Optional[ArbitrageOpportunity]:
        """
        检测做多机会

        做多逻辑：
        - 在 maker 交易所买入（maker bid）
        - 在 taker 交易所卖出（taker ask）
        - 条件：taker_bid > maker_ask + long_threshold

        Args:
            maker_exchange: 做市商交易所名称
            maker_orderbook: 做市商订单簿
            taker_exchange: 吃单交易所名称
            taker_orderbook: 吃单订单簿

        Returns:
            套利机会（如果存在）
        """
        # 获取价格
        maker_ask = maker_orderbook.best_ask  # 在 maker 买入的价格
        taker_bid = taker_orderbook.best_bid  # 在 taker 卖出的价格

        # 计算价差
        spread = taker_bid - maker_ask

        # 检查是否满足阈值
        if spread < self.long_threshold:
            return None

        # 获取可交易数量
        maker_size = maker_orderbook.asks[0].size
        taker_size = taker_orderbook.bids[0].size
        tradable_size = min(maker_size, taker_size)

        # 检查最小交易量
        if tradable_size < self.min_size:
            return None

        # 计算利润（扣除手续费）
        buy_cost = maker_ask * tradable_size * (Decimal("1") + self.maker_fee)
        sell_revenue = taker_bid * tradable_size * (Decimal("1") - self.taker_fee)
        estimated_profit = sell_revenue - buy_cost
        estimated_profit_pct = float(estimated_profit / buy_cost * Decimal("100"))

        # 检查最小利润率
        if estimated_profit_pct < self.min_profit_pct:
            return None

        # 创建机会对象
        opportunity = ArbitrageOpportunity(
            opportunity_id=self._generate_opportunity_id(),
            timestamp=time.time(),
            opportunity_type=OpportunityType.LONG_MAKER,
            maker_exchange=maker_exchange,
            taker_exchange=taker_exchange,
            symbol=maker_orderbook.symbol,
            maker_price=maker_ask,
            taker_price=taker_bid,
            spread=spread,
            spread_pct=float(spread / maker_ask * Decimal("100")),
            maker_size=maker_size,
            taker_size=taker_size,
            tradable_size=tradable_size,
            estimated_profit=estimated_profit,
            estimated_profit_pct=estimated_profit_pct,
            maker_orderbook=maker_orderbook,
            taker_orderbook=taker_orderbook,
        )

        return opportunity

    def _detect_short_opportunity(
        self,
        maker_exchange: str,
        maker_orderbook: OrderBook,
        taker_exchange: str,
        taker_orderbook: OrderBook,
    ) -> Optional[ArbitrageOpportunity]:
        """
        检测做空机会

        做空逻辑：
        - 在 maker 交易所卖出（maker ask）
        - 在 taker 交易所买入（taker bid）
        - 条件：maker_bid > taker_ask + short_threshold

        Args:
            maker_exchange: 做市商交易所名称
            maker_orderbook: 做市商订单簿
            taker_exchange: 吃单交易所名称
            taker_orderbook: 吃单订单簿

        Returns:
            套利机会（如果存在）
        """
        # 获取价格
        maker_bid = maker_orderbook.best_bid  # 在 maker 卖出的价格
        taker_ask = taker_orderbook.best_ask  # 在 taker 买入的价格

        # 计算价差
        spread = maker_bid - taker_ask

        # 检查是否满足阈值
        if spread < self.short_threshold:
            return None

        # 获取可交易数量
        maker_size = maker_orderbook.bids[0].size
        taker_size = taker_orderbook.asks[0].size
        tradable_size = min(maker_size, taker_size)

        # 检查最小交易量
        if tradable_size < self.min_size:
            return None

        # 计算利润（扣除手续费）
        sell_revenue = maker_bid * tradable_size * (Decimal("1") - self.maker_fee)
        buy_cost = taker_ask * tradable_size * (Decimal("1") + self.taker_fee)
        estimated_profit = sell_revenue - buy_cost
        estimated_profit_pct = float(estimated_profit / buy_cost * Decimal("100"))

        # 检查最小利润率
        if estimated_profit_pct < self.min_profit_pct:
            return None

        # 创建机会对象
        opportunity = ArbitrageOpportunity(
            opportunity_id=self._generate_opportunity_id(),
            timestamp=time.time(),
            opportunity_type=OpportunityType.SHORT_MAKER,
            maker_exchange=maker_exchange,
            taker_exchange=taker_exchange,
            symbol=maker_orderbook.symbol,
            maker_price=maker_bid,
            taker_price=taker_ask,
            spread=spread,
            spread_pct=float(spread / taker_ask * Decimal("100")),
            maker_size=maker_size,
            taker_size=taker_size,
            tradable_size=tradable_size,
            estimated_profit=estimated_profit,
            estimated_profit_pct=estimated_profit_pct,
            maker_orderbook=maker_orderbook,
            taker_orderbook=taker_orderbook,
        )

        return opportunity

    def _generate_opportunity_id(self) -> str:
        """
        生成唯一的机会 ID

        Returns:
            UUID 字符串
        """
        return str(uuid.uuid4())

    def update_config(
        self,
        long_threshold: Optional[float] = None,
        short_threshold: Optional[float] = None,
        min_profit_pct: Optional[float] = None,
        min_size: Optional[float] = None,
    ) -> None:
        """
        更新检测器配置

        Args:
            long_threshold: 做多阈值
            short_threshold: 做空阈值
            min_profit_pct: 最小利润率
            min_size: 最小交易数量
        """
        if long_threshold is not None:
            self.long_threshold = Decimal(str(long_threshold))
            logger.info("更新做多阈值", long_threshold=float(self.long_threshold))

        if short_threshold is not None:
            self.short_threshold = Decimal(str(short_threshold))
            logger.info("更新做空阈值", short_threshold=float(self.short_threshold))

        if min_profit_pct is not None:
            self.min_profit_pct = min_profit_pct
            logger.info("更新最小利润率", min_profit_pct=self.min_profit_pct)

        if min_size is not None:
            self.min_size = Decimal(str(min_size))
            logger.info("更新最小交易数量", min_size=float(self.min_size))
