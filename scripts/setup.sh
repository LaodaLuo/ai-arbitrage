#!/bin/bash
# AI-Arbitrage 环境设置脚本

set -e  # 遇到错误立即退出

echo "================================================"
echo "AI-Arbitrage 环境设置"
echo "================================================"
echo ""

# 检查 Python 版本
echo "[1/7] 检查 Python 版本..."
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
REQUIRED_VERSION="3.10"

if [ "$(printf '%s\n' "$REQUIRED_VERSION" "$PYTHON_VERSION" | sort -V | head -n1)" != "$REQUIRED_VERSION" ]; then 
    echo "错误: 需要 Python >= 3.10, 当前版本: $PYTHON_VERSION"
    exit 1
fi
echo "✓ Python 版本: $PYTHON_VERSION"
echo ""

# 创建虚拟环境
echo "[2/7] 创建虚拟环境..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo "✓ 虚拟环境已创建"
else
    echo "✓ 虚拟环境已存在"
fi
echo ""

# 激活虚拟环境
echo "[3/7] 激活虚拟环境..."
source venv/bin/activate
echo "✓ 虚拟环境已激活"
echo ""

# 升级 pip
echo "[4/7] 升级 pip..."
pip install --upgrade pip -q
echo "✓ pip 已升级"
echo ""

# 安装依赖
echo "[5/7] 安装依赖..."
pip install -r requirements.txt -q
echo "✓ 依赖已安装"
echo ""

# 创建必要的目录
echo "[6/7] 创建必要的目录..."
mkdir -p data logs config
echo "✓ 目录已创建: data/, logs/, config/"
echo ""

# 检查配置文件
echo "[7/7] 检查配置文件..."
if [ ! -f ".env" ]; then
    echo "⚠ 警告: .env 文件不存在"
    echo "  请创建 .env 文件并添加以下内容:"
    echo ""
    echo "  EDGEX_ACCOUNT_ID=your_account_id"
    echo "  EDGEX_STARK_PRIVATE_KEY=your_stark_private_key"
    echo "  LIGHTER_API_KEY_PRIVATE_KEY=your_api_key"
    echo ""
else
    echo "✓ .env 文件存在"
fi

if [ ! -f "config/config.yaml" ]; then
    echo "⚠ 警告: config/config.yaml 文件不存在"
    echo "  请从 config/config.example.yaml 复制并修改"
else
    echo "✓ config.yaml 文件存在"
fi
echo ""

echo "================================================"
echo "设置完成!"
echo "================================================"
echo ""
echo "下一步:"
echo "  1. 配置 .env 文件(如果还没有)"
echo "  2. 配置 config/config.yaml"
echo "  3. 运行测试: python3 -m pytest tests -v"
echo "  4. 启动服务: ./scripts/run_dev.sh"
echo ""
