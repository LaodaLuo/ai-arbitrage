# AI-Arbitrage 架构设计文档

## 1. 项目概述

### 1.1 项目目标

在 `ai-arbitrage` 目录创建全新的生产级跨交易所套利系统，实现：
1. **实时监测并记录套利机会**（前期不实盘交易）
2. **可扩展架构**，支持更多交易所（不限于 EdgeX + Lighter）
3. **生产级可靠性**：稳定性、监控、性能、风险控制

### 1.2 参考项目分析

参考项目：`/home/waka/projects/cross-exchange-arbitrage`

**已识别的主要问题**：
- ❌ 硬编码配置（Lighter URL 等）
- ❌ WebSocket 重连机制不完善
- ❌ 订单状态管理混乱（多个布尔标志）
- ❌ 使用 `sys.exit(1)` 而非异常
- ❌ 完全没有单元测试
- ❌ 没有监控告警系统
- ❌ 仓位同步效率低
- ❌ 错误恢复机制不完善

### 1.3 核心改进点

| 问题 | 解决方案 |
|------|---------|
| 硬编码配置 | 统一配置管理（Pydantic + YAML） |
| WebSocket 重连不完善 | 自动重连机制（指数退避） |
| 订单状态混乱 | 状态机管理 |
| 缺乏测试 | 80% 单元测试覆盖率 |
| 无监控系统 | Prometheus + 健康检查 |
| 错误处理不完善 | 统一异常处理和恢复机制 |

## 2. 系统架构

### 2.1 分层架构

```
┌─────────────────────────────────────────────┐
│           应用入口层 (main.py)              │
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│         核心业务层 (core/)                   │
│  ┌──────────────────────────────────────┐   │
│  │  ArbitrageEngine (主引擎控制器)      │   │
│  └─────┬────────────────────────────────┘   │
│        │                                     │
│  ┌─────▼─────────┐  ┌──────────────────┐   │
│  │OpportunityDet │  │OrderBookManager  │   │
│  │ector (机会检  │  │ (订单簿管理)     │   │
│  │测)            │  └──────────────────┘   │
│  └───────────────┘  ┌──────────────────┐   │
│                     │StateMachine      │   │
│                     │(状态管理)        │   │
│                     └──────────────────┘   │
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│       交易所接口层 (exchanges/)              │
│  ┌──────────────┐  ┌──────────────────┐    │
│  │BaseExchange  │  │BaseWebSocket     │    │
│  │(抽象基类)    │  │(WebSocket基类)   │    │
│  └──────┬───────┘  └────────┬─────────┘    │
│         │                   │               │
│  ┌──────▼───────┐  ┌────────▼─────────┐    │
│  │EdgeX Client  │  │Lighter Client    │    │
│  └──────────────┘  └──────────────────┘    │
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│         数据管理层 (data/)                   │
│  ┌──────────────┐  ┌──────────────────┐    │
│  │CSVStorage    │  │Models & Schemas  │    │
│  └──────────────┘  └──────────────────┘    │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│         监控层 (monitoring/)                 │
│  ┌──────────────┐  ┌──────────────────┐    │
│  │Metrics       │  │HealthChecker     │    │
│  │Collector     │  │                  │    │
│  └──────────────┘  └──────────────────┘    │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│         工具层 (utils/)                      │
│  ┌──────────────┐  ┌──────────────────┐    │
│  │Logger        │  │RateLimiter       │    │
│  └──────────────┘  └──────────────────┘    │
│  ┌──────────────┐  ┌──────────────────┐    │
│  │Reconnect     │  │Retry             │    │
│  │Manager       │  │Decorator         │    │
│  └──────────────┘  └──────────────────┘    │
└─────────────────────────────────────────────┘
```

### 2.2 目录结构

```
ai-arbitrage/
├── src/
│   ├── __init__.py
│   ├── main.py                          # 应用入口
│   │
│   ├── config/                          # 配置管理层
│   │   ├── __init__.py
│   │   ├── settings.py                  # Pydantic settings
│   │   ├── constants.py                 # 常量定义
│   │   └── exchanges/                   # 交易所配置
│   │       ├── __init__.py
│   │       ├── edgex.yaml
│   │       └── lighter.yaml
│   │
│   ├── core/                            # 核心业务层
│   │   ├── __init__.py
│   │   ├── engine.py                    # 套利引擎主控制器
│   │   ├── opportunity_detector.py      # 套利机会检测器
│   │   ├── order_book_manager.py        # 订单簿聚合管理
│   │   └── state_machine.py             # 状态机管理
│   │
│   ├── exchanges/                       # 交易所接口层
│   │   ├── __init__.py
│   │   ├── base/                        # 基础抽象
│   │   │   ├── __init__.py
│   │   │   ├── exchange.py              # 交易所抽象基类
│   │   │   ├── websocket.py             # WebSocket 基类
│   │   │   └── models.py                # 数据模型
│   │   ├── edgex/                       # EdgeX 实现
│   │   │   ├── __init__.py
│   │   │   ├── client.py                # REST API 客户端
│   │   │   ├── websocket.py             # WebSocket 客户端
│   │   │   └── schemas.py               # 数据 schema
│   │   ├── lighter/                     # Lighter 实现
│   │   │   ├── __init__.py
│   │   │   ├── client.py
│   │   │   ├── websocket.py
│   │   │   └── schemas.py
│   │   └── factory.py                   # 交易所工厂
│   │
│   ├── data/                            # 数据管理层
│   │   ├── __init__.py
│   │   ├── models.py                    # SQLAlchemy 数据模型
│   │   ├── repository.py                # 数据访问层
│   │   ├── storage.py                   # 存储抽象 (CSV/DB)
│   │   └── schemas.py                   # Pydantic schemas
│   │
│   ├── monitoring/                      # 监控层
│   │   ├── __init__.py
│   │   ├── metrics.py                   # Prometheus metrics
│   │   ├── health_check.py              # 健康检查
│   │   ├── alerting.py                  # 告警管理
│   │   └── dashboard.py                 # 简单仪表盘
│   │
│   ├── utils/                           # 工具层
│   │   ├── __init__.py
│   │   ├── logger.py                    # 统一日志管理
│   │   ├── retry.py                     # 重试装饰器
│   │   ├── websocket_reconnect.py       # WebSocket 重连管理器
│   │   ├── rate_limiter.py              # 速率限制器
│   │   └── helpers.py                   # 辅助函数
│   │
│   └── analysis/                        # 分析层 (可选)
│       ├── __init__.py
│       ├── statistics.py                # 统计分析
│       └── backtesting.py               # 回测框架
│
├── tests/                               # 测试
│   ├── __init__.py
│   ├── unit/                            # 单元测试
│   │   ├── test_exchanges/
│   │   ├── test_core/
│   │   └── test_utils/
│   ├── integration/                     # 集成测试
│   │   └── test_engine.py
│   ├── mocks/                           # Mock 交易所
│   │   ├── mock_exchange.py
│   │   └── mock_websocket.py
│   └── conftest.py                      # pytest 配置
│
├── config/                              # 配置文件
│   ├── config.yaml                      # 主配置文件
│   ├── config.dev.yaml                  # 开发环境
│   ├── config.prod.yaml                 # 生产环境
│   └── logging.yaml                     # 日志配置
│
├── scripts/                             # 脚本
│   ├── setup.sh                         # 环境设置
│   ├── run_dev.sh                       # 开发运行
│   └── analyze_opportunities.py         # 机会分析脚本
│
├── data/                                # 数据目录
│   ├── opportunities/                   # 机会记录
│   ├── logs/                            # 日志
│   └── metrics/                         # 指标数据
│
├── docs/                                # 文档
│   ├── architecture.md                  # 架构文档 (本文件)
│   ├── api.md                           # API 文档
│   ├── deployment.md                    # 部署文档
│   └── implementation_plan.md           # 实施计划
│
├── requirements.txt                     # 依赖
├── requirements-dev.txt                 # 开发依赖
├── pyproject.toml                       # 项目配置
├── .env.example                         # 环境变量示例
├── .gitignore
└── README.md
```

## 3. 核心模块设计

### 3.1 交易所抽象层

#### 3.1.1 BaseExchange (exchanges/base/exchange.py)

**职责**：定义统一的交易所接口

**核心接口**：
```python
class BaseExchange(ABC):
    """交易所抽象基类"""

    @abstractmethod
    async def connect() -> None:
        """连接交易所"""

    @abstractmethod
    async def disconnect() -> None:
        """断开连接"""

    @abstractmethod
    async def subscribe_orderbook(symbol: str) -> None:
        """订阅订单簿"""

    @abstractmethod
    async def get_orderbook(symbol: str) -> OrderBook:
        """获取当前订单簿"""

    @abstractmethod
    async def get_ticker_info(symbol: str) -> Dict[str, Any]:
        """获取交易对信息"""

    # 事件系统
    def register_callback(event: str, callback: callable):
        """注册事件回调"""

    async def _emit_event(event: str, data: Any):
        """触发事件"""
```

**事件类型**：
- `orderbook_update`: 订单簿更新
- `connection_state_changed`: 连接状态变化
- `error`: 错误事件

#### 3.1.2 BaseWebSocket (exchanges/base/websocket.py)

**职责**：提供自动重连的 WebSocket 基类

**核心特性**：
```python
class WSConnectionState(Enum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    FAILED = "failed"

class BaseWebSocket(ABC):
    """WebSocket 基类，支持自动重连"""

    # 重连配置
    max_reconnect_attempts: int = 10
    reconnect_delay: float = 1.0
    max_reconnect_delay: float = 60.0

    async def connect():
        """建立连接"""

    async def disconnect():
        """断开连接"""

    async def _reconnect():
        """自动重连（指数退避）"""
        attempts = 0
        current_delay = self.reconnect_delay

        while attempts < self.max_reconnect_attempts:
            await asyncio.sleep(current_delay)
            current_delay = min(current_delay * 2, self.max_reconnect_delay)
            try:
                await self.connect()
                return
            except Exception as e:
                attempts += 1
                logger.warning(f"重连失败 (尝试 {attempts}/{self.max_reconnect_attempts})")

        raise ConnectionError("达到最大重连次数")
```

#### 3.1.3 数据模型 (exchanges/base/models.py)

```python
@dataclass
class OrderBookLevel:
    """订单簿价格档位"""
    price: Decimal
    size: Decimal

@dataclass
class OrderBook:
    """订单簿快照"""
    exchange: str
    symbol: str
    bids: List[OrderBookLevel]  # 买单，价格降序
    asks: List[OrderBookLevel]  # 卖单，价格升序
    timestamp: float
    sequence: Optional[int] = None  # 序列号（用于验证）

    @property
    def best_bid(self) -> Optional[Decimal]:
        """最佳买价"""
        return self.bids[0].price if self.bids else None

    @property
    def best_ask(self) -> Optional[Decimal]:
        """最佳卖价"""
        return self.asks[0].price if self.asks else None

    @property
    def spread(self) -> Optional[Decimal]:
        """价差"""
        if self.best_bid and self.best_ask:
            return self.best_ask - self.best_bid
        return None
```

### 3.2 核心业务层

#### 3.2.1 OpportunityDetector (core/opportunity_detector.py)

**职责**：检测套利机会

**机会定义**：
```python
class OpportunityType(Enum):
    LONG_MAKER = "long_maker"   # 做多 maker 交易所
    SHORT_MAKER = "short_maker" # 做空 maker 交易所

@dataclass
class ArbitrageOpportunity:
    """套利机会"""
    opportunity_id: str
    timestamp: float
    opportunity_type: OpportunityType

    # 交易所信息
    maker_exchange: str
    taker_exchange: str
    symbol: str

    # 价格信息
    maker_price: Decimal
    taker_price: Decimal
    spread: Decimal          # 绝对价差
    spread_pct: Decimal      # 百分比价差

    # 流动性信息
    maker_size: Decimal
    taker_size: Decimal
    max_tradable_size: Decimal

    # 收益估算
    estimated_profit: Decimal
    estimated_profit_pct: Decimal
```

**检测算法**：
```python
class OpportunityDetector:
    def detect(
        self,
        maker_orderbook: OrderBook,
        taker_orderbook: OrderBook,
        long_threshold: Decimal,
        short_threshold: Decimal
    ) -> Optional[ArbitrageOpportunity]:
        """
        检测套利机会

        做多 maker: taker_bid > maker_ask + long_threshold
        做空 maker: maker_bid > taker_ask + short_threshold
        """
```

#### 3.2.2 StateMachine (core/state_machine.py)

**职责**：管理系统状态

**状态定义**：
```python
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

class StateMachine:
    """状态机"""

    def transition_to(self, new_state: State, reason: Optional[str] = None) -> bool:
        """执行状态转换"""
        if not self._is_valid_transition(self.current_state, new_state):
            return False

        # 记录转换
        self._history.append(StateTransition(
            from_state=self.current_state,
            to_state=new_state,
            timestamp=time.time(),
            reason=reason
        ))

        # 更新状态
        self.current_state = new_state

        # 触发回调
        self._trigger_callbacks(new_state)

        return True
```

#### 3.2.3 ArbitrageEngine (core/engine.py)

**职责**：主引擎控制器，协调所有模块

**核心流程**：
```python
class ArbitrageEngine:
    """套利引擎"""

    async def start(self):
        """启动引擎"""
        # 1. 初始化
        self.state_machine.transition_to(EngineState.INITIALIZING)

        # 2. 连接交易所
        self.state_machine.transition_to(EngineState.CONNECTING)
        for exchange in self.exchanges.values():
            await exchange.connect()

        # 3. 订阅订单簿
        for exchange in self.exchanges.values():
            await exchange.subscribe_orderbook(self.symbol)

        # 4. 等待就绪
        await self._wait_for_ready()
        self.state_machine.transition_to(EngineState.READY)

        # 5. 启动循环
        self.state_machine.transition_to(EngineState.MONITORING)
        asyncio.create_task(self._detection_loop())
        asyncio.create_task(self._health_check_loop())

    async def _detection_loop(self):
        """机会检测循环"""
        while self._running:
            try:
                # 获取订单簿
                maker_ob = self.maker_exchange.current_orderbook
                taker_ob = self.taker_exchange.current_orderbook

                # 检测机会
                opportunity = self.detector.detect(
                    maker_ob, taker_ob,
                    self.config.long_threshold,
                    self.config.short_threshold
                )

                if opportunity:
                    # 保存机会
                    await self.storage.save_opportunity(opportunity)

                    # 更新指标
                    self.metrics.record_opportunity(opportunity)

                    # 记录日志
                    logger.info("发现套利机会", extra={
                        "opportunity_id": opportunity.opportunity_id,
                        "type": opportunity.opportunity_type.value,
                        "spread": float(opportunity.spread),
                        "profit_pct": float(opportunity.estimated_profit_pct)
                    })

                await asyncio.sleep(self.config.detection_interval)

            except Exception as e:
                logger.error("检测循环异常", exc_info=e)
                await asyncio.sleep(1.0)

    async def _health_check_loop(self):
        """健康检查循环"""
        while self._running:
            try:
                # 检查交易所连接
                for name, exchange in self.exchanges.items():
                    if not exchange.is_connected():
                        logger.warning(f"交易所 {name} 未连接")
                        self.metrics.exchange_connected.labels(exchange=name).set(0)
                    else:
                        self.metrics.exchange_connected.labels(exchange=name).set(1)

                await asyncio.sleep(10.0)

            except Exception as e:
                logger.error("健康检查异常", exc_info=e)
```

### 3.3 数据管理层

#### 3.3.1 CSVStorage (data/storage.py)

**职责**：CSV 文件存储

**特性**：
- 按日期分文件：`opportunities_20250102.csv`
- 自动创建目录
- 缓冲写入
- 自动刷新

```python
class CSVStorage:
    """CSV 存储实现"""

    def __init__(self, data_dir: str):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._current_file = None
        self._current_date = None
        self._writer = None

    async def save_opportunity(self, opp: ArbitrageOpportunity):
        """保存机会到 CSV"""
        # 检查是否需要切换文件（跨天）
        today = datetime.now().strftime("%Y%m%d")
        if today != self._current_date:
            self._rotate_file(today)

        # 写入数据
        self._writer.writerow({
            'opportunity_id': opp.opportunity_id,
            'timestamp': opp.timestamp,
            'opportunity_type': opp.opportunity_type.value,
            'maker_exchange': opp.maker_exchange,
            'taker_exchange': opp.taker_exchange,
            'symbol': opp.symbol,
            'maker_price': float(opp.maker_price),
            'taker_price': float(opp.taker_price),
            'spread': float(opp.spread),
            'spread_pct': float(opp.spread_pct),
            'estimated_profit': float(opp.estimated_profit)
        })
```

### 3.4 监控层

#### 3.4.1 MetricsCollector (monitoring/metrics.py)

**Prometheus 指标**：

```python
class MetricsCollector:
    """Prometheus 指标收集器"""

    def __init__(self):
        # 机会检测指标
        self.opportunities_detected = Counter(
            'arbitrage_opportunities_detected_total',
            'Total opportunities detected',
            ['opportunity_type', 'maker_exchange', 'taker_exchange']
        )

        self.opportunity_spread = Histogram(
            'arbitrage_opportunity_spread_dollars',
            'Spread in dollars',
            buckets=[0.1, 0.5, 1, 5, 10, 50, 100]
        )

        self.opportunity_profit_pct = Histogram(
            'arbitrage_opportunity_profit_percentage',
            'Profit percentage',
            buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 5.0]
        )

        # 性能指标
        self.detection_latency = Histogram(
            'arbitrage_detection_latency_ms',
            'Detection latency in milliseconds',
            buckets=[1, 5, 10, 25, 50, 100, 250, 500]
        )

        # 健康指标
        self.exchange_connected = Gauge(
            'exchange_connected',
            'Exchange connection status (0=disconnected, 1=connected)',
            ['exchange']
        )

        self.errors_total = Counter(
            'arbitrage_errors_total',
            'Total errors',
            ['component', 'error_type']
        )
```

#### 3.4.2 HealthChecker (monitoring/health_check.py)

**健康检查 API**：

```python
class HealthChecker:
    """健康检查器"""

    async def check_health(self) -> HealthStatus:
        """检查整体健康状态"""
        components = {}

        # 检查交易所
        for name, exchange in self.exchanges.items():
            components[name] = self._check_exchange(exchange)

        # 检查检测器
        components['detector'] = self._check_detector()

        # 计算整体状态
        overall = self._calculate_overall_status(components)

        return HealthStatus(
            status=overall,
            components=components,
            timestamp=time.time()
        )

# HTTP 端点
# GET /health
# Response:
# {
#   "status": "healthy",  // healthy | degraded | unhealthy
#   "components": {
#     "edgex": {"status": "healthy", "message": null},
#     "lighter": {"status": "healthy", "message": null},
#     "detector": {"status": "healthy", "message": null}
#   },
#   "timestamp": 1735862401.0
# }
```

### 3.5 工具层

#### 3.5.1 Logger (utils/logger.py)

**结构化日志**：

```python
import structlog

def setup_logging(config: LoggingConfig):
    """配置结构化日志"""
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer()
        ],
        wrapper_class=structlog.make_filtering_bound_logger(config.level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )

# JSON 日志格式
# {
#   "timestamp": "2025-01-02T12:34:56.789Z",
#   "level": "INFO",
#   "logger": "arbitrage.engine",
#   "message": "发现套利机会",
#   "opportunity_id": "long_1735862400000",
#   "spread": 14.8,
#   "profit_pct": 0.0156
# }
```

#### 3.5.2 RateLimiter (utils/rate_limiter.py)

**令牌桶算法**：

```python
class RateLimiter:
    """速率限制器（令牌桶算法）"""

    def __init__(self, rate: int = 100, burst: int = 150):
        """
        rate: 每秒请求数
        burst: 突发容量
        """
        self.rate = rate
        self.burst = burst
        self.tokens = burst
        self.last_update = time.time()
        self.lock = asyncio.Lock()

    async def acquire(self, tokens: int = 1):
        """获取令牌（阻塞）"""
        async with self.lock:
            while True:
                self._refill()
                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return
                await asyncio.sleep(0.01)
```

## 4. 套利算法

### 4.1 做多 Maker 交易所

**条件**：`Taker_Bid > Maker_Ask + Long_Threshold`

**示例**：
```
Lighter (taker) 买一价: 95,200 USDT
EdgeX (maker) 卖一价: 95,180 USDT
Long_Threshold: 10 USDT

95,200 > 95,180 + 10 ✓  (满足条件)

理论收益 = 95,200 - 95,180 - 手续费
         ≈ 20 USDT - 手续费
```

### 4.2 做空 Maker 交易所

**条件**：`Maker_Bid > Taker_Ask + Short_Threshold`

**示例**：
```
EdgeX (maker) 买一价: 95,220 USDT
Lighter (taker) 卖一价: 95,200 USDT
Short_Threshold: 10 USDT

95,220 > 95,200 + 10 ✓  (满足条件)

理论收益 = 95,220 - 95,200 - 手续费
         ≈ 20 USDT - 手续费
```

## 5. 配置管理

### 5.1 环境变量 (.env)

```bash
# EdgeX 配置
EDGEX_ACCOUNT_ID=your_account_id
EDGEX_STARK_PRIVATE_KEY=your_stark_private_key
EDGEX_BASE_URL=https://pro.edgex.exchange
EDGEX_WS_URL=wss://quote.edgex.exchange

# Lighter 配置
API_KEY_PRIVATE_KEY=your_api_key_private_key
LIGHTER_ACCOUNT_INDEX=0
LIGHTER_API_KEY_INDEX=0
LIGHTER_BASE_URL=https://mainnet.zklighter.elliot.ai
LIGHTER_WS_URL=wss://mainnet.zklighter.elliot.ai/stream

# 监控配置
PROMETHEUS_PORT=9090
```

### 5.2 配置文件 (config/config.yaml)

```yaml
app:
  name: "ai-arbitrage"
  version: "1.0.0"
  environment: "production"

trading:
  symbol: "BTC"
  maker_exchange: "edgex"
  taker_exchange: "lighter"

  # 阈值配置
  long_threshold: 10.0        # 做多阈值 (USD)
  short_threshold: 10.0       # 做空阈值 (USD)
  min_size: 0.001             # 最小交易量
  min_profit_pct: 0.1         # 最小收益百分比

  # 性能配置
  detection_interval: 0.05    # 50ms 检测间隔

exchanges:
  edgex:
    api_url: "${EDGEX_BASE_URL:https://pro.edgex.exchange}"
    ws_url: "${EDGEX_WS_URL:wss://quote.edgex.exchange}"
    timeout: 30
    max_retries: 3
    rate_limit: 100

  lighter:
    api_url: "${LIGHTER_BASE_URL:https://mainnet.zklighter.elliot.ai}"
    ws_url: "${LIGHTER_WS_URL:wss://mainnet.zklighter.elliot.ai/stream}"
    timeout: 30
    max_retries: 3
    rate_limit: 100

storage:
  type: "csv"
  data_dir: "./data/opportunities"

monitoring:
  enabled: true
  prometheus_port: 9090
  health_check_interval: 10

logging:
  level: "INFO"
  format: "json"
  file: "./data/logs/app.log"
  rotation: "daily"
  retention_days: 30
```

## 6. 数据格式

### 6.1 机会记录 CSV

**文件名**：`opportunities_20250102.csv`

**字段**：
```csv
opportunity_id,timestamp,opportunity_type,maker_exchange,taker_exchange,symbol,maker_price,taker_price,spread,spread_pct,maker_size,taker_size,max_tradable_size,estimated_profit,estimated_profit_pct
long_1735862400000,1735862400.123,long_maker,edgex,lighter,BTC,95000.5,95015.3,14.8,0.0156,0.1,0.15,0.1,1.48,0.0156
```

### 6.2 日志格式

**JSON 格式**：
```json
{
  "timestamp": "2025-01-02T12:34:56.789Z",
  "level": "INFO",
  "logger": "arbitrage.engine",
  "message": "发现套利机会",
  "module": "engine",
  "function": "_detection_loop",
  "line": 123,
  "context": {
    "opportunity_id": "long_1735862400000",
    "opportunity_type": "long_maker",
    "maker_exchange": "edgex",
    "taker_exchange": "lighter",
    "spread": 14.8,
    "profit_pct": 0.0156
  }
}
```

## 7. 扩展性设计

### 7.1 添加新交易所

**步骤**：
1. 创建 `src/exchanges/{exchange_name}/` 目录
2. 实现 `BaseExchange` 接口
3. 实现 `BaseWebSocket` 接口
4. 在 `config/exchanges/{exchange_name}.yaml` 添加配置
5. 编写单元测试

**示例**（添加 Binance）：
```python
# src/exchanges/binance/client.py
class BinanceExchange(BaseExchange):
    async def connect(self):
        # 实现连接逻辑
        pass

    async def subscribe_orderbook(self, symbol: str):
        # 实现订阅逻辑
        pass
```

### 7.2 添加新策略

当前系统只实现了最简单的价差套利。未来可以扩展：

1. **三角套利**：A → B → C → A
2. **跨期套利**：现货 vs 期货
3. **统计套利**：基于历史相关性

**扩展方式**：
- 创建新的 `Detector` 类继承基类
- 在配置文件中指定使用的策略
- 保持数据存储和监控接口不变

## 8. 性能优化

### 8.1 延迟优化

**目标**：机会检测延迟 < 100ms

**措施**：
1. 使用 asyncio 异步处理
2. 订单簿数据内存缓存
3. 减少不必要的深拷贝
4. 使用 Decimal 但避免过度计算

### 8.2 内存优化

**目标**：内存占用 < 500MB

**措施**：
1. 订单簿只保留前 N 档（默认 10 档）
2. 定期清理过期数据
3. 使用生成器而非列表
4. 及时关闭文件句柄

### 8.3 网络优化

**措施**：
1. 速率限制器保护 API
2. WebSocket 优先于轮询
3. 连接池复用
4. 压缩数据传输

## 9. 测试策略

### 9.1 单元测试

**目标**：80% 代码覆盖率

**重点测试**：
- 交易所接口实现
- 机会检测算法
- 状态机转换
- 工具函数

**示例**：
```python
# tests/unit/test_core/test_opportunity_detector.py
def test_detect_long_opportunity():
    """测试做多机会检测"""
    maker_ob = OrderBook(...)
    taker_ob = OrderBook(...)

    detector = OpportunityDetector()
    opp = detector.detect(maker_ob, taker_ob, 10.0, 10.0)

    assert opp is not None
    assert opp.opportunity_type == OpportunityType.LONG_MAKER
```

### 9.2 集成测试

**测试场景**：
1. 引擎启动和停止
2. 交易所连接和断开
3. 订单簿接收和处理
4. 机会检测和保存

**Mock 交易所**：
```python
# tests/mocks/mock_exchange.py
class MockExchange(BaseExchange):
    """模拟交易所用于测试"""

    def __init__(self):
        self._orderbook = None

    async def connect(self):
        await asyncio.sleep(0.1)

    def inject_orderbook(self, orderbook: OrderBook):
        """注入订单簿数据"""
        self._orderbook = orderbook
```

### 9.3 压力测试

**测试项**：
1. 24 小时稳定性测试
2. 高频订单簿更新测试（1000 次/秒）
3. 内存泄漏测试
4. WebSocket 重连测试

## 10. 部署和运维

### 10.1 部署方式

**开发环境**：
```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
cp .env.example .env
vim .env

# 3. 运行
python -m src.main --config config/config.dev.yaml
```

**生产环境**：
```bash
# 使用 systemd 服务
sudo systemctl start ai-arbitrage
sudo systemctl enable ai-arbitrage
```

### 10.2 监控和告警

**Prometheus + Grafana**：
1. Prometheus 抓取 metrics 端点
2. Grafana 可视化仪表盘
3. Alertmanager 告警

**告警规则**：
- 交易所连接断开超过 1 分钟
- 机会检测延迟超过 500ms
- 错误率超过 5%
- 内存使用超过 80%

### 10.3 日志管理

**日志级别**：
- DEBUG: 详细调试信息
- INFO: 正常运行信息（机会检测）
- WARNING: 警告信息（重连）
- ERROR: 错误信息（异常）

**日志轮转**：
- 按天轮转
- 保留 30 天
- 压缩旧日志

## 11. 未来扩展

### 11.1 短期 (1-3个月)

1. **实盘交易支持**
   - 订单执行模块
   - 仓位管理
   - 风险控制

2. **更多交易所**
   - Binance
   - OKX
   - Bybit

3. **告警系统**
   - Slack 集成
   - Email 通知

### 11.2 中期 (3-6个月)

1. **数据库支持**
   - PostgreSQL
   - TimescaleDB

2. **Web 仪表盘**
   - React 前端
   - 实时展示

3. **回测系统**
   - 历史数据回测
   - 策略优化

### 11.3 长期 (6-12个月)

1. **机器学习优化**
   - 价差预测
   - 动态阈值

2. **分布式部署**
   - 多节点
   - 高可用

3. **多策略支持**
   - 三角套利
   - 统计套利

## 12. 关键技术决策

### 12.1 为什么全新实现？

**理由**：
- ❌ 原项目架构问题多，重构成本高
- ❌ 缺乏测试，重构风险大
- ✅ 全新实现可以应用最佳实践
- ✅ 更容易扩展到其他交易所

### 12.2 为什么使用 CSV？

**理由**：
- ✅ 需求简单，只需记录机会
- ✅ 无需复杂查询
- ✅ 按日期分文件，自然轮转
- ✅ 易于分析（pandas/Excel）
- ✅ 降低系统复杂度
- 🔄 未来可平滑迁移到数据库

### 12.3 为什么使用状态机？

**理由**：
- ❌ 原项目使用多个布尔标志，难以维护
- ✅ 状态机提供清晰的状态转换
- ✅ 更容易调试和追踪
- ✅ 支持状态转换历史
- ✅ 更容易扩展新状态

### 12.4 为什么强调测试？

**理由**：
- ❌ 原项目没有测试，难以保证正确性
- ✅ 生产环境需要高可靠性
- ✅ 测试是重构的安全网
- ✅ 测试即文档
- ✅ 80% 覆盖率是工业标准

## 13. 参考资料

### 13.1 参考项目

- **原项目路径**：`/home/waka/projects/cross-exchange-arbitrage`
- **主要参考文件**：
  - `strategy/edgex_arb.py` (727行) - 主策略引擎
  - `exchanges/base.py` (129行) - 基础接口
  - `exchanges/edgex.py` (573行) - EdgeX 实现
  - `exchanges/lighter.py` (551行) - Lighter 实现

### 13.2 技术文档

- [Pydantic Settings](https://docs.pydantic.dev/latest/usage/settings/)
- [Prometheus Python Client](https://github.com/prometheus/client_python)
- [structlog](https://www.structlog.org/)
- [pytest-asyncio](https://pytest-asyncio.readthedocs.io/)

---

**文档版本**：v1.0
**最后更新**：2025-01-02
**维护者**：AI-Arbitrage Team
