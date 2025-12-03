"""Prometheus metrics collector"""
from typing import Dict

try:
    from prometheus_client import Counter, Gauge, Histogram, start_http_server
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False

from src.config.constants import EngineState
from src.utils.logger import get_logger

logger = get_logger(__name__)


class MetricsCollector:
    """Prometheus metrics collector"""

    def __init__(self, port: int = 9091, enabled: bool = True):
        self.port = port
        self.enabled = enabled and PROMETHEUS_AVAILABLE
        self._server_started = False

        if not self.enabled:
            logger.info("Prometheus monitoring disabled")
            return

        self.opportunities_detected_total = Counter(
            "arbitrage_opportunities_detected_total",
            "Total opportunities detected",
            ["opportunity_type", "maker_exchange", "taker_exchange", "symbol"],
        )

        self.opportunity_spread = Histogram(
            "arbitrage_opportunity_spread",
            "Spread of opportunities",
            ["opportunity_type", "symbol"],
            buckets=[1, 5, 10, 20, 50, 100, 200, 500],
        )

        self.opportunity_profit_pct = Histogram(
            "arbitrage_opportunity_profit_pct",
            "Profit percentage",
            ["opportunity_type", "symbol"],
            buckets=[0.01, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0],
        )

        self.opportunity_tradable_size = Histogram(
            "arbitrage_opportunity_tradable_size",
            "Tradable size",
            ["symbol"],
            buckets=[0.001, 0.01, 0.1, 0.5, 1.0, 5.0, 10.0],
        )

        self.detection_latency_ms = Histogram(
            "arbitrage_detection_latency_milliseconds",
            "Detection latency in ms",
            buckets=[1, 5, 10, 20, 50, 100, 200, 500, 1000],
        )

        self.engine_state = Gauge(
            "arbitrage_engine_state",
            "Engine state",
        )

        self.exchange_connected = Gauge(
            "arbitrage_exchange_connected",
            "Exchange connection status",
            ["exchange"],
        )

        self.websocket_connected = Gauge(
            "arbitrage_websocket_connected",
            "WebSocket connection status",
            ["exchange"],
        )

        self.orderbook_age_seconds = Gauge(
            "arbitrage_orderbook_age_seconds",
            "Orderbook age in seconds",
            ["exchange", "symbol"],
        )

        self.errors_total = Counter(
            "arbitrage_errors_total",
            "Total errors",
            ["error_type", "component"],
        )

        self.websocket_reconnects_total = Counter(
            "arbitrage_websocket_reconnects_total",
            "WebSocket reconnections",
            ["exchange"],
        )

        logger.info("Initialize Prometheus metrics", port=port)

    def start_server(self) -> None:
        if not self.enabled or self._server_started:
            return
        try:
            start_http_server(self.port)
            self._server_started = True
            logger.info("Start Prometheus server", port=self.port)
        except Exception as e:
            logger.error("Start Prometheus server failed", error=str(e))

    def record_opportunity(self, opportunity) -> None:
        if not self.enabled:
            return
        try:
            self.opportunities_detected_total.labels(
                opportunity_type=opportunity.opportunity_type.value,
                maker_exchange=opportunity.maker_exchange,
                taker_exchange=opportunity.taker_exchange,
                symbol=opportunity.symbol,
            ).inc()

            self.opportunity_spread.labels(
                opportunity_type=opportunity.opportunity_type.value,
                symbol=opportunity.symbol,
            ).observe(float(opportunity.spread))

            self.opportunity_profit_pct.labels(
                opportunity_type=opportunity.opportunity_type.value,
                symbol=opportunity.symbol,
            ).observe(opportunity.estimated_profit_pct)

            self.opportunity_tradable_size.labels(
                symbol=opportunity.symbol,
            ).observe(float(opportunity.tradable_size))
        except Exception as e:
            logger.error("Record opportunity metrics failed", error=str(e))

    def record_detection_latency(self, latency_ms: float) -> None:
        if not self.enabled:
            return
        try:
            self.detection_latency_ms.observe(latency_ms)
        except Exception as e:
            logger.error("Record latency failed", error=str(e))

    def update_engine_state(self, state: EngineState) -> None:
        if not self.enabled:
            return
        try:
            state_map = {
                EngineState.INITIALIZING: 0,
                EngineState.CONNECTING: 1,
                EngineState.READY: 2,
                EngineState.MONITORING: 3,
                EngineState.ERROR: 4,
                EngineState.STOPPING: 5,
                EngineState.STOPPED: 6,
            }
            self.engine_state.set(state_map.get(state, -1))
        except Exception as e:
            logger.error("Update engine state failed", error=str(e))

    def update_exchange_connection(self, exchange: str, connected: bool) -> None:
        if not self.enabled:
            return
        try:
            self.exchange_connected.labels(exchange=exchange).set(1 if connected else 0)
        except Exception as e:
            logger.error("Update exchange connection failed", error=str(e))

    def update_websocket_connection(self, exchange: str, connected: bool) -> None:
        if not self.enabled:
            return
        try:
            self.websocket_connected.labels(exchange=exchange).set(1 if connected else 0)
        except Exception as e:
            logger.error("Update websocket connection failed", error=str(e))

    def update_orderbook_age(self, exchange: str, symbol: str, age_seconds: float) -> None:
        if not self.enabled:
            return
        try:
            self.orderbook_age_seconds.labels(exchange=exchange, symbol=symbol).set(age_seconds)
        except Exception as e:
            logger.error("Update orderbook age failed", error=str(e))

    def record_error(self, error_type: str, component: str) -> None:
        if not self.enabled:
            return
        try:
            self.errors_total.labels(error_type=error_type, component=component).inc()
        except Exception as e:
            logger.error("Record error failed", error=str(e))

    def record_websocket_reconnect(self, exchange: str) -> None:
        if not self.enabled:
            return
        try:
            self.websocket_reconnects_total.labels(exchange=exchange).inc()
        except Exception as e:
            logger.error("Record websocket reconnect failed", error=str(e))

    def get_stats(self) -> Dict:
        return {
            "enabled": self.enabled,
            "port": self.port,
            "server_started": self._server_started,
        }

    def __repr__(self) -> str:
        return f"<MetricsCollector(enabled={self.enabled}, port={self.port})>"
