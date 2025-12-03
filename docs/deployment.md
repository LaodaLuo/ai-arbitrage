# 部署文档

## 概述

本文档描述如何部署和运行 AI-Arbitrage 系统。

---

## 系统要求

### 硬件要求

- **CPU**: 2核及以上
- **内存**: 2GB及以上(推荐4GB)
- **磁盘**: 10GB及以上可用空间
- **网络**: 稳定的互联网连接(低延迟)

### 软件要求

- **操作系统**: Linux (Ubuntu 20.04+推荐) / macOS
- **Python**: 3.10 或更高版本
- **Git**: 用于克隆代码库

---

## 安装步骤

### 1. 克隆代码库

```bash
cd /home/your_username/projects
git clone <repository_url> ai-arbitrage
cd ai-arbitrage
```

### 2. 创建虚拟环境

```bash
python3 -m venv venv
source venv/bin/activate  # Linux/macOS
# 或
venv\Scripts\activate  # Windows
```

### 3. 安装依赖

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. 配置环境变量

创建 `.env` 文件:

```bash
cat > .env << 'EOF_ENV'
# EdgeX 配置
EDGEX_ACCOUNT_ID=your_account_id_here
EDGEX_STARK_PRIVATE_KEY=your_stark_private_key_here

# Lighter 配置  
LIGHTER_API_KEY_PRIVATE_KEY=your_api_key_here

# 可选: 环境设置
APP_ENV=production
EOF_ENV
```

**重要**: 
- 替换上述占位符为真实的凭证
- 确保 `.env` 文件权限正确: `chmod 600 .env`
- 不要将 `.env` 文件提交到版本控制

### 5. 配置 YAML 文件

编辑 `config/config.yaml`:

```yaml
trading:
  symbol: "BTC"
  maker_exchange: "edgex"
  taker_exchange: "lighter"
  long_threshold: 10.0
  short_threshold: 10.0
  min_size: 0.001
  min_profit_pct: 0.01
  detection_interval: 0.05

exchanges:
  edgex:
    api_url: "https://pro.edgex.exchange"
    ws_url: "wss://quote.edgex.exchange"
    timeout: 30
    max_retries: 3
    rate_limit: 100
    rate_burst: 150
    reconnect_delay: 1.0
    max_reconnect_delay: 60.0
    max_reconnect_attempts: 10

  lighter:
    api_url: "https://mainnet.zklighter.elliot.ai"
    ws_url: "wss://mainnet.zklighter.elliot.ai/stream"
    timeout: 30
    max_retries: 3
    rate_limit: 100
    rate_burst: 150
    reconnect_delay: 1.0
    max_reconnect_delay: 60.0
    max_reconnect_attempts: 10

storage:
  enabled: true
  dir: "data"
  buffer_size: 50
  auto_flush_interval: 5.0

monitoring:
  enabled: true
  prometheus_port: 9091
  health_check_port: 8080

logging:
  level: "INFO"
  dir: "logs"
  max_file_size: 104857600  # 100MB
  max_files: 10
```

### 6. 创建必要的目录

```bash
mkdir -p data logs
```

---

## 运行

### 开发模式

```bash
./scripts/run_dev.sh
```

或者直接运行:

```bash
python3 -m src.main
```

### 生产模式

```bash
./scripts/run_prod.sh
```

### 使用 systemd (推荐生产环境)

1. 复制 systemd 服务文件:

```bash
sudo cp systemd/ai-arbitrage.service /etc/systemd/system/
```

2. 编辑服务文件,修改路径和用户:

```bash
sudo nano /etc/systemd/system/ai-arbitrage.service
```

3. 重新加载 systemd:

```bash
sudo systemctl daemon-reload
```

4. 启动服务:

```bash
sudo systemctl start ai-arbitrage
```

5. 设置开机自启:

```bash
sudo systemctl enable ai-arbitrage
```

6. 查看状态:

```bash
sudo systemctl status ai-arbitrage
```

7. 查看日志:

```bash
sudo journalctl -u ai-arbitrage -f
```

---

## 监控

### Prometheus 指标

访问 `http://localhost:9091/metrics` 查看指标。

### 健康检查

```bash
# 整体健康状态
curl http://localhost:8080/health

# 就绪检查
curl http://localhost:8080/ready

# 存活检查
curl http://localhost:8080/live
```

### 日志

日志文件位置: `logs/arbitrage.log`

查看实时日志:

```bash
tail -f logs/arbitrage.log
```

---

## 数据管理

### CSV 数据文件

数据保存在 `data/` 目录,文件名格式:
```
opportunities_YYYYMMDD.csv
```

### 数据分析

```bash
# 分析指定日期
./scripts/analyze_opportunities.py --date 20250103

# 分析指定文件
./scripts/analyze_opportunities.py --file data/opportunities_20250103.csv

# 分析整个目录
./scripts/analyze_opportunities.py --data-dir data

# 使用基础统计(不需要pandas)
./scripts/analyze_opportunities.py --no-pandas
```

### 数据备份

建议每天备份数据:

```bash
# 手动备份
tar -czf backup_$(date +%Y%m%d).tar.gz data/

# 自动备份(crontab)
0 2 * * * cd /home/your_username/projects/ai-arbitrage && tar -czf backup_$(date +\%Y\%m\%d).tar.gz data/
```

---

## 故障排查

### 问题: 无法连接交易所

**症状**: 日志显示 "连接失败" 或 "WebSocket 连接断开"

**解决方案**:
1. 检查网络连接
2. 验证 API 凭证是否正确
3. 检查交易所 API 是否可访问
4. 查看是否被限流

### 问题: 数据未保存

**症状**: `data/` 目录为空或文件大小为 0

**解决方案**:
1. 检查目录权限: `ls -la data/`
2. 检查磁盘空间: `df -h`
3. 查看日志中的错误信息
4. 确认存储服务已启动

### 问题: 内存使用过高

**症状**: 系统内存占用超过 500MB

**解决方案**:
1. 减小缓冲区大小: 在配置中设置 `buffer_size: 20`
2. 减少检测间隔: 设置 `detection_interval: 0.1`  
3. 重启服务释放内存

### 问题: Prometheus 指标不更新

**症状**: `/metrics` 端点返回空或旧数据

**解决方案**:
1. 检查监控是否启用: `monitoring.enabled: true`
2. 确认端口未被占用: `lsof -i :9091`
3. 检查日志中的错误

### 问题: 健康检查返回 503

**症状**: `/health` 返回 "unhealthy" 或 503 状态码

**解决方案**:
1. 查看响应中的 `unhealthy_components` 列表
2. 检查对应组件的连接状态
3. 重启相关交易所连接

---

## 性能调优

### 延迟优化

目标: 检测延迟 < 50ms

**配置调整**:
```yaml
trading:
  detection_interval: 0.02  # 减少检测间隔(20ms)
```

**代码优化**:
- 使用 WebSocket 而非轮询
- 减少不必要的日志输出
- 优化订单簿处理逻辑

### 内存优化

目标: 内存使用 < 500MB

**配置调整**:
```yaml
storage:
  buffer_size: 20  # 减小缓冲区
  auto_flush_interval: 2.0  # 更频繁刷新

logging:
  max_file_size: 52428800  # 50MB
  max_files: 5
```

### 网络优化

**配置调整**:
```yaml
exchanges:
  edgex:
    timeout: 10  # 减少超时时间
    max_retries: 2  # 减少重试次数
```

---

## 安全最佳实践

### 1. 凭证管理

- 不要在代码中硬编码凭证
- 使用环境变量或密钥管理服务
- 定期轮换 API 密钥
- 限制 `.env` 文件权限: `chmod 600 .env`

### 2. 网络安全

- 使用防火墙限制访问
- 仅开放必要的端口(8080, 9091)
- 使用反向代理(如 Nginx)
- 启用 HTTPS

### 3. 日志安全

- 不要在日志中记录敏感信息
- 定期清理旧日志
- 限制日志文件权限

### 4. 系统更新

```bash
# 更新代码
git pull origin main

# 更新依赖
pip install --upgrade -r requirements.txt

# 重启服务
sudo systemctl restart ai-arbitrage
```

---

## 扩展部署

### Docker 部署

创建 `Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# 安装依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制代码
COPY . .

# 创建数据和日志目录
RUN mkdir -p data logs

# 暴露端口
EXPOSE 8080 9091

# 运行
CMD ["python3", "-m", "src.main"]
```

构建和运行:

```bash
docker build -t ai-arbitrage .
docker run -d \
  --name ai-arbitrage \
  -p 8080:8080 \
  -p 9091:9091 \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  -v $(pwd)/.env:/app/.env:ro \
  ai-arbitrage
```

### Kubernetes 部署

创建 `k8s/deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ai-arbitrage
spec:
  replicas: 1
  selector:
    matchLabels:
      app: ai-arbitrage
  template:
    metadata:
      labels:
        app: ai-arbitrage
    spec:
      containers:
      - name: ai-arbitrage
        image: ai-arbitrage:latest
        ports:
        - containerPort: 8080
          name: health
        - containerPort: 9091
          name: metrics
        env:
        - name: APP_ENV
          value: "production"
        envFrom:
        - secretRef:
            name: ai-arbitrage-secrets
        volumeMounts:
        - name: data
          mountPath: /app/data
        - name: logs
          mountPath: /app/logs
        livenessProbe:
          httpGet:
            path: /live
            port: 8080
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /ready
            port: 8080
          initialDelaySeconds: 10
          periodSeconds: 5
      volumes:
      - name: data
        persistentVolumeClaim:
          claimName: ai-arbitrage-data
      - name: logs
        persistentVolumeClaim:
          claimName: ai-arbitrage-logs
```

部署:

```bash
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml
```

---

## 维护

### 日常维护

1. **监控健康状态** (每小时):
```bash
curl http://localhost:8080/health
```

2. **检查磁盘空间** (每天):
```bash
df -h
du -sh data/ logs/
```

3. **备份数据** (每天):
```bash
tar -czf backup_$(date +%Y%m%d).tar.gz data/
```

4. **查看日志** (需要时):
```bash
tail -f logs/arbitrage.log
```

### 定期维护

1. **清理旧日志** (每周):
```bash
find logs/ -name "*.log.*" -mtime +7 -delete
```

2. **清理旧备份** (每月):
```bash
find backups/ -name "backup_*.tar.gz" -mtime +30 -delete
```

3. **更新系统** (每月):
```bash
git pull origin main
pip install --upgrade -r requirements.txt
sudo systemctl restart ai-arbitrage
```

---

## 附录

### A. 环境变量完整列表

| 变量名 | 必需 | 默认值 | 说明 |
|--------|------|--------|------|
| `APP_ENV` | 否 | production | 运行环境 |
| `EDGEX_ACCOUNT_ID` | 是 | - | EdgeX 账户 ID |
| `EDGEX_STARK_PRIVATE_KEY` | 是 | - | EdgeX STARK 私钥 |
| `LIGHTER_API_KEY_PRIVATE_KEY` | 是 | - | Lighter API 私钥 |

### B. 端口使用

| 端口 | 用途 | 访问 |
|------|------|------|
| 8080 | 健康检查 | HTTP |
| 9091 | Prometheus 指标 | HTTP |

### C. 文件结构

```
ai-arbitrage/
├── config/
│   └── config.yaml          # 主配置文件
├── data/
│   └── opportunities_*.csv  # 机会数据
├── logs/
│   └── arbitrage.log        # 日志文件
├── scripts/
│   ├── run_dev.sh           # 开发运行脚本
│   ├── run_prod.sh          # 生产运行脚本
│   └── analyze_opportunities.py  # 数据分析脚本
├── src/                     # 源代码
├── tests/                   # 测试
├── .env                     # 环境变量(不提交)
├── requirements.txt         # Python 依赖
└── README.md                # 项目说明
```

### D. 参考链接

- API 文档: [api.md](api.md)
- 架构文档: [architecture.md](architecture.md)
- EdgeX 文档: https://docs.edgex.exchange
- Lighter 文档: https://docs.lighter.xyz

---

## 联系支持

如有问题,请:
1. 查看日志文件
2. 检查健康检查端点
3. 参考故障排查部分
4. 提交 Issue
