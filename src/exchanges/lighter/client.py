"""
Lighter 交易所客户端实现

基于 lighter-python SDK 实现
"""
import asyncio
from decimal import Decimal
from typing import Any, Dict, Optional

from src.config.constants import ExchangeState
from src.exchanges.base.exchange import BaseExchange
from src.exchanges.base.models import OrderBook, OrderBookLevel, TickerInfo
from src.utils.logger import get_logger

logger = get_logger(__name__)


class LighterClient(BaseExchange):
    """
    Lighter 交易所客户端

    使用官方 lighter-python SDK
    """

    def __init__(self, config: Dict[str, Any]):
        """
        初始化 Lighter 客户端

        Args:
            config: 配置字典，应包含以下键：
                - api_key_private_key: API 密钥私钥
                - account_index: 账户索引
                - api_key_index: API 密钥索引
                - api_url: API 基础 URL
                - ws_url: WebSocket URL
        """
        super().__init__("lighter", config)

        # 提取配置
        self.api_key_private_key = config.get("api_key_private_key")
        self.account_index = config.get("account_index", 0)
        self.api_key_index = config.get("api_key_index", 0)
        self.api_url = config.get("api_url", "https://mainnet.zklighter.elliot.ai")
        self.ws_url = config.get("ws_url", "wss://mainnet.zklighter.elliot.ai/stream")

        if not self.api_key_private_key:
            raise ValueError("api_key_private_key 是必需的")

        # SDK 客户端（延迟初始化）
        self._signer_client = None
        self._api_client = None
        self._ws_manager = None

        # 市场配置
        self._market_id = None
        self._base_multiplier = None
        self._price_multiplier = None

        logger.info(
            "Lighter 客户端已创建",
            account_index=self.account_index,
            api_url=self.api_url,
        )

    async def connect(self) -> None:
        """连接到 Lighter"""
        if self.is_connected():
            logger.warning("Lighter 已连接")
            return

        try:
            self.set_state(ExchangeState.CONNECTING, "开始连接")

            # 初始化 SDK 客户端
            await self._initialize_sdk()

            self.set_state(ExchangeState.CONNECTED, "连接成功")
            logger.info("Lighter 连接成功")

        except Exception as e:
            self.set_state(ExchangeState.ERROR, f"连接失败: {e}")
            logger.error("Lighter 连接失败", error=str(e), exc_info=e)
            raise

    async def _initialize_sdk(self) -> None:
        """初始化 Lighter SDK 客户端"""
        try:
            # 动态导入 SDK（避免启动时必须安装）
            from lighter import ApiClient, Configuration, SignerClient

            # 创建配置 - 使用 API URL 而不是 WebSocket URL
            configuration = Configuration(host=self.api_url)

            # 创建 API 客户端
            self._api_client = ApiClient(configuration)

            # 创建签名客户端
            # SignerClient 会使用 api_client 的 host 来进行 HTTP 请求
            self._signer_client = SignerClient(
                # SDK 里的 url 会被用作 REST host，这里应传基础 API URL
                url=self.api_url,
                private_key=self.api_key_private_key,
                api_key_index=self.api_key_index,
                account_index=self.account_index,
            )

            logger.info("Lighter SDK 初始化成功")

        except ImportError as e:
            raise ImportError(
                "Lighter SDK 未安装，请运行: pip install -r requirements.txt"
            ) from e

    async def disconnect(self) -> None:
        """断开与 Lighter 的连接"""
        try:
            logger.info("断开 Lighter 连接")

            # 关闭 WebSocket（如果已连接）
            if self._ws_manager:
                await self._ws_manager.disconnect()

            # 关闭 API 客户端
            if self._api_client:
                await self._api_client.close()

            self.set_state(ExchangeState.DISCONNECTED, "已断开")
            logger.info("Lighter 已断开")

        except Exception as e:
            logger.error("断开 Lighter 失败", error=str(e), exc_info=e)

    async def subscribe_orderbook(self, symbol: str) -> None:
        """
        订阅订单簿

        Args:
            symbol: 交易对符号（如 "BTC"）
        """
        if not self.is_connected():
            raise ConnectionError("Lighter 未连接")

        try:
            # 获取市场配置
            ticker_info = await self.get_ticker_info(symbol)

            if not self._market_id:
                raise ValueError(f"无法获取 {symbol} 的市场 ID")

            # 初始化 WebSocket 管理器（如果需要）
            if not self._ws_manager:
                await self._initialize_websocket()

            # 订阅订单簿
            await self._ws_manager.subscribe_orderbook(self._market_id)

            self.set_state(ExchangeState.READY, f"已订阅 {symbol} 订单簿")
            logger.info("订阅 Lighter 订单簿", symbol=symbol, market_id=self._market_id)

        except Exception as e:
            logger.error("订阅 Lighter 订单簿失败", symbol=symbol, error=str(e), exc_info=e)
            raise

    async def _initialize_websocket(self) -> None:
        """初始化 WebSocket 管理器"""
        try:
            # 这里应该导入自定义的 WebSocket 管理器
            # 由于原项目使用自定义实现，我们创建一个简化版本
            from src.exchanges.lighter.websocket import LighterWebSocketManager

            self._ws_manager = LighterWebSocketManager(
                url=self.ws_url,
                on_orderbook_update=self._handle_orderbook_update,
            )

            await self._ws_manager.connect()

            logger.info("Lighter WebSocket 初始化成功")

        except Exception as e:
            logger.error("初始化 Lighter WebSocket 失败", error=str(e), exc_info=e)
            raise

    async def unsubscribe_orderbook(self, symbol: str) -> None:
        """取消订阅订单簿"""
        logger.info("取消订阅 Lighter 订单簿", symbol=symbol)

        if self._ws_manager and self._market_id:
            await self._ws_manager.unsubscribe_orderbook(self._market_id)

    def _handle_orderbook_update(self, message: Dict[str, Any]) -> None:
        """
        处理订单簿更新

        Args:
            message: WebSocket 消息
        """
        try:
            # Lighter 订单簿消息格式
            market_id = message.get("market_id")
            bids = message.get("bids", [])
            asks = message.get("asks", [])

            # 转换为标准格式
            bid_levels = [
                OrderBookLevel(
                    price=Decimal(bid["price"]) / Decimal(self._price_multiplier),
                    size=Decimal(bid["size"]) / Decimal(self._base_multiplier),
                )
                for bid in bids
            ]

            ask_levels = [
                OrderBookLevel(
                    price=Decimal(ask["price"]) / Decimal(self._price_multiplier),
                    size=Decimal(ask["size"]) / Decimal(self._base_multiplier),
                )
                for ask in asks
            ]

            # 创建订单簿快照
            orderbook = OrderBook(
                exchange="lighter",
                symbol=str(market_id),
                bids=bid_levels,
                asks=ask_levels,
                timestamp=float(message.get("timestamp", 0)) / 1000,
                sequence=message.get("sequence"),
            )

            # 更新缓存
            self.update_orderbook(orderbook)

        except Exception as e:
            logger.error("处理 Lighter 订单簿更新失败", error=str(e), exc_info=e)

    async def get_ticker_info(self, symbol: str) -> TickerInfo:
        """
        获取交易对信息

        Args:
            symbol: 交易对符号

        Returns:
            交易对信息
        """
        if not self._signer_client:
            raise ConnectionError("Lighter 客户端未初始化")

        try:
            # 获取市场列表
            from lighter import OrderApi

            order_api = OrderApi(self._api_client)
            order_books = await order_api.order_books()

            # 查找匹配的市场
            for market in order_books.order_books:
                if market.symbol == symbol:
                    # 保存市场配置
                    self._market_id = market.market_id
                    self._base_multiplier = pow(10, market.supported_size_decimals)
                    self._price_multiplier = pow(10, market.supported_price_decimals)

                    # 计算 tick_size
                    tick_size = Decimal('1') / Decimal(self._price_multiplier)
                    min_size = Decimal('1') / Decimal(self._base_multiplier)

                    ticker_info = TickerInfo(
                        exchange="lighter",
                        symbol=symbol,
                        contract_id=str(market.market_id),
                        tick_size=tick_size,
                        min_size=min_size,
                        base_currency=symbol,  # Lighter 使用符号作为基础货币
                        quote_currency="USD",
                    )

                    # 缓存
                    self.cache_ticker_info(ticker_info)

                    logger.info(
                        "获取 Lighter 交易对信息",
                        symbol=symbol,
                        market_id=self._market_id,
                        tick_size=float(tick_size),
                    )

                    return ticker_info

            raise ValueError(f"未找到 {symbol} 的市场信息")

        except Exception as e:
            logger.error("获取 Lighter 交易对信息失败", symbol=symbol, error=str(e), exc_info=e)
            raise
