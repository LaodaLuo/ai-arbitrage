"""
EdgeX 交易所客户端实现

基于 edgex-python-sdk 实现
"""
import asyncio
import os
from decimal import Decimal
from typing import Any, Dict, Optional

from src.config.constants import ExchangeState
from src.exchanges.base.exchange import BaseExchange
from src.exchanges.base.models import OrderBook, OrderBookLevel, TickerInfo
from src.utils.logger import get_logger

logger = get_logger(__name__)


class EdgeXClient(BaseExchange):
    """
    EdgeX 交易所客户端

    使用官方 edgex-python-sdk
    """

    def __init__(self, config: Dict[str, Any]):
        """
        初始化 EdgeX 客户端

        Args:
            config: 配置字典，应包含以下键：
                - account_id: 账户 ID
                - stark_private_key: STARK 私钥
                - api_url: API 基础 URL
                - ws_url: WebSocket URL
        """
        super().__init__("edgex", config)

        # 提取配置
        self.account_id = config.get("account_id")
        self.stark_private_key = config.get("stark_private_key")
        self.api_url = config.get("api_url", "https://pro.edgex.exchange")
        self.ws_url = config.get("ws_url", "wss://quote.edgex.exchange")

        # 兜底：如果 ws_url 被错误地配置成 http/https，强制回退到默认/环境值
        if self.ws_url.startswith("http://") or self.ws_url.startswith("https://"):
            env_ws = os.getenv("EDGEX_WS_URL")
            self.ws_url = env_ws or "wss://quote.edgex.exchange"

        if not self.account_id or not self.stark_private_key:
            raise ValueError("account_id 和 stark_private_key 是必需的")

        # SDK 客户端（延迟初始化）
        self._sdk_client = None
        self._ws_manager = None

        # WebSocket 任务
        self._ws_task: Optional[asyncio.Task] = None
        self._ws_stop = asyncio.Event()
        self._ws_disconnected = asyncio.Event()

        logger.info(
            "EdgeX 客户端已创建",
            account_id=self.account_id,
            api_url=self.api_url,
        )

    async def connect(self) -> None:
        """连接到 EdgeX"""
        if self.is_connected():
            logger.warning("EdgeX 已连接")
            return

        try:
            self.set_state(ExchangeState.CONNECTING, "开始连接")

            # 初始化 SDK 客户端
            await self._initialize_sdk()

            # 启动 WebSocket 连接
            await self._start_websocket()

            self.set_state(ExchangeState.CONNECTED, "连接成功")
            logger.info("EdgeX 连接成功")

        except Exception as e:
            self.set_state(ExchangeState.ERROR, f"连接失败: {e}")
            logger.error("EdgeX 连接失败", error=str(e), exc_info=e)
            raise

    async def _initialize_sdk(self) -> None:
        """初始化 EdgeX SDK 客户端"""
        try:
            # 动态导入 SDK（避免启动时必须安装）
            from edgex_sdk import Client, WebSocketManager

            # 创建 REST 客户端
            self._sdk_client = Client(
                base_url=self.api_url,
                account_id=int(self.account_id),
                stark_private_key=self.stark_private_key,
            )

            # 创建 WebSocket 管理器（使用官方 SDK）
            self._ws_manager = WebSocketManager(
                base_url=self.ws_url,
                account_id=int(self.account_id),
                stark_pri_key=self.stark_private_key,
            )

            logger.info("EdgeX SDK 初始化成功")

        except ImportError as e:
            raise ImportError(
                "EdgeX SDK 未安装，请运行: pip install -r requirements.txt"
            ) from e

    async def _start_websocket(self) -> None:
        """启动 WebSocket 连接"""
        if self._ws_task and not self._ws_task.done():
            logger.warning("WebSocket 任务已在运行")
            return

        # 设置断开/连接回调
        try:
            private_client = self._ws_manager.get_private_client()

            loop = asyncio.get_running_loop()

            private_client.on_disconnect(
                lambda exc: loop.call_soon_threadsafe(self._ws_disconnected.set)
            )

            private_client.on_connect(
                lambda: logger.info("EdgeX WebSocket 私有连接已建立")
            )

        except Exception as e:
            logger.error("设置 WebSocket 回调失败", error=str(e))

        # 启动 WebSocket 重连任务
        self._ws_task = asyncio.create_task(self._websocket_reconnect_loop())

        # 等待首次连接
        await asyncio.sleep(0.5)

    async def _websocket_reconnect_loop(self) -> None:
        """WebSocket 重连循环（指数退避）"""
        backoff = 1.0
        max_backoff = 60.0

        while not self._ws_stop.is_set():
            try:
                # 连接
                self._ws_manager.connect_private()
                logger.info("EdgeX WebSocket 已连接")
                backoff = 1.0  # 重置退避时间

                # 等待断开或停止信号
                self._ws_disconnected.clear()
                done, _ = await asyncio.wait(
                    {
                        asyncio.create_task(self._ws_stop.wait()),
                        asyncio.create_task(self._ws_disconnected.wait()),
                    },
                    return_when=asyncio.FIRST_COMPLETED,
                )

                if self._ws_stop.is_set():
                    break

                logger.warning("EdgeX WebSocket 断开，准备重连")

            except Exception as e:
                logger.error("EdgeX WebSocket 连接错误", error=str(e), exc_info=e)

            finally:
                # 确保关闭连接
                try:
                    self._ws_manager.disconnect_private()
                except Exception:
                    pass

            # 指数退避
            await asyncio.sleep(backoff)
            backoff = min(max_backoff, backoff * 2)
            logger.info(f"EdgeX WebSocket 重连延迟: {backoff}秒")

        # 清理
        try:
            self._ws_manager.disconnect_private()
        except Exception:
            pass

    async def disconnect(self) -> None:
        """断开与 EdgeX 的连接"""
        try:
            logger.info("断开 EdgeX 连接")

            # 停止 WebSocket
            self._ws_stop.set()
            if self._ws_task:
                await self._ws_task

            # 关闭所有连接
            if self._sdk_client:
                await self._sdk_client.close()

            if self._ws_manager:
                self._ws_manager.disconnect_all()

            self.set_state(ExchangeState.DISCONNECTED, "已断开")
            logger.info("EdgeX 已断开")

        except Exception as e:
            logger.error("断开 EdgeX 失败", error=str(e), exc_info=e)

    async def subscribe_orderbook(self, symbol: str) -> None:
        """
        订阅订单簿

        Args:
            symbol: 交易对符号（如 "BTC"）
        """
        if not self.is_connected():
            raise ConnectionError("EdgeX 未连接")

        try:
            # 获取合约信息
            ticker_info = await self.get_ticker_info(symbol)
            contract_id = ticker_info.contract_id

            if not contract_id:
                raise ValueError(f"无法获取 {symbol} 的合约 ID")

            # 建立公共 WS 连接
            try:
                self._ws_manager.connect_public()
            except Exception as exc:
                logger.error("EdgeX 公共 WebSocket 连接失败", error=str(exc), exc_info=exc)
                raise

            public_client = self._ws_manager.get_public_client()
            if not public_client.conn:
                raise ConnectionError("EdgeX 公共 WebSocket 未建立")

            # SDK 约定频道形如 depth.<contract_id>
            channel = f"depth.{contract_id}"
            public_client.subscribe(channel)

            # 设置订单簿更新处理器
            public_client.on_message("depth", self._handle_orderbook_update)

            self.set_state(ExchangeState.READY, f"已订阅 {symbol} 订单簿")
            logger.info("订阅 EdgeX 订单簿", symbol=symbol, contract_id=contract_id)

        except Exception as e:
            logger.error("订阅 EdgeX 订单簿失败", symbol=symbol, error=str(e), exc_info=e)
            raise

    async def unsubscribe_orderbook(self, symbol: str) -> None:
        """取消订阅订单簿"""
        # EdgeX SDK 会自动管理订阅
        logger.info("取消订阅 EdgeX 订单簿", symbol=symbol)

    def _handle_orderbook_update(self, message: Dict[str, Any]) -> None:
        """
        处理订单簿更新

        Args:
            message: WebSocket 消息
        """
        try:
            data = message.get("data", {})
            contract_id = data.get("contractId")
            bids = data.get("bids", [])
            asks = data.get("asks", [])

            # 转换为标准格式
            bid_levels = [
                OrderBookLevel(price=Decimal(bid["price"]), size=Decimal(bid["volume"]))
                for bid in bids
            ]

            ask_levels = [
                OrderBookLevel(price=Decimal(ask["price"]), size=Decimal(ask["volume"]))
                for ask in asks
            ]

            # 创建订单簿快照
            orderbook = OrderBook(
                exchange="edgex",
                symbol=contract_id,  # 使用合约 ID 作为符号
                bids=bid_levels,
                asks=ask_levels,
                timestamp=float(data.get("timestamp", 0)) / 1000,  # 毫秒转秒
            )

            # 更新缓存
            self.update_orderbook(orderbook)

        except Exception as e:
            logger.error("处理 EdgeX 订单簿更新失败", error=str(e), exc_info=e)

    async def get_ticker_info(self, symbol: str) -> TickerInfo:
        """
        获取交易对信息

        Args:
            symbol: 交易对符号

        Returns:
            交易对信息
        """
        if not self._sdk_client:
            raise ConnectionError("EdgeX 客户端未初始化")

        try:
            # 使用元数据接口获取全部合约信息，然后根据 symbol 过滤
            metadata = await self._sdk_client.get_metadata()
            contracts = metadata.get("data", {}).get("contractList", [])

            if not contracts:
                raise ValueError(f"未找到 {symbol} 的合约信息")

            # 简单匹配：合约名以 symbol 开头（如 BTC -> BTCUSD）
            symbol_upper = symbol.upper()
            contract = next(
                (
                    c
                    for c in contracts
                    if str(c.get("contractName", "")).upper().startswith(symbol_upper)
                    or str(c.get("contractId", "")).upper() == symbol_upper
                ),
                None,
            )

            if not contract:
                # 回退：直接取第一个
                contract = contracts[0]

            ticker_info = TickerInfo(
                exchange="edgex",
                symbol=symbol,
                contract_id=str(contract.get("contractId")),
                tick_size=Decimal(str(contract.get("tickSize", "0.01"))),
                min_size=Decimal(str(contract.get("minOrderSize", "0.001"))),
                base_currency=str(contract.get("contractName", symbol)).upper().removesuffix("USD"),
                quote_currency="USD" if str(contract.get("contractName", "")).upper().endswith("USD") else "",
            )

            # 缓存
            self.cache_ticker_info(ticker_info)

            logger.info("获取 EdgeX 交易对信息", symbol=symbol, contract_id=ticker_info.contract_id)

            return ticker_info

        except Exception as e:
            logger.error("获取 EdgeX 交易对信息失败", symbol=symbol, error=str(e), exc_info=e)
            raise
