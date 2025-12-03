#!/bin/bash
# AI-Arbitrage 开发模式运行脚本

set -e

echo "================================================"
echo "AI-Arbitrage 开发模式"
echo "================================================"
echo ""

# 检查虚拟环境 (支持 venv 和 .venv)
VENV_PATH=""
if [ -d ".venv" ]; then
    VENV_PATH=".venv"
elif [ -d "venv" ]; then
    VENV_PATH="venv"
else
    echo "错误: 虚拟环境不存在"
    echo "请先运行: python3 -m venv venv"
    echo "或使用 uv: uv venv"
    exit 1
fi

# 激活虚拟环境
source "$VENV_PATH/bin/activate"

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
export APP_ENV=development
export PYTHONPATH="${PYTHONPATH:+${PYTHONPATH}:}$(pwd)"

echo "✓ 环境已准备好 (使用虚拟环境: $VENV_PATH)"
echo ""
echo "启动服务..."
echo "  - 健康检查: http://localhost:8080/health"
echo "  - Prometheus: http://localhost:9091/metrics"
echo ""
echo "按 Ctrl+C 停止服务"
echo ""

# 运行主程序
python3 -m src.main
