# AI-Arbitrage

生产级跨交易所套利系统，实时监测并记录加密货币套利机会。

## 项目简介

AI-Arbitrage 是一个全新设计的生产级跨交易所套利系统，旨在实时监测 EdgeX 和 Lighter 等交易所之间的套利机会，并记录这些机会以供分析。前期版本专注于**机会统计**而非实盘交易，为后续实盘交易奠定基础。

### 核心特性

- ✅ **可扩展架构**：模块化设计，轻松添加新交易所
- ✅ **生产级可靠性**：WebSocket 自动重连、错误恢复、异常处理
- ✅ **实时监控**：Prometheus metrics + 健康检查 API
- ✅ **性能优化**：异步处理，检测延迟 < 100ms
- ✅ **高测试覆盖率**：80% 单元测试覆盖率
- ✅ **结构化日志**：JSON 格式日志，支持日志轮转

### 与原项目的改进

相比原 `cross-exchange-arbitrage` 项目：

| 问题 | 改进方案 |
|------|---------|
| ❌ 硬编码配置 | ✅ Pydantic + YAML 统一配置管理 |
| ❌ WebSocket 重连不完善 | ✅ 指数退避自动重连机制 |
| ❌ 订单状态混乱（多个布尔标志）| ✅ 状态机管理 |
| ❌ 完全没有测试 | ✅ 80% 单元测试覆盖率 |
| ❌ 没有监控系统 | ✅ Prometheus + 健康检查 |
| ❌ 错误处理不完善 | ✅ 统一异常处理和恢复机制 |

## 快速开始

### 环境要求

- Python 3.10+
- pip 或 poetry

### 安装

1. **克隆项目**

```bash
cd /home/waka/projects/ai-arbitrage
```

2. **安装依赖**

```bash
pip install -r requirements.txt
```

或使用开发依赖（包含测试工具）：

```bash
pip install -r requirements-dev.txt
```

3. **配置环境变量**

```bash
cp .env.example .env
vim .env
```

编辑 `.env` 文件，填入您的 API 密钥：

```bash
# EdgeX 配置
EDGEX_ACCOUNT_ID=your_account_id
EDGEX_STARK_PRIVATE_KEY=your_stark_private_key

# Lighter 配置
API_KEY_PRIVATE_KEY=your_api_key_private_key
LIGHTER_ACCOUNT_INDEX=0
LIGHTER_API_KEY_INDEX=0
```

4. **运行系统**

```bash
python -m src.main --config config/config.yaml
```

或使用开发环境配置：

```bash
python -m src.main --config config/config.dev.yaml
```

## 项目结构

```
ai-arbitrage/
├── src/                          # 源代码
│   ├── config/                   # 配置管理
│   ├── core/                     # 核心业务逻辑
│   ├── exchanges/                # 交易所接口
│   ├── data/                     # 数据管理
│   ├── monitoring/               # 监控
│   └── utils/                    # 工具库
├── tests/                        # 测试
│   ├── unit/                     # 单元测试
│   ├── integration/              # 集成测试
│   └── mocks/                    # Mock 对象
├── config/                       # 配置文件
├── data/                         # 数据目录
│   ├── opportunities/            # 机会记录（CSV）
│   ├── logs/                     # 日志文件
│   └── metrics/                  # 指标数据
├── docs/                         # 文档
│   ├── architecture.md           # 架构设计
│   └── implementation_plan.md    # 实施计划
└── scripts/                      # 脚本
```

## 套利算法

### 做多 Maker 交易所

**条件**：`Taker_Bid > Maker_Ask + Long_Threshold`

当 taker 交易所（Lighter）的买一价高于 maker 交易所（EdgeX）的卖一价加上阈值时，触发做多机会。

**示例**：
```
Lighter 买一价: 95,200 USDT
EdgeX 卖一价: 95,180 USDT
Long_Threshold: 10 USDT

95,200 > 95,180 + 10 ✓  (满足条件)

理论收益 = 95,200 - 95,180 - 手续费 ≈ 20 USDT
```

### 做空 Maker 交易所

**条件**：`Maker_Bid > Taker_Ask + Short_Threshold`

当 maker 交易所（EdgeX）的买一价高于 taker 交易所（Lighter）的卖一价加上阈值时，触发做空机会。

## 配置说明

### 主配置文件 (config/config.yaml)

```yaml
trading:
  symbol: "BTC"
  long_threshold: 10.0        # 做多阈值 (USD)
  short_threshold: 10.0       # 做空阈值 (USD)
  detection_interval: 0.05    # 检测间隔 (秒)

exchanges:
  edgex:
    timeout: 30
    rate_limit: 100
    reconnect_delay: 1.0
    max_reconnect_attempts: 10

  lighter:
    timeout: 30
    rate_limit: 100
    reconnect_delay: 1.0
    max_reconnect_attempts: 10

monitoring:
  enabled: true
  prometheus_port: 9090
  health_check_port: 8080
```

## 监控

### Prometheus Metrics

系统暴露以下 Prometheus 指标（默认端口 9090）：

- `arbitrage_opportunities_detected_total` - 检测到的机会总数
- `arbitrage_opportunity_spread_dollars` - 价差分布
- `arbitrage_opportunity_profit_percentage` - 收益率分布
- `arbitrage_detection_latency_ms` - 检测延迟
- `exchange_connected` - 交易所连接状态
- `arbitrage_errors_total` - 错误总数

访问 `http://localhost:9090/metrics` 查看指标。

### 健康检查

健康检查 API（默认端口 8080）：

```bash
curl http://localhost:8080/health
```

响应示例：

```json
{
  "status": "healthy",
  "components": {
    "edgex": {"status": "healthy", "message": null},
    "lighter": {"status": "healthy", "message": null},
    "detector": {"status": "healthy", "message": null}
  },
  "timestamp": 1735862401.0
}
```

## 数据分析

### 机会记录

机会数据保存在 `data/opportunities/` 目录，按日期分文件：

```
data/opportunities/opportunities_20250102.csv
data/opportunities/opportunities_20250103.csv
```

CSV 格式：

```csv
opportunity_id,timestamp,opportunity_type,maker_exchange,taker_exchange,symbol,maker_price,taker_price,spread,spread_pct,estimated_profit
```

### 生成每日报告

```bash
python scripts/analyze_opportunities.py --date 20250102
```

## 测试

### 运行所有测试

```bash
pytest
```

### 运行单元测试

```bash
pytest tests/unit/
```

### 运行集成测试

```bash
pytest tests/integration/
```

### 查看测试覆盖率

```bash
pytest --cov=src --cov-report=html
```

然后打开 `htmlcov/index.html` 查看详细报告。

## 开发

### 代码格式化

```bash
# 格式化代码
black src/ tests/

# 排序导入
isort src/ tests/
```

### 类型检查

```bash
mypy src/
```

### 代码检查

```bash
pylint src/
```

## 扩展性

### 添加新交易所

1. 创建交易所客户端：

```python
# src/exchanges/binance/client.py
from src.exchanges.base.exchange import BaseExchange

class BinanceExchange(BaseExchange):
    async def connect(self):
        # 实现连接逻辑
        pass

    async def subscribe_orderbook(self, symbol: str):
        # 实现订阅逻辑
        pass
```

2. 添加配置：

```yaml
# config/config.yaml
exchanges:
  binance:
    api_url: "https://api.binance.com"
    ws_url: "wss://stream.binance.com"
```

3. 编写测试并运行。

## 文档

- [架构设计文档](docs/architecture.md)
- [实施计划](docs/implementation_plan.md)
- API 文档（开发中）
- 部署文档（开发中）

## 许可证

MIT License

## 作者

AI-Arbitrage Team

## 贡献

欢迎提交 Issue 和 Pull Request！

## 联系方式

如有问题，请通过 GitHub Issues 联系我们。
