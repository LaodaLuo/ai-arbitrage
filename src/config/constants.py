"""
常量定义
"""
from enum import Enum


class OpportunityType(Enum):
    """套利机会类型"""
    LONG_MAKER = "long_maker"   # 做多 maker 交易所
    SHORT_MAKER = "short_maker"  # 做空 maker 交易所


class EngineState(Enum):
    """引擎状态"""
    INITIALIZING = "initializing"
    CONNECTING = "connecting"
    READY = "ready"
    MONITORING = "monitoring"
    ERROR = "error"
    STOPPING = "stopping"
    STOPPED = "stopped"


class ExchangeState(Enum):
    """交易所状态"""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    SUBSCRIBING = "subscribing"
    READY = "ready"
    ERROR = "error"
    RECONNECTING = "reconnecting"


class WSConnectionState(Enum):
    """WebSocket 连接状态"""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    FAILED = "failed"


class ReconnectStrategy(Enum):
    """重连策略"""
    EXPONENTIAL_BACKOFF = "exponential_backoff"  # 指数退避: 1, 2, 4, 8, 16, 32, 60
    FIXED_DELAY = "fixed_delay"                   # 固定延迟: 1, 1, 1, 1, 1
    FIBONACCI = "fibonacci"                       # 斐波那契: 1, 1, 2, 3, 5, 8, 13


# 默认配置值
DEFAULT_DETECTION_INTERVAL = 0.05  # 50ms
DEFAULT_LONG_THRESHOLD = 10.0       # USD
DEFAULT_SHORT_THRESHOLD = 10.0      # USD
DEFAULT_MIN_SIZE = 0.001
DEFAULT_MIN_PROFIT_PCT = 0.1

# WebSocket 配置
DEFAULT_RECONNECT_DELAY = 1.0       # 初始重连延迟（秒）
DEFAULT_MAX_RECONNECT_DELAY = 60.0  # 最大重连延迟（秒）
DEFAULT_MAX_RECONNECT_ATTEMPTS = 10

# 速率限制
DEFAULT_RATE_LIMIT = 100            # 每秒请求数
DEFAULT_RATE_BURST = 150            # 突发容量

# 超时配置
DEFAULT_API_TIMEOUT = 30            # API 请求超时（秒）
DEFAULT_CONNECT_TIMEOUT = 10        # 连接超时（秒）

# 监控配置
DEFAULT_PROMETHEUS_PORT = 9090
DEFAULT_HEALTH_CHECK_PORT = 8080
DEFAULT_HEALTH_CHECK_INTERVAL = 10  # 秒

# 日志配置
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_LOG_ROTATION = "daily"
DEFAULT_LOG_RETENTION_DAYS = 30
