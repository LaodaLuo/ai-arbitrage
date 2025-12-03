"""
套利引擎

主控制器，负责协调所有组件
"""
import asyncio
import signal
import time
from typing import Callable, Dict, List, Optional

from src.config.constants import EngineState
from src.config.settings import Settings
from src.core.opportunity_detector import ArbitrageOpportunity, OpportunityDetector
from src.core.order_book_manager import OrderBookManager
from src.core.state_machine import EngineStateMachine, StateTransition
from src.data.storage import CSVStorage, OpportunityStorage
from src.exchanges.base.exchange import BaseExchange
from src.monitoring.health_check import HealthChecker, HealthStatus
from src.monitoring.metrics import MetricsCollector
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ArbitrageEngine:
    """
    套利引擎

    主控制器，负责：
    - 管理交易所连接
    - 检测套利机会
    - 记录机会数据
    - 健康检查
    """

    def __init__(
        self,
        settings: Settings,
        storage: Optional[OpportunityStorage] = None,
        metrics_collector: Optional[MetricsCollector] = None,
        health_checker: Optional[HealthChecker] = None,
    ):
        """
        初始化引擎

        Args:
            settings: 配置对象
            storage: 数据存储（可选）
            metrics_collector: 指标收集器（可选）
            health_checker: 健康检查器（可选）
        """
        self.settings = settings

        # 核心组件
        self.state_machine = EngineStateMachine()
        self.orderbook_manager = OrderBookManager(
            max_age=settings.trading.orderbook_max_age
        )
        self.opportunity_detector = OpportunityDetector(
            long_threshold=settings.trading.long_threshold,
            short_threshold=settings.trading.short_threshold,
            min_profit_pct=settings.trading.min_profit_pct,
            min_size=settings.trading.min_size,
        )

        # 数据和监控组件
        self.storage = storage or CSVStorage()
        self.metrics_collector = metrics_collector or MetricsCollector(enabled=False)
        self.health_checker = health_checker or HealthChecker(enabled=False)

        # 设置健康检查器的引擎状态回调
        self.health_checker.set_engine_state_callback(
            lambda: self.state_machine.current_state
        )

        # 交易所列表
        self.exchanges: Dict[str, BaseExchange] = {}

        # 异步任务
        self._monitoring_task: Optional[asyncio.Task] = None
        self._health_check_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

        # 机会回调
        self._opportunity_callbacks: List[Callable] = []

        # 统计信息
        self.stats = {
            "opportunities_detected": 0,
            "long_opportunities": 0,
            "short_opportunities": 0,
            "total_estimated_profit": 0.0,
        }

        logger.info("初始化套利引擎", symbol=settings.trading.symbol)

    def add_exchange(self, exchange: BaseExchange) -> None:
        """
        添加交易所

        Args:
            exchange: 交易所实例
        """
        exchange_name = exchange.name

        if exchange_name in self.exchanges:
            logger.warning("交易所已存在", exchange=exchange_name)
            return

        self.exchanges[exchange_name] = exchange
        self.orderbook_manager.register_exchange(exchange)

        logger.info("添加交易所", exchange=exchange_name)

    def remove_exchange(self, exchange_name: str) -> None:
        """
        移除交易所

        Args:
            exchange_name: 交易所名称
        """
        if exchange_name not in self.exchanges:
            logger.warning("交易所不存在", exchange=exchange_name)
            return

        self.orderbook_manager.unregister_exchange(exchange_name)
        del self.exchanges[exchange_name]

        logger.info("移除交易所", exchange=exchange_name)

    def register_opportunity_callback(
        self, callback: Callable[[ArbitrageOpportunity], None]
    ) -> None:
        """
        注册机会回调

        Args:
            callback: 回调函数
        """
        self._opportunity_callbacks.append(callback)
        logger.debug("注册机会回调", callback=callback.__name__)

    async def start(self) -> None:
        """启动引擎"""
        if not self.state_machine.is_in_state(EngineState.INITIALIZING):
            logger.warning(
                "引擎状态不正确，无法启动",
                current_state=self.state_machine.current_state.value,
            )
            return

        try:
            logger.info("启动套利引擎")

            # 启动数据存储
            await self.storage.start()
            logger.info("数据存储已启动")

            # 启动监控服务
            self.metrics_collector.start_server()
            self.health_checker.start_server()
            logger.info(
                "监控服务已启动",
                metrics_port=self.metrics_collector.port,
                health_port=self.health_checker.port,
            )

            # 注册健康检查组件
            for exchange_name in self.exchanges:
                self.health_checker.register_component(
                    exchange_name, HealthStatus.UNKNOWN, "等待连接"
                )

            # 更新引擎状态指标
            self.metrics_collector.update_engine_state(self.state_machine.current_state)

            # 连接交易所
            await self._connect_exchanges()

            # 订阅订单簿
            await self._subscribe_orderbooks()

            # 等待订单簿就绪
            await self._wait_for_orderbooks()

            # 启动监控任务
            self.state_machine.transition_to(EngineState.MONITORING, "开始监控")
            self.metrics_collector.update_engine_state(self.state_machine.current_state)

            self._monitoring_task = asyncio.create_task(self._monitoring_loop())
            self._health_check_task = asyncio.create_task(self._health_check_loop())

            # 注册信号处理
            self._register_signal_handlers()

            logger.info("套利引擎启动成功")

        except Exception as e:
            logger.error("启动引擎失败", error=str(e), exc_info=e)
            self.state_machine.transition_to(EngineState.ERROR, f"启动失败: {e}")
            raise

    async def stop(self) -> None:
        """停止引擎"""
        logger.info("停止套利引擎")

        # 更新状态
        self.state_machine.transition_to(EngineState.STOPPING, "正在停止")
        self.metrics_collector.update_engine_state(self.state_machine.current_state)

        # 设置停止标志
        self._stop_event.set()

        # 取消监控任务
        if self._monitoring_task:
            self._monitoring_task.cancel()
            try:
                await self._monitoring_task
            except asyncio.CancelledError:
                pass

        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

        # 断开交易所连接
        await self._disconnect_exchanges()

        # 关闭存储（刷新缓冲区）
        try:
            await self.storage.close()
            logger.info("数据存储已关闭")
        except Exception as e:
            logger.error("关闭存储失败", error=str(e), exc_info=e)

        # 停止监控服务
        try:
            self.health_checker.stop_server()
            logger.info("健康检查服务已停止")
        except Exception as e:
            logger.error("停止健康检查服务失败", error=str(e))

        # 更新状态
        self.state_machine.transition_to(EngineState.STOPPED, "引擎已停止")
        self.metrics_collector.update_engine_state(self.state_machine.current_state)

        logger.info("套利引擎已停止")

    async def _connect_exchanges(self) -> None:
        """连接所有交易所"""
        self.state_machine.transition_to(EngineState.CONNECTING, "连接交易所")

        logger.info("连接交易所", count=len(self.exchanges))

        # 并发连接所有交易所
        connect_tasks = [
            exchange.connect() for exchange in self.exchanges.values()
        ]

        try:
            await asyncio.gather(*connect_tasks)
            logger.info("所有交易所连接成功")
        except Exception as e:
            logger.error("连接交易所失败", error=str(e), exc_info=e)
            raise

    async def _disconnect_exchanges(self) -> None:
        """断开所有交易所连接"""
        logger.info("断开交易所连接", count=len(self.exchanges))

        # 并发断开所有交易所
        disconnect_tasks = [
            exchange.disconnect() for exchange in self.exchanges.values()
        ]

        await asyncio.gather(*disconnect_tasks, return_exceptions=True)

        logger.info("所有交易所已断开")

    async def _subscribe_orderbooks(self) -> None:
        """订阅所有交易所的订单簿"""
        symbol = self.settings.trading.symbol

        logger.info("订阅订单簿", symbol=symbol, count=len(self.exchanges))

        # 并发订阅所有交易所
        subscribe_tasks = [
            exchange.subscribe_orderbook(symbol)
            for exchange in self.exchanges.values()
        ]

        try:
            await asyncio.gather(*subscribe_tasks)
            logger.info("订单簿订阅成功")
        except Exception as e:
            logger.error("订阅订单簿失败", error=str(e), exc_info=e)
            raise

    async def _wait_for_orderbooks(self) -> None:
        """等待所有订单簿就绪"""
        symbol = self.settings.trading.symbol
        max_wait = 30.0  # 最多等待 30 秒
        check_interval = 0.5  # 每 0.5 秒检查一次

        logger.info("等待订单簿就绪", symbol=symbol, max_wait=max_wait)

        elapsed = 0.0
        while elapsed < max_wait:
            if self.orderbook_manager.are_all_ready(symbol):
                self.state_machine.transition_to(
                    EngineState.READY, "订单簿已就绪"
                )
                logger.info("所有订单簿已就绪", elapsed=elapsed)
                return

            await asyncio.sleep(check_interval)
            elapsed += check_interval

            # 输出同步状态
            sync_status = self.orderbook_manager.get_sync_status(symbol)
            logger.debug("订单簿同步状态", status=sync_status)

        # 超时
        sync_status = self.orderbook_manager.get_sync_status(symbol)
        raise TimeoutError(
            f"等待订单簿就绪超时: {sync_status}"
        )

    async def _monitoring_loop(self) -> None:
        """监控循环"""
        symbol = self.settings.trading.symbol
        detection_interval = self.settings.trading.detection_interval

        logger.info("启动监控循环", interval=detection_interval)

        try:
            while not self._stop_event.is_set():
                # 检测机会
                await self._detect_opportunities(symbol)

                # 等待下一次检测
                await asyncio.sleep(detection_interval)

        except asyncio.CancelledError:
            logger.info("监控循环已取消")
        except Exception as e:
            logger.error("监控循环异常", error=str(e), exc_info=e)
            self.state_machine.transition_to(EngineState.ERROR, f"监控异常: {e}")

    async def _detect_opportunities(self, symbol: str) -> None:
        """
        检测套利机会

        Args:
            symbol: 交易对符号
        """
        start_time = time.time()

        # 获取所有订单簿
        orderbooks = self.orderbook_manager.get_all_orderbooks(symbol)

        if len(orderbooks) < 2:
            logger.debug("订单簿数量不足", count=len(orderbooks))
            return

        # 更新订单簿年龄指标
        for exchange_name, orderbook in orderbooks.items():
            age = time.time() - orderbook.timestamp
            self.metrics_collector.update_orderbook_age(exchange_name, symbol, age)

        # 获取交易所名称列表
        exchange_names = list(orderbooks.keys())

        # 检测每对交易所之间的机会
        for i in range(len(exchange_names)):
            for j in range(i + 1, len(exchange_names)):
                exchange1 = exchange_names[i]
                exchange2 = exchange_names[j]

                orderbook1 = orderbooks[exchange1]
                orderbook2 = orderbooks[exchange2]

                # 检测机会
                opportunity = self.opportunity_detector.detect(
                    exchange1_name=exchange1,
                    exchange1_orderbook=orderbook1,
                    exchange2_name=exchange2,
                    exchange2_orderbook=orderbook2,
                )

                if opportunity:
                    await self._on_opportunity_detected(opportunity)

        # 记录检测延迟
        detection_latency_ms = (time.time() - start_time) * 1000
        self.metrics_collector.record_detection_latency(detection_latency_ms)

    async def _on_opportunity_detected(
        self, opportunity: ArbitrageOpportunity
    ) -> None:
        """
        机会检测回调

        Args:
            opportunity: 检测到的机会
        """
        # 更新统计
        self.stats["opportunities_detected"] += 1
        self.stats["total_estimated_profit"] += float(opportunity.estimated_profit)

        if opportunity.opportunity_type.value == "long_maker":
            self.stats["long_opportunities"] += 1
        else:
            self.stats["short_opportunities"] += 1

        logger.info(
            "检测到套利机会",
            opportunity_id=opportunity.opportunity_id,
            opportunity_type=opportunity.opportunity_type.value,
            maker_exchange=opportunity.maker_exchange,
            taker_exchange=opportunity.taker_exchange,
            spread_pct=opportunity.spread_pct,
            profit_pct=opportunity.estimated_profit_pct,
        )

        # 保存到存储
        try:
            await self.storage.save_opportunity(opportunity)
        except Exception as e:
            logger.error("保存机会数据失败", error=str(e), exc_info=e)
            self.metrics_collector.record_error("storage_error", "csv_storage")

        # 记录指标
        self.metrics_collector.record_opportunity(opportunity)

        # 触发回调
        for callback in self._opportunity_callbacks:
            try:
                callback(opportunity)
            except Exception as e:
                logger.error(
                    "机会回调执行失败",
                    callback=callback.__name__,
                    error=str(e),
                    exc_info=e,
                )

    async def _health_check_loop(self) -> None:
        """健康检查循环"""
        check_interval = 10.0  # 每 10 秒检查一次

        logger.info("启动健康检查循环", interval=check_interval)

        try:
            while not self._stop_event.is_set():
                await self._perform_health_check()
                await asyncio.sleep(check_interval)

        except asyncio.CancelledError:
            logger.info("健康检查循环已取消")
        except Exception as e:
            logger.error("健康检查循环异常", error=str(e), exc_info=e)

    async def _perform_health_check(self) -> None:
        """执行健康检查"""
        symbol = self.settings.trading.symbol

        # 检查交易所连接状态
        for exchange_name, exchange in self.exchanges.items():
            is_connected = exchange.is_connected()

            # 更新健康状态
            if is_connected:
                self.health_checker.update_component_status(
                    exchange_name, HealthStatus.HEALTHY, "已连接"
                )
            else:
                self.health_checker.update_component_status(
                    exchange_name, HealthStatus.UNHEALTHY, "连接断开"
                )
                logger.warning("交易所连接断开", exchange=exchange_name)

            # 更新连接指标
            self.metrics_collector.update_exchange_connection(exchange_name, is_connected)

        # 检查订单簿年龄
        ages = self.orderbook_manager.get_orderbook_ages(symbol)
        for exchange_name, age in ages.items():
            if age < 0:
                logger.warning("订单簿不存在", exchange=exchange_name)
                self.health_checker.update_component_status(
                    exchange_name, HealthStatus.DEGRADED, "订单簿不存在"
                )
            elif age > 5.0:
                logger.warning(
                    "订单簿数据过期",
                    exchange=exchange_name,
                    age=age,
                )
                self.health_checker.update_component_status(
                    exchange_name, HealthStatus.DEGRADED, f"订单簿数据过期 ({age:.1f}s)"
                )

    def _register_signal_handlers(self) -> None:
        """注册信号处理器"""
        loop = asyncio.get_event_loop()

        def handle_signal(sig):
            logger.info("收到停止信号", signal=sig)
            loop.create_task(self.stop())

        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, lambda s=sig: handle_signal(s))

    def get_statistics(self) -> Dict:
        """
        获取统计信息

        Returns:
            统计字典
        """
        state_stats = self.state_machine.get_statistics()

        return {
            "engine": {
                "state": self.state_machine.current_state.value,
                "state_duration": state_stats["current_state_duration"],
            },
            "exchanges": {
                "count": len(self.exchanges),
                "names": list(self.exchanges.keys()),
            },
            "opportunities": self.stats.copy(),
            "state_machine": state_stats,
        }

    def __repr__(self) -> str:
        """字符串表示"""
        return (
            f"<ArbitrageEngine(state={self.state_machine.current_state.value}, "
            f"exchanges={len(self.exchanges)})>"
        )
