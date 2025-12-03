# API 文档

## 概述

本文档描述了 AI-Arbitrage 系统的核心 API 和接口。

---

## 核心模块

### 1. ArbitrageEngine

**位置**: `src/core/engine.py`

主引擎控制器,负责协调所有组件。

#### 初始化

```python
from src.core.engine import ArbitrageEngine
from src.config.settings import Settings
from src.data.storage import CSVStorage
from src.monitoring.metrics import MetricsCollector
from src.monitoring.health_check import HealthChecker

settings = Settings()
storage = CSVStorage(data_dir="data")
metrics = MetricsCollector(port=9091)
health = HealthChecker(port=8080)

engine = ArbitrageEngine(
    settings=settings,
    storage=storage,
    metrics_collector=metrics,
    health_checker=health
)
```

#### 方法

##### `add_exchange(name: str, exchange: BaseExchange) -> None`

添加交易所到引擎。

**参数**:
- `name`: 交易所名称
- `exchange`: 交易所实例(实现 `BaseExchange` 接口)

**示例**:
```python
from src.exchanges.edgex.client import EdgeXClient

edgex = EdgeXClient(config=settings.exchanges["edgex"])
engine.add_exchange("edgex", edgex)
```

##### `async start() -> None`

启动引擎。

**流程**:
1. 初始化状态机
2. 连接所有交易所
3. 启动存储和监控服务
4. 开始主检测循环和健康检查循环

**示例**:
```python
await engine.start()
```

##### `async stop() -> None`

停止引擎。

**流程**:
1. 设置停止标志
2. 断开所有交易所连接
3. 关闭存储(刷新缓冲区)
4. 停止监控服务
5. 更新引擎状态

**示例**:
```python
await engine.stop()
```

---

### 2. OpportunityDetector

**位置**: `src/core/opportunity_detector.py`

套利机会检测器。

#### 初始化

```python
from src.core.opportunity_detector import OpportunityDetector

detector = OpportunityDetector(
    long_threshold=10.0,
    short_threshold=10.0,
    min_size=0.001,
    min_profit_pct=0.01
)
```

#### 方法

##### `detect_opportunities(symbol: str, orderbooks: Dict[str, OrderBook]) -> List[ArbitrageOpportunity]`

检测套利机会。

**参数**:
- `symbol`: 交易对符号(如 "BTC")
- `orderbooks`: 交易所名称到订单簿的映射

**返回**: 检测到的套利机会列表

**示例**:
```python
opportunities = detector.detect_opportunities(
    symbol="BTC",
    orderbooks={
        "edgex": edgex_orderbook,
        "lighter": lighter_orderbook
    }
)

for opp in opportunities:
    print(f"发现机会: {opp.opportunity_type}, 价差: {opp.spread}")
```

---

### 3. CSVStorage

**位置**: `src/data/storage.py`

CSV 格式数据存储。

#### 初始化

```python
from src.data.storage import CSVStorage

storage = CSVStorage(
    data_dir="data",
    buffer_size=50,
    auto_flush_interval=5.0
)
```

**参数**:
- `data_dir`: 数据目录路径
- `buffer_size`: 缓冲区大小(默认 50)
- `auto_flush_interval`: 自动刷新间隔(秒,默认 5.0)

#### 方法

##### `async start() -> None`

启动存储服务。

启动自动刷新任务。

##### `async save_opportunity(opportunity: ArbitrageOpportunity) -> None`

保存套利机会。

**参数**:
- `opportunity`: 套利机会对象

**特性**:
- 添加到缓冲区
- 当缓冲区满或超过时间间隔时自动刷新

**示例**:
```python
await storage.save_opportunity(opportunity)
```

##### `async close() -> None`

关闭存储服务。

**流程**:
1. 停止自动刷新任务
2. 刷新缓冲区
3. 强制写入磁盘(`fsync`)

##### `get_stats() -> Dict`

获取存储统计信息。

**返回**:
```python
{
    "buffer_size": 10,
    "buffer_capacity": 50,
    "total_saved": 12345,
    "data_dir": "/path/to/data"
}
```

---

### 4. MetricsCollector

**位置**: `src/monitoring/metrics.py`

Prometheus 指标收集器。

#### 初始化

```python
from src.monitoring.metrics import MetricsCollector

metrics = MetricsCollector(
    port=9091,
    enabled=True
)
```

#### 方法

##### `start_server() -> None`

启动 Prometheus HTTP 服务器。

默认端口: 9091

##### `record_opportunity(opportunity: ArbitrageOpportunity) -> None`

记录套利机会指标。

**指标**:
- `arbitrage_opportunities_detected_total`: 计数器
- `arbitrage_opportunity_spread`: 直方图
- `arbitrage_opportunity_profit_pct`: 直方图
- `arbitrage_opportunity_tradable_size`: 直方图

##### `record_detection_latency(latency_ms: float) -> None`

记录检测延迟。

**参数**:
- `latency_ms`: 延迟(毫秒)

##### `update_engine_state(state: EngineState) -> None`

更新引擎状态指标。

##### `update_exchange_connection(exchange: str, connected: bool) -> None`

更新交易所连接状态。

##### `update_orderbook_age(exchange: str, symbol: str, age_seconds: float) -> None`

更新订单簿数据年龄。

##### `record_error(error_type: str, component: str) -> None`

记录错误。

---

### 5. HealthChecker

**位置**: `src/monitoring/health_check.py`

健康检查服务。

#### 初始化

```python
from src.monitoring.health_check import HealthChecker

health = HealthChecker(
    port=8080,
    enabled=True,
    check_interval=10.0
)
```

#### 方法

##### `register_component(name: str, status: HealthStatus = HealthStatus.UNKNOWN, message: str = "") -> None`

注册组件。

**示例**:
```python
health.register_component("edgex", HealthStatus.UNKNOWN, "等待连接")
```

##### `update_component_status(name: str, status: HealthStatus, message: str = "") -> None`

更新组件状态。

**示例**:
```python
health.update_component_status("edgex", HealthStatus.HEALTHY, "已连接")
```

##### `check_health() -> Dict`

检查整体健康状态。

**返回**:
```python
{
    "status": "healthy",  # healthy/unhealthy/degraded
    "timestamp": 1733140800.0,
    "engine_state": "monitoring",
    "components": {
        "edgex": {
            "status": "healthy",
            "message": "已连接",
            "last_check": 1733140800.0
        }
    },
    "unhealthy_components": [],
    "degraded_components": []
}
```

##### `check_ready() -> Dict`

检查就绪状态。

**返回**:
```python
{
    "ready": true,
    "timestamp": 1733140800.0,
    "engine_state": "monitoring"
}
```

##### `check_live() -> Dict`

检查存活状态。

**返回**:
```python
{
    "alive": true,
    "timestamp": 1733140800.0,
    "engine_state": "monitoring"
}
```

##### `start_server() -> None`

启动 HTTP 服务器。

**端点**:
- `GET /health`: 健康检查
- `GET /ready`: 就绪检查
- `GET /live`: 存活检查

---

## 数据模型

### ArbitrageOpportunity

**位置**: `src/core/opportunity_detector.py`

套利机会数据类。

```python
@dataclass
class ArbitrageOpportunity:
    opportunity_id: str
    timestamp: float
    opportunity_type: OpportunityType
    maker_exchange: str
    taker_exchange: str
    symbol: str
    maker_price: Decimal
    taker_price: Decimal
    spread: Decimal
    spread_pct: float
    maker_size: Decimal
    taker_size: Decimal
    tradable_size: Decimal
    estimated_profit: Decimal
    estimated_profit_pct: float
    maker_orderbook: OrderBook
    taker_orderbook: OrderBook
```

### OrderBook

**位置**: `src/exchanges/base/models.py`

订单簿数据类。

```python
@dataclass
class OrderBook:
    exchange: str
    symbol: str
    bids: List[OrderBookLevel]
    asks: List[OrderBookLevel]
    timestamp: float
```

### OrderBookLevel

**位置**: `src/exchanges/base/models.py`

订单簿价格层级。

```python
@dataclass
class OrderBookLevel:
    price: Decimal
    size: Decimal
```

---

## 交易所接口

### BaseExchange

**位置**: `src/exchanges/base/exchange.py`

所有交易所必须实现的抽象基类。

#### 必须实现的方法

##### `async connect() -> None`

连接交易所(REST API 和 WebSocket)。

##### `async disconnect() -> None`

断开连接。

##### `def is_connected() -> bool`

检查是否连接。

##### `async get_orderbook(symbol: str) -> OrderBook`

获取订单簿。

##### `async subscribe_orderbook(symbol: str, callback: Callable) -> None`

订阅订单簿更新。

**回调签名**: `async def callback(orderbook: OrderBook) -> None`

---

## HTTP API

### 健康检查端点

默认端口: 8080

#### GET /health

返回整体健康状态。

**响应码**:
- `200`: 健康
- `503`: 不健康

**响应示例**:
```json
{
  "status": "healthy",
  "timestamp": 1733140800.0,
  "engine_state": "monitoring",
  "components": {
    "edgex": {
      "status": "healthy",
      "message": "已连接",
      "last_check": 1733140800.0
    },
    "lighter": {
      "status": "healthy",
      "message": "已连接",
      "last_check": 1733140800.0
    }
  },
  "unhealthy_components": [],
  "degraded_components": []
}
```

#### GET /ready

检查系统是否就绪。

**响应码**:
- `200`: 就绪
- `503`: 未就绪

#### GET /live

检查系统是否存活。

**响应码**:
- `200`: 存活
- `503`: 需要重启

### Prometheus 指标端点

默认端口: 9091

#### GET /metrics

返回 Prometheus 格式的指标。

**指标列表**:

1. `arbitrage_opportunities_detected_total` - 检测到的机会总数(Counter)
2. `arbitrage_opportunity_spread` - 价差分布(Histogram)
3. `arbitrage_opportunity_profit_pct` - 利润率分布(Histogram)
4. `arbitrage_opportunity_tradable_size` - 可交易数量分布(Histogram)
5. `arbitrage_detection_latency_milliseconds` - 检测延迟(Histogram)
6. `arbitrage_engine_state` - 引擎状态(Gauge)
7. `arbitrage_exchange_connected` - 交易所连接状态(Gauge)
8. `arbitrage_websocket_connected` - WebSocket 连接状态(Gauge)
9. `arbitrage_orderbook_age_seconds` - 订单簿数据年龄(Gauge)
10. `arbitrage_errors_total` - 错误总数(Counter)
11. `arbitrage_websocket_reconnects_total` - WebSocket 重连次数(Counter)

---

## 配置

### Settings

**位置**: `src/config/settings.py`

通过 Pydantic 管理配置。

#### 加载配置

```python
from src.config.settings import Settings

# 从默认位置加载(config/config.yaml + .env)
settings = Settings()

# 从指定位置加载
settings = Settings(config_file="custom_config.yaml")
```

#### 配置结构

```python
settings.app                # AppConfig
settings.trading            # TradingConfig
settings.exchanges          # Dict[str, ExchangeConfig]
settings.storage            # StorageConfig
settings.monitoring         # MonitoringConfig
settings.logging            # LoggingConfig
```

#### 环境变量

必需的环境变量(在 `.env` 文件中):
```bash
EDGEX_ACCOUNT_ID=your_account_id
EDGEX_STARK_PRIVATE_KEY=your_stark_private_key
LIGHTER_API_KEY_PRIVATE_KEY=your_api_key
```

---

## 使用示例

### 完整启动流程

```python
import asyncio
from src.config.settings import Settings
from src.core.engine import ArbitrageEngine
from src.data.storage import CSVStorage
from src.monitoring.metrics import MetricsCollector
from src.monitoring.health_check import HealthChecker
from src.exchanges.edgex.client import EdgeXClient
from src.exchanges.lighter.client import LighterClient

async def main():
    # 加载配置
    settings = Settings()
    
    # 创建组件
    storage = CSVStorage(
        data_dir=settings.storage.dir,
        buffer_size=50,
        auto_flush_interval=5.0
    )
    
    metrics = MetricsCollector(
        port=9091,
        enabled=settings.monitoring.enabled
    )
    
    health = HealthChecker(
        port=8080,
        enabled=settings.monitoring.enabled
    )
    
    # 创建引擎
    engine = ArbitrageEngine(
        settings=settings,
        storage=storage,
        metrics_collector=metrics,
        health_checker=health
    )
    
    # 添加交易所
    edgex = EdgeXClient(config=settings.exchanges["edgex"])
    lighter = LighterClient(config=settings.exchanges["lighter"])
    
    engine.add_exchange("edgex", edgex)
    engine.add_exchange("lighter", lighter)
    
    # 启动引擎
    try:
        await engine.start()
    except KeyboardInterrupt:
        print("收到停止信号...")
    finally:
        await engine.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

---

## 错误处理

### 异常类型

**位置**: `src/config/exceptions.py`

- `ArbitrageError`: 基础异常类
- `ExchangeError`: 交易所相关错误
- `ConfigurationError`: 配置错误
- `DataStorageError`: 数据存储错误

### 错误日志

所有错误都会被记录到:
1. 日志文件: `logs/arbitrage.log`
2. Prometheus 指标: `arbitrage_errors_total`

---

## 扩展

### 添加新交易所

1. 创建交易所目录:
```bash
mkdir -p src/exchanges/{exchange_name}
```

2. 实现 `BaseExchange` 接口:
```python
# src/exchanges/{exchange_name}/client.py
from src.exchanges.base.exchange import BaseExchange

class MyExchangeClient(BaseExchange):
    async def connect(self) -> None:
        # 实现连接逻辑
        pass
    
    # 实现其他必需方法...
```

3. 在配置文件中添加交易所配置:
```yaml
# config/config.yaml
exchanges:
  my_exchange:
    api_url: "https://api.myexchange.com"
    ws_url: "wss://ws.myexchange.com"
```

4. 使用新交易所:
```python
from src.exchanges.my_exchange.client import MyExchangeClient

my_exchange = MyExchangeClient(config=settings.exchanges["my_exchange"])
engine.add_exchange("my_exchange", my_exchange)
```

---

## 测试

### 运行单元测试

```bash
python3 -m pytest tests/unit -v
```

### 运行集成测试

```bash
python3 -m pytest tests/integration -v
```

### 运行端到端测试

```bash
python3 -m pytest tests/e2e -v
```

### 生成覆盖率报告

```bash
python3 -m pytest tests --cov=src --cov-report=html
```

---

## 性能优化

### 延迟优化

当前实现的检测延迟目标: < 50ms

优化建议:
1. 使用 WebSocket 实时数据
2. 减少不必要的数据复制
3. 使用 `Decimal` 进行精确计算
4. 避免同步 I/O 操作

### 内存优化

当前内存使用目标: < 500MB

优化建议:
1. 控制缓冲区大小
2. 及时清理过期数据
3. 使用生成器处理大数据集
4. 定期监控内存使用

---

## 常见问题

### Q: 如何修改检测阈值?

A: 在配置文件中修改:
```yaml
trading:
  long_threshold: 20.0  # 增加做多阈值
  short_threshold: 20.0  # 增加做空阈值
```

### Q: 如何禁用监控?

A: 在配置文件中设置:
```yaml
monitoring:
  enabled: false
```

### Q: 数据保存在哪里?

A: 默认保存在 `data/` 目录,文件名格式: `opportunities_YYYYMMDD.csv`

### Q: 如何查看实时指标?

A: 访问 `http://localhost:9091/metrics`

### Q: 如何检查系统健康?

A: 访问 `http://localhost:8080/health`

---

## 更多信息

- 部署文档: [deployment.md](deployment.md)
- 架构文档: [architecture.md](architecture.md)
- 贡献指南: [../CONTRIBUTING.md](../CONTRIBUTING.md)
