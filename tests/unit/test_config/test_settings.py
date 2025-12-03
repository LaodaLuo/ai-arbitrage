"""
测试配置管理系统
"""
import sys
from pathlib import Path

# 添加 src 到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from src.config.settings import (
    AppConfig,
    EdgeXConfig,
    LighterConfig,
    LoggingConfig,
    MonitoringConfig,
    StorageConfig,
    TradingConfig,
)


def test_app_config():
    """测试应用配置"""
    config = AppConfig()
    assert config.name == "ai-arbitrage"
    assert config.version == "1.0.0"
    print("✅ AppConfig 测试通过")


def test_trading_config():
    """测试交易配置"""
    config = TradingConfig()
    assert config.symbol == "BTC"
    assert config.maker_exchange == "edgex"
    assert config.taker_exchange == "lighter"
    assert config.long_threshold == 10.0
    assert config.detection_interval == 0.05
    print("✅ TradingConfig 测试通过")


def test_trading_config_validation():
    """测试交易配置验证"""
    try:
        # 负数的检测间隔应该失败
        TradingConfig(detection_interval=-0.1)
        assert False, "应该抛出验证错误"
    except ValueError as e:
        assert "detection_interval must be positive" in str(e)
        print("✅ TradingConfig 验证测试通过")


def test_storage_config():
    """测试存储配置"""
    config = StorageConfig()
    assert config.type == "csv"
    assert config.data_dir == "./data/opportunities"
    print("✅ StorageConfig 测试通过")


def test_storage_config_validation():
    """测试存储配置验证"""
    try:
        # 无效的存储类型应该失败
        StorageConfig(type="invalid")
        assert False, "应该抛出验证错误"
    except ValueError as e:
        assert "storage type must be" in str(e)
        print("✅ StorageConfig 验证测试通过")


def test_logging_config():
    """测试日志配置"""
    config = LoggingConfig()
    assert config.level == "INFO"
    assert config.format == "json"
    assert config.rotation == "daily"
    print("✅ LoggingConfig 测试通过")


def test_logging_config_validation():
    """测试日志配置验证"""
    try:
        # 无效的日志级别应该失败
        LoggingConfig(level="INVALID")
        assert False, "应该抛出验证错误"
    except Exception as e:
        # Pydantic 会抛出 ValidationError
        assert "validation error" in str(e).lower() or "log level must be one of" in str(e)
        print("✅ LoggingConfig 验证测试通过")


if __name__ == "__main__":
    test_app_config()
    test_trading_config()
    test_trading_config_validation()
    test_storage_config()
    test_storage_config_validation()
    test_logging_config()
    test_logging_config_validation()
    print("\n🎉 所有配置测试通过！")
