#!/bin/bash
# AI-Arbitrage 生产模式运行脚本

set -e

echo "================================================"
echo "AI-Arbitrage 生产模式"
echo "================================================"
echo ""

# 检查虚拟环境
if [ ! -d "venv" ]; then
    echo "错误: 虚拟环境不存在"
    echo "请先运行: ./scripts/setup.sh"
    exit 1
fi

# 激活虚拟环境
source venv/bin/activate

# 检查配置
if [ ! -f ".env" ]; then
    echo "错误: .env 文件不存在"
    exit 1
fi

if [ ! -f "config/config.yaml" ]; then
    echo "错误: config/config.yaml 文件不存在"
    exit 1
fi

# 设置环境变量
export APP_ENV=production
export PYTHONPATH="${PYTHONPATH:+${PYTHONPATH}:}$(pwd)"

echo "✓ 环境已准备好"
echo ""
echo "启动服务(生产模式)..."
echo "  - 健康检查: http://localhost:8080/health"
echo "  - Prometheus: http://localhost:9091/metrics"
echo ""

# 运行主程序(nohup后台运行)
nohup python3 -m src.main > logs/production.log 2>&1 &

PID=$!
echo "✓ 服务已启动 (PID: $PID)"
echo ""
echo "管理命令:"
echo "  - 查看日志: tail -f logs/production.log"
echo "  - 停止服务: kill $PID"
echo "  - 查看状态: ps aux | grep $PID"
echo ""

# 保存 PID
echo $PID > .ai-arbitrage.pid
